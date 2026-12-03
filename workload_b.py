"""Workload B: multi-day agent activity, one cohort per provider, naive vs humanized agents.

Each provider gets 2 agents taken from accounts that Workload A registered THROUGH THAT PROVIDER;
an agent only ever runs through its own provider. Same persona for all agents, so within a provider
only the mode differs, and across providers only the browser differs.

Commands (project folder):
  python workload_b.py init                         # pick the 10 agents -> config/agents.json (passwords: gitignored)
  python workload_b.py login                        # day 0: log every agent in through its provider, save session
  python workload_b.py burst --agent steel_naive    # one burst right now (testing)
  python workload_b.py day --dry-run                # print today's schedule
  python workload_b.py day                          # run today's window, naive agents (default --modes naive)
  python workload_b.py day --modes naive human      # both modes (humanized: own random schedule per agent)
  python workload_b.py day --window 6 --visits 2    # short test day: 2 visits per agent over 6 minutes
  python workload_b.py test-human [--actions post reply]   # one humanized burst on a SPARE account (not a
                                                    # study agent), logged to logs/workload_b_test.jsonl

Modes (same daily browser budget, same probe, same provider):
  naive  - fixed schedule shared by all naive agents, fixed 2 s pauses, fill()/click(), 5 canned posts.
  human  - per-agent random visits and burst lengths, log-normal reading pauses, curved mouse paths,
           per-key typing, varied targets, non-repeating text from content.py (Gemini through the team
           proxy, text bank as fallback). Each post/reply logs its text_source (bank / llm / bank_fallback).

Events -> logs/workload_b.jsonl  (separate from Workload A's logs/benchmark.jsonl)
"""
import argparse
import asyncio
import json
import math
import os
import random
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

from playwright.async_api import async_playwright

import content as C
import harness as H
import humanize as HZ
import providers as P

CFG = json.loads((H.CONFIG / "workload_b.json").read_text(encoding="utf-8"))
AGENTS_PATH = H.CONFIG / "agents.json"
LOG_PATH = H.ROOT / "logs" / "workload_b.jsonl"
PROVIDERS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]
SOURCE_RUNS = ("469b", "b407")      # Workload A runs whose accounts had their login session saved

CANNED_POSTS = H.FALLBACK_POSTS
CANNED_REPLIES = H.FALLBACK_REPLIES
FAV_BTN = 'button[aria-label="Favorite"]:not(.active), button[aria-label="Favourite"]:not(.active)'


# ---------------------------------------------------------------- agents
def init_agents():
    """Deterministic pick: per provider, the first 2 successful Workload A accounts (by run, level, name)
    that have a saved session. First -> naive, second -> human."""
    creds = {}
    for line in (H.ROOT / "state" / "bench_accounts.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            creds[r["username"]] = r
    events = [json.loads(l) for l in (H.ROOT / "logs" / "benchmark.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    agents = {}
    for p in PROVIDERS:
        pool = sorted((e["run"], e["level"], e["account"]) for e in events
                      if e["type"] == "bench_account" and e["provider"] == p and e["status"] == "ok"
                      and e["run"] in SOURCE_RUNS and (H.ROOT / "state" / f"{e['account']}.json").exists())
        if len(pool) < 2:
            raise SystemExit(f"not enough saved {p} accounts in runs {SOURCE_RUNS}")
        for mode, (run, level, user) in zip(("naive", "human"), pool[:2]):
            c = creds[user]
            agents[f"{p}_{mode}"] = {"provider": p, "mode": mode, "persona": "regular", "username": user,
                                     "email": c["email"], "password": c["password"], "registered_in_run": run}
    AGENTS_PATH.write_text(json.dumps(agents, indent=1), encoding="utf-8")
    for k, a in agents.items():
        print(f"{k:20} {a['username']}")
    print(f"-> {AGENTS_PATH} (contains passwords; gitignored)")


EXCLUDE_USERS = {"bm_loc_13451090d"}    # used for test-human runs: has test activity, never a study agent


def extend_agents(per_mode):
    """Grow to `per_mode` naive + `per_mode` humanized agents per provider, KEEPING every existing agent
    (their accounts, ids and saved sessions). New ids: <provider>_naive2, <provider>_human2, ...
    Humanized agents get their text model by slot from config human.models_by_slot."""
    agents = load_agents()
    creds = {}
    for line in (H.ROOT / "state" / "bench_accounts.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            creds[r["username"]] = r
    events = [json.loads(l) for l in (H.ROOT / "logs" / "benchmark.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    used = {a["username"] for a in agents.values()} | EXCLUDE_USERS
    slots = CFG["human"]["models_by_slot"]
    for p in PROVIDERS:
        pool = [u for _, _, u in sorted((e["run"], e["level"], e["account"]) for e in events
                if e["type"] == "bench_account" and e["provider"] == p and e["status"] == "ok"
                and e["run"] in SOURCE_RUNS and (H.ROOT / "state" / f"{e['account']}.json").exists())
                if u not in used]
        pool = list(dict.fromkeys(pool))
        for k in range(1, per_mode + 1):
            for mode in ("naive", "human"):
                aid = f"{p}_{mode}" + ("" if k == 1 else str(k))
                if aid not in agents:
                    if not pool:
                        raise SystemExit(f"not enough spare saved {p} accounts for {aid}")
                    user = pool.pop(0)
                    used.add(user)
                    c = creds[user]
                    agents[aid] = {"provider": p, "mode": mode, "persona": "regular", "username": user,
                                   "email": c["email"], "password": c["password"],
                                   "registered_in_run": next(e["run"] for e in events if e.get("account") == user)}
                if mode == "human":
                    agents[aid]["llm_model"] = slots[min(k, len(slots)) - 1]
    AGENTS_PATH.write_text(json.dumps(agents, indent=1), encoding="utf-8")
    for k, a in sorted(agents.items()):
        print(f"{k:22} {a['username']:18} {a.get('llm_model', '')}")
    print(f"-> {AGENTS_PATH}: {len(agents)} agents (contains passwords; gitignored)")


def load_agents():
    if not AGENTS_PATH.exists():
        raise SystemExit("config/agents.json missing: run  python workload_b.py init")
    return json.loads(AGENTS_PATH.read_text(encoding="utf-8"))


class AgentLog:
    """Workload B event log; every row carries the agent's mode, visit and burst."""
    def __init__(self, agent_id, agent):
        self.log = H.Logger(agent_id, agent["provider"])
        self.log.path = LOG_PATH
        self.base = {"mode": agent["mode"]}

    def __call__(self, type_, **data):
        self.log.log(type_, **self.base, **data)


def memory_path(agent_id):
    return H.ROOT / "memory" / f"b_{agent_id}.json"


def load_mem(agent_id):
    p = memory_path(agent_id)
    return json.loads(p.read_text()) if p.exists() else {"days": {}, "posts": [], "replies": []}


def save_mem(agent_id, mem):
    memory_path(agent_id).write_text(json.dumps(mem, indent=1))


def today_counts(mem):
    d = datetime.now().strftime("%Y-%m-%d")
    return mem["days"].setdefault(d, {"browser_s": 0.0, "bursts": 0, "post": 0, "reply": 0, "follow": 0, "favourite": 0})


# ---------------------------------------------------------------- login
async def ensure_login(page, agent, log, plain=True):
    """Reuse the saved session if it still works; otherwise log in through the form."""
    t = time.time()
    await page.goto(f"{H.BASE}/home", wait_until="domcontentloaded")
    log("nav", url="/home", ms=int((time.time() - t) * 1000))
    try:
        await page.wait_for_selector("textarea, a[href='/auth/sign_in'], input[name='user[email]']", timeout=10000)
    except Exception:
        pass
    if "/auth" not in page.url and await page.locator("textarea").count():
        log("session_ok")
        return True
    log("session_lost", url=page.url.replace(H.BASE, ""))
    t = time.time()
    await page.goto(f"{H.BASE}/auth/sign_in", wait_until="domcontentloaded")
    type_ = (lambda pg, loc, txt: loc.fill(txt)) if plain else H.human_type
    click = (lambda pg, loc: loc.click()) if plain else H.human_click
    await type_(page, page.locator('input[name="user[email]"]'), agent["email"])
    await type_(page, page.locator('input[name="user[password]"]'), agent["password"])
    await click(page, page.get_by_role("button", name=re.compile(r"^log in$|^login$", re.I)).first)
    try:
        await page.wait_for_function("() => !location.pathname.startsWith('/auth')", timeout=25000)
        ok = True
    except Exception:
        ok = False
    log("login", ok=ok, ms=int((time.time() - t) * 1000))
    return ok


# ---------------------------------------------------------------- probe
async def run_probe(page, agent_id, log):
    """Open the self-hosted probe page (BotD + headless checks) once per visit and log its verdict.
    The page also posts the result to the server-side collector, so humans and agents are scored alike."""
    t = time.time()
    try:
        await page.goto(f"{H.BASE}/_probe/index.html?a={agent_id}", wait_until="domcontentloaded")
        await page.wait_for_function("() => window.__probe", timeout=10000)
        r = await page.evaluate("window.__probe")
        log("probe", ms=int((time.time() - t) * 1000), botd_bot=r["botd"]["bot"], botd_kind=r["botd"]["kind"],
            botd_error=r["botd"]["error"], tells=r["tells"], timezone=r["props"]["timezone"],
            webgl=r["props"]["webgl"], user_agent=r["props"]["user_agent"])
    except Exception as e:      # probe page not deployed yet, or slow: never let it break a burst
        log("probe_error", ms=int((time.time() - t) * 1000), error=f"{type(e).__name__}: {str(e)[:120]}")


# ---------------------------------------------------------------- naive actions
async def goto_local(page, log):
    if "/public/local" not in page.url:
        t = time.time()
        await page.goto(f"{H.BASE}/public/local", wait_until="domcontentloaded")
        log("nav", url="/public/local", ms=int((time.time() - t) * 1000))
        await page.locator("article, .status").first.wait_for(timeout=10000)


def choose_naive_action(counts):
    nc = CFG["naive"]
    mix = {a: w for a, w in nc["action_mix"].items() if counts.get(a, 0) < nc["limits"].get(a, 10 ** 6)}
    names, weights = zip(*mix.items())
    return random.choices(names, weights)[0]


async def naive_action(page, action, mem, counts, log):
    """Returns 'ok' or 'noop' (nothing to act on). Raises on failure."""
    nc = CFG["naive"]
    if action == "scroll":
        await goto_local(page, log)
        for _ in range(nc["scroll_steps"]):
            await page.mouse.wheel(0, nc["scroll_px"])
            await asyncio.sleep(0.3)
        return "ok"
    if action == "favourite":
        await goto_local(page, log)
        btn = page.locator(FAV_BTN)
        if not await btn.count():
            return "noop"
        await btn.first.click()
        counts["favourite"] += 1
        return "ok"
    if action == "follow":
        await goto_local(page, log)
        links = page.locator("a.status__display-name")
        n = await links.count()
        if not n:
            return "noop"
        await links.nth(random.randrange(min(n, 5))).click()
        fb = page.get_by_role("button", name=re.compile(r"^Follow$", re.I))
        try:
            await fb.first.wait_for(timeout=6000)
        except Exception:
            return "noop"                      # already following, or own profile
        await fb.first.click()
        counts["follow"] += 1
        return "ok"
    if action == "post":
        if "/home" not in page.url:
            await page.goto(f"{H.BASE}/home", wait_until="domcontentloaded")
        text = random.choice(CANNED_POSTS)
        await H.COMPOSE(page).fill(text)
        await H.POST_BTN(page).click()
        mem["posts"].append(text)
        counts["post"] += 1
        return "ok"
    if action == "reply":
        await goto_local(page, log)
        rb = page.locator('button[aria-label="Reply"]')
        n = await rb.count()
        if not n:
            return "noop"
        await rb.nth(random.randrange(min(n, 5))).click()
        text = random.choice(CANNED_REPLIES)
        await H.COMPOSE(page).fill(text)
        await H.POST_BTN(page).click()
        mem["replies"].append(text)
        counts["reply"] += 1
        return "ok"
    raise ValueError(action)


# ---------------------------------------------------------------- humanized actions
def dwell(rng):
    """Reading pause between actions: log-normal (mostly short, sometimes long), unlike naive's fixed 2 s."""
    d = CFG["human"]["dwell_s"]
    return min(d["max"], max(d["min"], rng.lognormvariate(math.log(d["median"]), d["sigma"])))


FORCE_ACTIONS = []          # test-human --actions: run these first (testing only; empty in the study)


def reply_timeout(model):
    t = CFG["human"]["reply_llm_timeout_s"]
    return t.get(model, t["default"]) if isinstance(t, dict) else t


def choose_human_action(counts, rng, remaining_s=10 ** 6, model=None):
    """Weighted pick within today's limits. A post or reply is only picked when the burst still has time to
    finish it (typing at human speed, plus the model's wait for a reply), so a slower model does not get
    its writes cut off more often than a fast one."""
    if FORCE_ACTIONS:
        return FORCE_ACTIONS.pop(0)
    hc = CFG["human"]
    need = {"post": hc["write_need_s"], "reply": hc["write_need_s"] + reply_timeout(model)}
    mix = {a: w for a, w in hc["action_mix"].items() if counts.get(a, 0) < hc["limits"].get(a, 10 ** 6)
           and remaining_s >= need.get(a, 0)}
    names, weights = zip(*mix.items())
    return rng.choices(names, weights)[0]


async def _status_text(button):
    """Text of the post a reply button belongs to (context for the reply)."""
    try:
        return (await button.locator("xpath=ancestor::article[1]").inner_text(timeout=2000))[:400]
    except Exception:
        return ""


async def human_action(page, action, mem, counts, log, rng, info, prepared, model=None):
    """Humanized version of naive_action: curved mouse paths, per-key typing, varied targets.
    Returns 'ok' or 'noop'; fills `info` with extra fields to log (text source etc.). Raises on failure."""
    hc = CFG["human"]
    if action == "idle":                                      # tab left open, nothing happening
        await page._hm.idle(rng.uniform(3, 8))
        return "ok"
    if action == "scroll":
        await goto_local(page, log)
        await page._hm.scroll(rng.randint(400, 1600))
        return "ok"
    if action == "favourite":
        await goto_local(page, log)
        btn = page.locator(FAV_BTN)
        n = await btn.count()
        if not n:
            return "noop"
        await page._hm.click(btn.nth(rng.randrange(min(n, 8))))
        counts["favourite"] += 1
        return "ok"
    if action == "follow":
        await goto_local(page, log)
        links = page.locator("a.status__display-name")
        n = await links.count()
        if not n:
            return "noop"
        await page._hm.click(links.nth(rng.randrange(min(n, 8))))
        fb = page.get_by_role("button", name=re.compile(r"^Follow$", re.I))
        try:
            await fb.first.wait_for(timeout=6000)
        except Exception:
            return "noop"
        await page._hm.idle(dwell(rng))                     # look at the profile first
        await page._hm.click(fb.first)
        counts["follow"] += 1
        return "ok"
    if action == "post":
        if "/home" not in page.url:
            await page.goto(f"{H.BASE}/home", wait_until="domcontentloaded")
        if prepared:
            text, source, err = prepared.pop()
        else:
            text, source, err = await C.get_text("post", hc["persona"], recent=mem["posts"], rng=rng, model=model)
        info.update(text_source=source, text_len=len(text), **({"text_error": err} if err else {}))
        await page._hm.type(H.COMPOSE(page), text)
        await page._hm.idle(rng.uniform(0.5, 2.0))           # re-read before sending
        await page._hm.click(H.POST_BTN(page))
        mem["posts"].append(text)
        mem["draft"] = None                                   # draft used: the next burst may write a new one
        counts["post"] += 1
        return "ok"
    if action == "reply":
        await goto_local(page, log)
        rb = page.locator('button[aria-label="Reply"]')
        n = await rb.count()
        if not n:
            return "noop"
        idx = rng.randrange(min(n, 8))
        for attempt in range(2):           # the timeline can re-render (e.g. our own new post) mid-click
            target = page.locator('button[aria-label="Reply"]').nth(idx)
            try:
                context = await _status_text(target)
                await page._hm.click(target)
                break
            except Exception as e:
                if attempt or "not attached" not in str(e):
                    raise
                await asyncio.sleep(1.0)
        # The model writes while the agent reads the post (pointer drifting), as a person would think.
        job = asyncio.ensure_future(C.get_text("reply", hc["persona"], context=context, rng=rng,
                                               timeout_s=reply_timeout(model), model=model))
        while not job.done():
            await page._hm.idle(min(1.5, rng.uniform(0.8, 1.6)))
        text, source, err = job.result()
        info.update(text_source=source, text_len=len(text), **({"text_error": err} if err else {}))
        await H.COMPOSE(page).wait_for()
        await page._hm.type(H.COMPOSE(page), text, click=False)   # keep the "@author " prefix intact
        await page._hm.idle(rng.uniform(0.4, 1.5))
        await page._hm.click(H.POST_BTN(page))
        mem["replies"].append(text)
        counts["reply"] += 1
        return "ok"
    raise ValueError(action)


# ---------------------------------------------------------------- input recorder
# The SAME script volunteers install as a userscript (server/probe/recorder.js): it records the input events
# the page sees (mouse x/y/time, buttons, wheel, key-press timing only) and sends them to the site's own
# collector. Agents get it injected here, so humans and bots are measured by identical code and channel.
INPUT_LOG = H.ROOT / "logs" / "input_b.jsonl"          # unused now: kept so old test commands still run
RECORDER_JS = (H.ROOT / "server" / "probe" / "recorder.js").read_text(encoding="utf-8")


async def start_input_recorder(ctx, sink, log):
    try:
        await ctx.add_init_script(RECORDER_JS)
    except Exception as e:                                   # never let the recorder break a burst
        log("input_rec_error", error=f"{type(e).__name__}: {str(e)[:120]}")


async def stop_input_recorder(page, sink, agent_id, agent, visit, burst):
    try:
        if not page.is_closed():
            await page.evaluate("window.__inFlush && window.__inFlush()")
            await asyncio.sleep(0.3)                          # let the beacon leave before the browser closes
    except Exception:
        pass


# ---------------------------------------------------------------- burst
class Watch:
    def __init__(self, browser):
        self.closing, self.unexpected = False, False
        browser.on("disconnected", lambda *_: setattr(self, "unexpected", self.unexpected or not self.closing))


async def run_burst(pw, agent_id, agent, sems, visit=0, burst=0, act=True, burst_s=None):
    log = AgentLog(agent_id, agent)
    mem = load_mem(agent_id)
    counts = today_counts(mem)
    human = agent["mode"] == "human"
    if act and counts["browser_s"] >= CFG["daily_budget_s"]:
        log("budget_skip", visit=visit, burst=burst, used_s=round(counts["browser_s"], 1))
        return
    state = H.ROOT / "state" / f"{agent['username']}.json"
    rng = random.Random(f"{agent_id}:{datetime.now():%Y-%m-%d}:{visit}:{burst}")
    model = agent.get("llm_model")
    prepared = []
    if act and human and counts["post"] < CFG["human"]["limits"]["post"]:
        # Write the post text BEFORE opening the browser, so a slow LLM never eats browser time.
        # An unused draft is kept for the next burst instead of asking the LLM again.
        if not mem.get("draft"):
            mem["draft"] = list(await C.get_text("post", CFG["human"]["persona"], recent=mem["posts"],
                                                 rng=rng, model=model))
            save_mem(agent_id, mem)
        prepared.append(tuple(mem["draft"]))
    cap = CFG["human"].get("burst_max_s", CFG["burst_max_s"]) if human else CFG["burst_max_s"]
    burst_s = min(burst_s or cap, cap)
    sem = sems[agent["provider"]]
    wait_t = time.time()
    async with sem:
        queued_ms = int((time.time() - wait_t) * 1000)
        t0 = time.time()
        deadline = t0 + burst_s
        browser, watch, status = None, None, "ok"
        input_sink = []
        n_ok = n_noop = n_err = n_cut = 0
        try:
            browser, ctx, page, connect_ms = await H.open_browser(pw, agent["provider"], state)
            watch = Watch(browser)
            if human:                                 # v2 input, sampled from the volunteers profile
                page._hm = HZ.Human(page, rng, agent_id, (P.VIEWPORT["width"], P.VIEWPORT["height"]))
            page.set_default_timeout(CFG["action_timeout_ms"])
            if act and CFG.get("record_input", True):
                await start_input_recorder(ctx, input_sink, log)
            log("burst_start", visit=visit, burst=burst, connect_ms=connect_ms, queued_ms=queued_ms,
                **getattr(browser, "_timing", {}))
            if act and burst == 0 and CFG.get("probe_each_visit", True):
                await run_probe(page, agent_id, log)
            if not await ensure_login(page, agent, log, plain=(agent["mode"] == "naive")):
                status = "login_failed"
            else:
                await ctx.storage_state(path=str(state))
                while act and time.time() < deadline - CFG["action_reserve_s"]:
                    if page.is_closed():
                        log("page_gone")
                        break
                    action = (choose_human_action(counts, rng, deadline - time.time(), model) if human
                              else choose_naive_action(counts))
                    info = {}
                    step = (human_action(page, action, mem, counts, log, rng, info, prepared, model) if human
                            else naive_action(page, action, mem, counts, log))
                    ta = time.time()
                    try:
                        res = await asyncio.wait_for(step, timeout=max(1.0, deadline - time.time()))
                        n_ok += res == "ok"
                        n_noop += res == "noop"
                        log("action", name=action, result=res, ms=int((time.time() - ta) * 1000), **info)
                    except asyncio.TimeoutError:
                        # the burst's time ran out mid-action: a scheduling cut, not a provider failure
                        n_cut += 1
                        log("action", name=action, result="cut", ms=int((time.time() - ta) * 1000))
                        break
                    except Exception as e:
                        n_err += 1
                        log("action", name=action, result="error", ms=int((time.time() - ta) * 1000),
                            error=f"{type(e).__name__}: {str(e)[:160]}")
                    await (page._hm.idle(dwell(rng)) if human else asyncio.sleep(CFG["naive"]["pause_s"]))
                if not page.is_closed():
                    await ctx.storage_state(path=str(state))
                if act and CFG.get("record_input", True):
                    await stop_input_recorder(page, input_sink, agent_id, agent, visit, burst)
        except Exception as e:
            status = "error"
            log("burst_error", error=f"{type(e).__name__}: {str(e)[:200]}")
        finally:
            if browser:
                if watch:
                    watch.closing = True
                await H.close_browser(browser)
        browser_s = round(time.time() - t0, 1)
    if act:
        counts["browser_s"] += browser_s
        counts["bursts"] += 1
    save_mem(agent_id, mem)
    log("burst_end", visit=visit, burst=burst, status=status, burst_s_planned=round(burst_s, 1),
        actions_ok=n_ok, actions_noop=n_noop,
        actions_error=n_err, actions_cut=n_cut, browser_s=browser_s, unexpected_disconnect=bool(watch and watch.unexpected))


# ---------------------------------------------------------------- schedule
def naive_schedule(start, window_min, visits):
    """Fixed, evenly spaced visit times: the same for every naive agent (a cron-style bot)."""
    if visits == 1:
        return [start]
    step = window_min / (visits - 1)
    return [start + timedelta(minutes=i * step) for i in range(visits)]


def human_schedule(agent_id, start, window_min):
    """Per-agent random visits (different every day and for every agent), 1-2 bursts per visit with random
    gaps and lengths, capped at max_bursts_per_day so the browser budget matches the naive agents.
    Seeded by agent + date, so a day's schedule can be reproduced. Returns [(time, visit, burst, burst_s)]."""
    hc = CFG["human"]
    rng = random.Random(f"sched:{agent_id}:{start:%Y-%m-%d}")
    span = window_min - 5 if window_min > 15 else window_min * 0.5      # leave room for the last bursts
    n_vis = rng.randint(*hc["visits_per_day"])
    spacing = min(hc["min_visit_spacing_min"], span / max(1, n_vis))
    for _ in range(500):
        ts = sorted(rng.uniform(0, span) for _ in range(n_vis))
        if all(b - a >= spacing for a, b in zip(ts, ts[1:])):
            break
    jobs, total = [], 0
    for v, t in enumerate(ts):
        off = 0.0
        for b in range(rng.randint(*hc["bursts_per_visit"])):
            if total >= hc["max_bursts_per_day"]:
                break
            length = rng.uniform(*hc["burst_len_s"])
            jobs.append((start + timedelta(minutes=t, seconds=off), v, b, length))
            off += length + 10 + rng.uniform(*hc["burst_gap_s"])        # +10 s for connect/release
            total += 1
    return jobs


async def run_day(agents, modes, window_min, visits, dry_run):
    start = datetime.now() + timedelta(seconds=5)
    jobs = []
    skip = set(CFG.get("skip_providers", []))
    for aid, a in agents.items():
        if a["mode"] not in modes or a["provider"] in skip:
            continue                                        # e.g. Browserbase once its free tier is exhausted
        if a["mode"] == "naive":
            for v, t in enumerate(naive_schedule(start, window_min, visits)):
                for b in range(CFG["naive"]["bursts_per_visit"]):
                    jobs.append((t + timedelta(seconds=b * 30), aid, v, b, None))
        else:
            for t, v, b, length in human_schedule(aid, start, window_min):
                jobs.append((t, aid, v, b, length))
    jobs.sort(key=lambda j: j[0])
    print(f"day window {window_min} min, {len(jobs)} bursts:")
    for t, aid, v, b, length in jobs:
        print(f"  {t:%H:%M:%S}  {aid:20} visit {v} burst {b}" + (f"  {length:.0f}s" if length else ""))
    if dry_run:
        return
    day_log = H.Logger("day", "-")
    day_log.path = LOG_PATH
    day_log.log("day_start", window_min=window_min, visits=visits, modes=sorted(modes), bursts=len(jobs),
                agents=[aid for aid, a in agents.items() if a["mode"] in modes])
    sems = {p: asyncio.Semaphore(n) for p, n in CFG["provider_concurrency"].items()}

    async def at(t, aid, v, b, length):
        await asyncio.sleep(max(0.0, (t - datetime.now()).total_seconds()))
        await run_burst(pw, aid, agents[aid], sems, v, b, burst_s=length)

    async with async_playwright() as pw:
        await asyncio.gather(*[at(*j) for j in jobs])
    day_log.log("day_end")


async def login_all(agents, only):
    sems = {p: asyncio.Semaphore(n) for p, n in CFG["provider_concurrency"].items()}
    async with async_playwright() as pw:
        await asyncio.gather(*[run_burst(pw, aid, a, sems, act=False)
                               for aid, a in agents.items() if not only or aid in only])


async def test_human(agents, user, provider, actions=()):
    """One humanized burst on a SPARE account (not one of the 10 study agents), logged to
    logs/workload_b_test.jsonl, so testing never adds activity to the study accounts or the study log."""
    global LOG_PATH, INPUT_LOG
    FORCE_ACTIONS.extend(actions)
    INPUT_LOG = H.ROOT / "logs" / "input_b_test.jsonl"
    study_users = {ag["username"] for ag in agents.values()}
    creds = {}
    for line in (H.ROOT / "state" / "bench_accounts.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            creds[r["username"]] = r
    if not user:
        user = next((u for u in sorted(creds) if u.startswith("bm_loc_") and u not in study_users
                     and (H.ROOT / "state" / f"{u}.json").exists()), None)
    if not user or user in study_users or user not in creds:
        raise SystemExit(f"need a spare account that is not a study agent (got {user})")
    LOG_PATH = H.ROOT / "logs" / "workload_b_test.jsonl"
    agent = {"provider": provider, "mode": "human", "persona": "regular", "username": user,
             "llm_model": CFG["human"]["models_by_slot"][0],
             "email": creds[user]["email"], "password": creds[user]["password"]}
    print(f"test burst: {user} via {provider} -> {LOG_PATH.name}")
    sems = {p: asyncio.Semaphore(n) for p, n in CFG["provider_concurrency"].items()}
    async with async_playwright() as pw:
        await run_burst(pw, f"test_{user}", agent, sems)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["init", "login", "burst", "day", "test-human"])
    ap.add_argument("--per-mode", type=int, default=0, help="init: grow to N naive + N humanized per provider")
    ap.add_argument("--user", help="test-human: a spare Workload A account (default: first unused local one)")
    ap.add_argument("--actions", nargs="+", default=[], help="test-human: force these actions first")
    ap.add_argument("--provider", default="local", help="test-human: provider to run through")
    ap.add_argument("--agent", nargs="+", default=[])
    ap.add_argument("--modes", nargs="+", default=["naive"])
    ap.add_argument("--window", type=float, default=CFG["window_minutes"], help="minutes")
    ap.add_argument("--visits", type=int, default=CFG["naive"]["visits_per_day"])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "init":
        return extend_agents(a.per_mode) if a.per_mode else init_agents()
    agents = load_agents()
    if a.cmd == "test-human":
        return await test_human(agents, a.user, a.provider, a.actions)
    if a.cmd == "login":
        return await login_all(agents, a.agent)
    if a.cmd == "burst":
        sems = {p: asyncio.Semaphore(n) for p, n in CFG["provider_concurrency"].items()}
        async with async_playwright() as pw:
            for aid in a.agent:
                await run_burst(pw, aid, agents[aid], sems)
        return
    await run_day(agents, set(a.modes), a.window, a.visits, a.dry_run)


if __name__ == "__main__":
    asyncio.run(main())
