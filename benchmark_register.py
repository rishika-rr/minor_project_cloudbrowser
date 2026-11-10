"""Workload A: registration benchmark across cloud browser providers.

Every provider runs the IDENTICAL registration script; only the adapter in providers.py differs.
Rows go to logs/benchmark.jsonl (never events.jsonl). Summarise with:  python analyze_benchmark.py

Usage (project folder, Mailpit SSH tunnel open):
  python benchmark_register.py --providers local --levels 1 --rounds 1 --headed --no-probe   # smoke test
  python benchmark_register.py --providers steel --levels 1 --rounds 1                       # first cloud run
  python benchmark_register.py                                                               # FULL run (all 5, 3 rounds, levels 1 2 4)
  python benchmark_register.py --mode human --levels 1 --rounds 2 --providers local steel    # cost of humanization

Design
  * rounds  : each round visits every provider once, in a fresh random order (time of day can't favour one)
  * probe   : once per provider per round, a short session measures CDP round-trip, static-page TTFB,
              the browser fingerprint and the egress IP. No account is created.
  * levels  : N registrations started together (asyncio.gather) -> concurrency handling / free-tier caps
  * phases  : connect (create + cdp) | load_form | fill_submit | mail_wait | confirm_login | release
              provider_ms = total - mail_wait - form_hold  (mail delivery and Mastodon's anti-bot
              minimum form time are server-side, so they are not charged to the provider)
"""
import argparse
import asyncio
import hashlib
import json
import os
import random
import re
import secrets
import time
import uuid
from statistics import median

import requests
from playwright.async_api import async_playwright

import harness as H

ALL_PROVIDERS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]
MAILPIT = os.getenv("MAILPIT_URL", "http://127.0.0.1:8025").rstrip("/")
BENCH_LOG = H.ROOT / "logs" / "benchmark.jsonl"
CREDS = H.ROOT / "state" / "bench_accounts.jsonl"   # throwaway credentials (state/ is gitignored)
# Mastodon rejects sign-up forms submitted faster than a few seconds after render ("too fast").
# The bot waits this long after the form appears; the wait is logged as form_hold_ms and excluded.
FORM_MIN_S = 3.5

NAV_TIMING_JS = """() => { const n = performance.getEntriesByType('navigation')[0]; if (!n) return null;
  return { ttfb_ms: Math.round(n.responseStart - n.requestStart),
           tcp_tls_ms: Math.round(n.connectEnd - n.connectStart),
           dcl_ms: Math.round(n.domContentLoadedEventEnd - n.startTime),
           bytes: n.transferSize || 0 }; }"""

FINGERPRINT_JS = """() => { let webgl = null;
  try { const gl = document.createElement('canvas').getContext('webgl');
        const d = gl && gl.getExtension('WEBGL_debug_renderer_info');
        webgl = d ? gl.getParameter(d.UNMASKED_RENDERER_WEBGL) : (gl ? 'masked' : 'none'); } catch (e) {}
  return { webdriver: navigator.webdriver === true, user_agent: navigator.userAgent,
           headless_ua: /Headless/i.test(navigator.userAgent), platform: navigator.platform,
           cpu: navigator.hardwareConcurrency, memory_gb: navigator.deviceMemory || null,
           languages: (navigator.languages || []).join(','), plugins: navigator.plugins.length,
           timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
           screen: screen.width + 'x' + screen.height, window: innerWidth + 'x' + innerHeight,
           webgl: webgl, chrome_obj: typeof window.chrome !== 'undefined' }; }"""


def ms(t):
    return int((time.time() - t) * 1000)


def bench_logger(name, provider):
    log = H.Logger(name, provider)
    log.path = BENCH_LOG
    return log


def get_confirmation_link(email, timeout=120):
    """Poll Mailpit (blocking, 1 s resolution) until the confirmation email for this address arrives."""
    deadline, last_err = time.time() + timeout, None
    while time.time() < deadline:
        try:
            r = requests.get(f"{MAILPIT}/api/v1/search", params={"query": f"to:{email}"}, timeout=10)
            messages = r.json().get("messages") or []
            if messages:
                msg = requests.get(f"{MAILPIT}/api/v1/message/{messages[0]['ID']}", timeout=10).json()
                body = (msg.get("Text") or "") + (msg.get("HTML") or "")
                m = re.search(r'https?://[^\s"<>]+confirmation_token=[^\s"<>]+', body)
                if m:
                    return m.group(0).replace("&amp;", "&")
        except requests.RequestException as e:      # tunnel blip: keep polling until the deadline
            last_err = e
        time.sleep(1)
    if last_err:
        raise HarnessFault(f"Mailpit unreachable (tunnel down?): {last_err}")
    raise TimeoutError(f"no confirmation email for {email} within {timeout}s")


class HarnessFault(Exception):
    """Failure of OUR side (tunnel, Mailpit), not the provider. Excluded from provider scores."""


def check_mailpit():
    try:
        requests.get(f"{MAILPIT}/api/v1/info", timeout=5).raise_for_status()
        return True
    except Exception:
        return False


# plain-mode helpers: no mouse curves, no typing delays, no pauses
async def plain_type(page, locator, text):
    await locator.fill(text)


async def plain_click(page, locator):
    await locator.click()


async def no_pause(lo=0, hi=0):
    return


async def safe_eval(page, js):
    try:
        return await page.evaluate(js)
    except Exception:
        return None


async def page_errors(page):
    """Visible Mastodon error text (rejected sign-up, throttling), for the log."""
    try:
        texts = await page.locator(".flash-message, .error, span.error, .input.with_errors .error").all_inner_texts()
        return " | ".join(t.strip() for t in texts if t.strip())[:200]
    except Exception:
        return ""


async def _save_state(ctx, path):
    try:
        await ctx.storage_state(path=str(path))
    except Exception:
        pass                      # never fail a timed registration over the state file


class ResourceSampler:
    """Samples THIS machine's CPU and RAM while a level runs. For local, the browsers live here;
    for cloud providers only the Playwright client does, so the gap is the compute offloaded."""
    def __init__(self, every=0.5):
        self.every, self.cpu, self.ram, self.chrome_mb, self._task = every, [], [], [], None

    async def _loop(self):
        import psutil
        psutil.cpu_percent(None)
        while True:
            await asyncio.sleep(self.every)
            self.cpu.append(psutil.cpu_percent(None))
            self.ram.append(psutil.virtual_memory().percent)
            mb = 0
            # only browsers launched by THIS benchmark (children of this process), not the user's own Chrome
            for pr in psutil.Process().children(recursive=True):
                try:
                    if "chrom" in pr.name().lower() or "headless" in pr.name().lower():
                        mb += pr.memory_info().rss
                except Exception:
                    pass
            self.chrome_mb.append(round(mb / 2**20))

    def start(self):
        self._task = asyncio.create_task(self._loop())

    async def stop(self):
        self._task.cancel()
        try:
            await self._task
        except (asyncio.CancelledError, Exception):
            pass
        if not self.cpu:
            return {}
        return {"cpu_mean": round(sum(self.cpu) / len(self.cpu), 1), "cpu_peak": max(self.cpu),
                "ram_peak_pct": max(self.ram), "chrome_rss_peak_mb": max(self.chrome_mb)}


class Watch:
    """Flags a remote disconnect that happens before WE close the browser (session cap, crash, eviction)."""
    def __init__(self, browser):
        self.closing, self.unexpected = False, False
        browser.on("disconnected", lambda *_: setattr(self, "unexpected", self.unexpected or not self.closing))


async def register_one(pw, provider, run_id, rnd, level, slot, mode, headed):
    tag = uuid.uuid4().hex[:3]
    username = f"bm_{provider[:3]}_{run_id}{rnd}{slot}{tag}"[:30]
    email = f"{username}@gmail.com"      # gmail.com passes Mastodon's MX check; Mailpit catches the mail
    password = secrets.token_urlsafe(14)
    type_, click, pause = (plain_type, plain_click, no_pause) if mode == "plain" else (H.human_type, H.human_click, H.pause)
    log = bench_logger(username, provider)
    state_path = H.ROOT / "state" / "_none.json"     # never exists -> fresh, logged-out browser
    ph, phase, status, error, browser, watch = {}, "connect", "ok", "", None, None
    harness_fault = False
    t_all = time.time()
    try:
        browser, ctx, page, ph["connect_ms"] = await H.open_browser(pw, provider, state_path, headed)
        ph.update(getattr(browser, "_timing", {}))
        watch = Watch(browser)
        page.set_default_timeout(30000)

        phase, t = "load_form", time.time()
        await page.goto(f"{H.BASE}/auth/sign_up", wait_until="domcontentloaded")
        nav = await safe_eval(page, NAV_TIMING_JS) or {}
        ph["signup_ttfb_ms"] = nav.get("ttfb_ms")
        await pause(1, 2)
        agree = page.get_by_role("button", name=re.compile(r"^(I agree|Accept|Continue)", re.I))
        if await agree.count():
            await click(page, agree.first)
        username_box = page.locator('input[name="user[account_attributes][username]"]')
        await username_box.wait_for(state="visible")
        t_form = time.time()
        ph["load_form_ms"] = ms(t)

        phase, t = "fill_submit", time.time()
        await type_(page, username_box, username)
        await type_(page, page.locator('input[name="user[email]"]'), email)
        await type_(page, page.locator('input[name="user[password]"]'), password)
        await type_(page, page.locator('input[name="user[password_confirmation]"]'), password)
        checkbox = page.locator("input#user_agreement")
        if await checkbox.count():
            await checkbox.check()
        await pause(0.8, 1.8)
        hold = max(0.0, FORM_MIN_S - (time.time() - t_form))
        ph["form_hold_ms"] = int(hold * 1000)
        await asyncio.sleep(hold)
        await click(page, page.get_by_role("button", name=re.compile(r"sign up", re.I)))
        # success = sign-up form gone ("check your email"); a rejected form re-renders it and this times out
        try:
            await page.wait_for_function(
                "() => !document.querySelector('input[name=\"user[account_attributes][username]\"]')", timeout=20000)
        except Exception:
            raise RuntimeError(f"sign-up rejected: {await page_errors(page) or 'form re-rendered'}")
        ph["fill_submit_ms"] = ms(t) - ph["form_hold_ms"]

        phase, t = "mail_wait", time.time()       # server-side: excluded from provider_ms
        link = await asyncio.to_thread(get_confirmation_link, email)
        ph["mail_wait_ms"] = ms(t)

        phase, t = "confirm_login", time.time()
        await page.goto(link, wait_until="domcontentloaded")
        await pause(1, 2)
        await page.goto(f"{H.BASE}/auth/sign_in", wait_until="domcontentloaded")
        box = page.locator('input[name="user[email]"]')
        if await box.count():                      # not auto-logged-in by the confirmation link
            await type_(page, box, email)
            await type_(page, page.locator('input[name="user[password]"]'), password)
            await click(page, page.get_by_role("button", name=re.compile(r"^log in$|^login$", re.I)).first)
        await page.wait_for_function("() => !location.pathname.startsWith('/auth')", timeout=30000)
        ph["confirm_login_ms"] = ms(t)
        # keep the logged-in session: Workload B reuses these accounts on the SAME provider
        await _save_state(ctx, H.ROOT / "state" / f"{username}.json")
    except Exception as e:
        status, error = "error", f"{type(e).__name__}: {str(e)[:200]}"
        harness_fault = isinstance(e, HarnessFault)
    finally:
        if browser:
            t = time.time()
            if watch:
                watch.closing = True
            await H.close_browser(browser)        # disconnects AND releases the remote session
            ph["release_ms"] = ms(t)
    total_ms = ms(t_all)
    with CREDS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"username": username, "email": email, "password": password,
                            "provider": provider, "status": status}) + "\n")
    log.log("bench_account", run=run_id, round=rnd, level=level, slot=slot, mode=mode, status=status,
            failed_phase=phase if status != "ok" else "", error=error, harness_fault=harness_fault,
            unexpected_disconnect=bool(watch and watch.unexpected), **ph, total_ms=total_ms,
            provider_ms=total_ms - ph.get("mail_wait_ms", 0) - ph.get("form_hold_ms", 0) - ph.get("release_ms", 0),
            browser_s=round((total_ms - ph.get("release_ms", 0)) / 1000, 1))
    return status == "ok"


async def wait_for_mailpit(max_s=300):
    t = time.time()
    while not check_mailpit():
        if time.time() - t > max_s:
            return False
        print("Mailpit unreachable - waiting for the tunnel...")
        await asyncio.sleep(10)
    return True


async def run_level(pw, provider, run_id, rnd, level, mode, headed):
    if not await wait_for_mailpit():
        bench_logger(f"level_{provider}", provider).log("bench_skip", run=run_id, round=rnd, level=level,
                                                        mode=mode, reason="mailpit unreachable")
        return
    t = time.time()
    sampler = ResourceSampler()
    sampler.start()
    results = await asyncio.gather(*[
        register_one(pw, provider, run_id, rnd, level, slot, mode, headed) for slot in range(level)])
    res = await sampler.stop()
    ok = sum(results)
    wall = ms(t)
    bench_logger(f"level_{provider}", provider).log(
        "bench_level", run=run_id, round=rnd, level=level, mode=mode, ok=ok, wall_ms=wall,
        throughput_per_min=round(ok / (wall / 60000), 2) if wall else 0, **res)


async def probe(pw, provider, run_id, rnd, headed, n_nav=3, n_rtt=5):
    """Short no-account session: CDP round-trip, static page TTFB/DCL, fingerprint, egress IP."""
    log = bench_logger(f"probe_{provider}", provider)
    browser, t_all = None, time.time()
    try:
        browser, ctx, page, connect_ms = await H.open_browser(pw, provider, H.ROOT / "state" / "_none.json", headed)
        page.set_default_timeout(30000)
        timing = getattr(browser, "_timing", {})
        rtts = []
        for _ in range(n_rtt):                       # script <-> browser latency: dominates every CDP command
            t = time.time()
            await page.evaluate("1")
            rtts.append(ms(t))
        navs = []
        for i in range(n_nav):
            t = time.time()
            await page.goto(f"{H.BASE}/about?nocache={uuid.uuid4().hex[:6]}", wait_until="domcontentloaded")
            navs.append({"wall_ms": ms(t), **(await safe_eval(page, NAV_TIMING_JS) or {})})
        fp = await safe_eval(page, FINGERPRINT_JS) or {}
        ip = {}
        try:
            await page.goto("https://ipinfo.io/json", wait_until="domcontentloaded", timeout=15000)
            info = json.loads(await page.locator("body").inner_text())
            ip = {"egress_ip": info.get("ip"), "egress_country": info.get("country"),
                  "egress_city": info.get("city"), "egress_org": info.get("org")}
        except Exception as e:
            ip = {"egress_error": str(e)[:80]}
        log.log("bench_probe", run=run_id, round=rnd, connect_ms=connect_ms, **timing,
                cdp_rtt_ms=int(median(rtts)), cdp_rtts=rtts,
                nav_wall_ms=[n["wall_ms"] for n in navs], nav_ttfb_ms=[n.get("ttfb_ms") for n in navs],
                nav_dcl_ms=[n.get("dcl_ms") for n in navs], fingerprint=fp, **ip,
                browser_s=round((time.time() - t_all), 1))
    except Exception as e:
        log.log("bench_probe_error", run=run_id, round=rnd, error=f"{type(e).__name__}: {str(e)[:200]}")
    finally:
        if browser:
            await H.close_browser(browser)


def script_hash():
    h = hashlib.sha1()
    for f in ("benchmark_register.py", "providers.py"):
        h.update((H.ROOT / f).read_bytes())
    return h.hexdigest()[:10]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--providers", "--provider", nargs="+", default=ALL_PROVIDERS)
    ap.add_argument("--levels", type=int, nargs="+", default=[1, 2, 4])
    ap.add_argument("--provider-levels", nargs="+", default=[], metavar="PROVIDER=L1,L2",
                    help="per-provider override, e.g. local=1,8,16 steel=1,8,10 (scaling experiment)")
    ap.add_argument("--rounds", "--reps", type=int, default=3)
    ap.add_argument("--mode", choices=["plain", "human"], default="plain")
    ap.add_argument("--gap", type=int, default=8, help="seconds between levels (sign-up throttling, cooldown)")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--no-probe", "--skip-baseline", action="store_true")
    a = ap.parse_args()

    if not check_mailpit():
        raise SystemExit(f"Mailpit not reachable at {MAILPIT}. Open the SSH tunnel first.")
    run_id = uuid.uuid4().hex[:4]
    plevels = {k: [int(x) for x in v.split(",")] for k, v in (pl.split("=") for pl in a.provider_levels)}
    cfg = dict(providers=a.providers, levels=a.levels, provider_levels=plevels, rounds=a.rounds, mode=a.mode, gap=a.gap,
               headed=a.headed, probe=not a.no_probe, form_min_s=FORM_MIN_S, script=script_hash())
    bench_logger("run", "-").log("bench_run", run=run_id, **cfg)
    t_run = time.time()
    async with async_playwright() as pw:
        for rnd in range(1, a.rounds + 1):
            order = random.sample(a.providers, len(a.providers))
            print(f"\n=== round {rnd}/{a.rounds}: {' -> '.join(order)}")
            for provider in order:
                if not a.no_probe:
                    await probe(pw, provider, run_id, rnd, a.headed)
                for level in plevels.get(provider, a.levels):
                    await run_level(pw, provider, run_id, rnd, level, a.mode, a.headed)
                    await asyncio.sleep(a.gap)
    bench_logger("run", "-").log("bench_run_end", run=run_id, minutes=round((time.time() - t_run) / 60, 1))
    print("done. Summarise with: python analyze_benchmark.py")


if __name__ == "__main__":
    asyncio.run(main())
