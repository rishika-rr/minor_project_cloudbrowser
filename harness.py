"""Cloud-browser comparison harness (Mastodon testbed).

Usage:
  python harness.py run --account local_poster            # one session
  python harness.py run --cohort browserless              # all accounts in a cohort, sequentially
  python harness.py run --cohort local --headed

Env (.env): MASTODON_URL, BROWSERLESS_TOKEN, BROWSERLESS_REGION (sfo|lon|ams, default sfo)
UNTESTED against your server: selectors may need a tweak. Errors are logged as events.
"""
import argparse, asyncio, json, math, os, random, re, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from providers import open_browser, close_browser

from dotenv import load_dotenv
from playwright.async_api import async_playwright

load_dotenv()
ROOT = Path(__file__).parent
BASE = os.getenv("MASTODON_URL", "https://mastodon.centralindia.cloudapp.azure.com").rstrip("/")
for d in ("state", "memory", "logs", "shots"):
    (ROOT / d).mkdir(exist_ok=True)

CONFIG = ROOT / "config"
PERSONAS = json.loads((CONFIG / "personas.json").read_text())
ACCOUNTS = json.loads((CONFIG / "accounts.json").read_text())


# ---------- event logger ----------
class Logger:
    def __init__(self, account, provider):
        self.account, self.provider = account, provider
        self.session_id = uuid.uuid4().hex[:8]
        self.path = ROOT / "logs" / "events.jsonl"
        self.t0 = time.time()

    def log(self, type_, **data):
        row = {"ts": datetime.now(timezone.utc).isoformat(), "t": round(time.time() - self.t0, 3),
               "session": self.session_id, "account": self.account, "provider": self.provider,
               "type": type_, **data}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        print(f"[{self.account}] {type_} {data if data else ''}")


# ---------- humanization ----------
async def pause(lo=0.4, hi=1.6):
    await asyncio.sleep(random.uniform(lo, hi))


async def human_move(page, x, y):
    """Move the mouse along a quadratic curve with jitter."""
    sx, sy = getattr(page, "_mx", random.uniform(100, 400)), getattr(page, "_my", random.uniform(100, 300))
    cx, cy = (sx + x) / 2 + random.uniform(-80, 80), (sy + y) / 2 + random.uniform(-80, 80)
    steps = random.randint(14, 28)
    for i in range(1, steps + 1):
        t = i / steps
        px = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t ** 2 * x
        py = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t ** 2 * y
        await page.mouse.move(px, py)
        await asyncio.sleep(random.uniform(0.004, 0.02))
    page._mx, page._my = x, y


async def human_click(page, locator):
    await locator.scroll_into_view_if_needed()
    box = await locator.bounding_box()
    if not box:
        await locator.click()
        return
    x = box["x"] + box["width"] * random.uniform(0.3, 0.7)
    y = box["y"] + box["height"] * random.uniform(0.3, 0.7)
    await human_move(page, x, y)
    await asyncio.sleep(random.uniform(0.08, 0.3))
    await page.mouse.down()
    await asyncio.sleep(random.uniform(0.04, 0.12))
    await page.mouse.up()


async def human_type(page, locator, text, click=True):
    """click=False: the field already has focus (e.g. a reply box Mastodon pre-fills with "@author " and
    focuses with the caret at the end); clicking would put the caret at a random spot inside the mention."""
    if click:
        await human_click(page, locator)
    else:
        await locator.focus()
        await page.keyboard.press("Control+End")
    for ch in text:
        await page.keyboard.type(ch)
        d = random.gauss(0.11, 0.04)
        if ch in " .,":
            d += random.uniform(0.05, 0.2)
        if random.random() < 0.02:
            d += random.uniform(0.4, 1.0)  # thinking pause
        await asyncio.sleep(max(0.03, d))


async def human_scroll(page, total=None):
    await human_move(page, random.uniform(480, 760), random.uniform(300, 500))
    total = total or random.randint(600, 2200)
    done = 0
    while done < total:
        step = random.randint(80, 320)
        await page.mouse.wheel(0, step)
        done += step
        await asyncio.sleep(random.uniform(0.2, 1.4))
        if random.random() < 0.1:
            await asyncio.sleep(random.uniform(1.5, 4))  # dwell on a post

# ---------- memory ----------
def load_memory(acc):
    p = ROOT / "memory" / f"{acc}.json"
    return json.loads(p.read_text()) if p.exists() else {"posts": [], "replies": [], "favourites": 0, "sessions": 0, "day_counts": {}}


def save_memory(acc, m):
    (ROOT / "memory" / f"{acc}.json").write_text(json.dumps(m, indent=1))


# ---------- text generation (LLM hook) ----------
FALLBACK_POSTS = [
    "Latency is mostly a geography problem wearing a software costume.",
    "Spent the morning deleting automation I wrote last month. Progress.",
    "Small config change, big difference. Always check the defaults.",
    "Cloud bills are just logs with consequences.",
    "Coffee, a quiet terminal, and a green dashboard. Rare combination.",
]
FALLBACK_REPLIES = ["Fair point.", "Same experience here.", "Interesting, thanks for sharing.", "Hadn't thought of it that way."]


async def generate_text(persona, kind, context, log):
    """Plug an LLM in here (one model, fixed temperature, for every provider).
    Returns (text, used_fallback). Until an LLM is wired up it always falls back."""
    log.log("llm_fallback", kind=kind)
    return random.choice(FALLBACK_POSTS if kind == "post" else FALLBACK_REPLIES), True


# ---------- agent: scripted policy driven by persona.action_mix ----------
def choose_action(persona, mem, today):
    mix = dict(persona["action_mix"])
    counts = mem["day_counts"].setdefault(today, {"post": 0, "reply": 0})
    if counts["post"] >= persona["limits"]["posts_per_day"]:
        mix.pop("post", None)
    if counts["reply"] >= persona["limits"]["replies_per_day"]:
        mix.pop("reply", None)
    names, weights = zip(*mix.items())
    return random.choices(names, weights)[0]


# Scoped to the compose form: feed posts also have buttons named "Reply", and an unscoped
# selector clicked one of those instead of submitting (found 2026-11-12).
COMPOSE = lambda page: page.locator(".compose-form textarea").first
POST_BTN = lambda page: page.locator(".compose-form button[type='submit']").first

async def timed_goto(page, url, log):
    t = time.time()
    await page.goto(url, wait_until="domcontentloaded")
    log.log("nav", url=url.replace(BASE, ""), ms=int((time.time() - t) * 1000))


async def goto_feed(page, log):
    # /home is empty until an account follows people; the local timeline always has the bg posts
    if "/public/local" not in page.url:
        await timed_goto(page, f"{BASE}/public/local", log)
        await pause(1, 2)

async def do_action(page, action, persona, mem, log, today):
    if action == "scroll":
        await goto_feed(page, log)
        await human_scroll(page)
    elif action == "favourite":
        await goto_feed(page, log)
        btns = page.locator('button[aria-label="Favorite"], button[aria-label="Favourite"]')
        n = await btns.count()
        if n:
            await human_scroll(page, random.randint(200, 600))
            await human_click(page, btns.nth(random.randrange(min(n, 6))))
            mem["favourites"] += 1
    elif action == "follow":
        await goto_feed(page, log)
        await pause(1, 2)
        links = page.locator("a.status__display-name")
        if await links.count():
            await human_click(page, links.nth(random.randrange(min(await links.count(), 5))))
            await pause(1, 2)
            fb = page.get_by_role("button", name=re.compile(r"^Follow$", re.I))
            if await fb.count():
                await human_click(page, fb.first)
    elif action == "post":
        text, _ = await generate_text(persona, "post", mem["posts"][-3:], log)
        await page.goto(f"{BASE}/home")
        await pause(1, 2)
        await human_type(page, COMPOSE(page), text)
        await pause(0.5, 1.5)
        await human_click(page, POST_BTN(page))
        mem["posts"].append(text)
        mem["day_counts"][today]["post"] += 1
    elif action == "reply":
        await goto_feed(page, log)
        await pause(1, 2)
        rb = page.locator('button[aria-label="Reply"]')
        if await rb.count():
            await human_click(page, rb.nth(random.randrange(min(await rb.count(), 5))))
            await pause(0.8, 1.6)
            text, _ = await generate_text(persona, "reply", None, log)
            await human_type(page, COMPOSE(page), text)
            await pause(0.5, 1.2)
            await human_click(page, POST_BTN(page))
            mem["replies"].append(text)
            mem["day_counts"][today]["reply"] += 1


# ---------- session runner ----------
async def ensure_logged_in(page, acct, log):
    await page.goto(f"{BASE}/home", wait_until="domcontentloaded")
    await pause(1, 2)
    if await page.locator("textarea, [contenteditable]").count() and "sign_in" not in page.url and "/about" not in page.url:
        log.log("session_ok")
        return True
    log.log("session_lost")
    t = time.time()
    await page.goto(f"{BASE}/auth/sign_in", wait_until="domcontentloaded")
    await human_type(page, page.locator('input[name="user[email]"]'), acct["email"])
    await human_type(page, page.locator('input[name="user[password]"]'), acct["password"])
    await human_click(page, page.get_by_role("button", name=re.compile(r"log in|login", re.I)).first)
    await page.wait_for_function("() => !location.pathname.startsWith('/auth')", timeout=25000)
    ok = "sign_in" not in page.url
    log.log("login", ok=ok, ms=int((time.time() - t) * 1000))
    return ok


async def run_session(acc_id, headed=False):
    acct = ACCOUNTS[acc_id]
    persona = PERSONAS[acct["archetype"]]
    provider = acct["provider"]
    log = Logger(acc_id, provider)
    state_path = ROOT / "state" / f"{acc_id}.json"
    mem = load_memory(acc_id)
    today = datetime.now().strftime("%Y-%m-%d")
    minutes = random.uniform(*persona["session_minutes"])
    status, actions = "ok", 0
    async with async_playwright() as pw:
        browser = None 
        try:
            browser, ctx, page, connect_ms = await open_browser(pw, provider, state_path, headed)
            log.log("connected", connect_ms=connect_ms)
            page.on("close", lambda: log.log("page_closed"))
            browser.on("disconnected", lambda: log.log("disconnected"))
            if not await ensure_logged_in(page, acct, log):
                status = "login_failed"
            else:
                await ctx.storage_state(path=str(state_path))  # save right after login
                end = time.time() + minutes * 60
                while time.time() < end:
                    if page.is_closed():
                        log.log("page_gone_early")
                        break
                    action = choose_action(persona, mem, today)
                    log.log("action", name=action)
                    try:
                        await do_action(page, action, persona, mem, log, today)
                        actions += 1
                        log.log("action_ok", name=action)
                    except Exception as e:
                        log.log("action_error", name=action, error=str(e)[:200])
                    await pause(2, 8)
            await ctx.storage_state(path=str(state_path))
            await page.screenshot(path=str(ROOT / "shots" / f"{acc_id}_{log.session_id}.png"))
        except Exception as e:
            status = "error"
            log.log("session_error", error=str(e)[:300])
        finally:
            if browser:
                try:
                    await close_browser(browser)
                except Exception:
                    pass
    mem["sessions"] += 1
    save_memory(acc_id, mem)
    log.log("session_end", status=status, actions=actions, minutes=round(minutes, 1))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run"])
    ap.add_argument("--account")
    ap.add_argument("--cohort")
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    ids = [a.account] if a.account else [k for k, v in ACCOUNTS.items() if v["provider"] == a.cohort]
    random.shuffle(ids)
    for i in ids:
        await run_session(i, a.headed)
        await pause(5, 15)


if __name__ == "__main__":
    asyncio.run(main())
