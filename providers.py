"""Provider adapters: the ONLY place that knows how to reach each browser provider.

    open_browser(pw, provider, storage_state, headed) -> (browser, ctx, page, connect_ms)
                             browser._timing = {"create_ms", "cdp_ms"} splits connect_ms
    close_browser(browser)   -> disconnects AND releases the remote session (stops billing)

harness.py imports both from here (see the two-line edit in the instructions).

.env names:   BROWSERLESS_TOKEN (optional BROWSERLESS_REGION=sfo|lon|ams)
              BROWSERBASE_TOKEN (optional BROWSERBASE_PROJECT_ID)
              STEEL_TOKEN
              HYPERBROWSER_TOKEN
Install:      pip install browserbase steel-sdk hyperbrowser
Each SDK is imported only when its provider is used, so a local-only run needs none of them.
"""
import asyncio
import json
import os
import time
from pathlib import Path
from urllib.parse import quote

VIEWPORT = {"width": 1280, "height": 800}


async def _quiet(fn):
    """Await fn(); never raise (used for cleanup)."""
    try:
        await fn()
    except Exception:
        pass


async def _browserless(pw):
    token = os.environ["BROWSERLESS_TOKEN"]
    region = os.getenv("BROWSERLESS_REGION", "sfo")
    # Browserless re-applies its own 800x600 default viewport on navigation unless launched with
    # defaultViewport (page.set_viewport_size alone is lost after the first goto). Found 2026-11-10.
    launch = quote(json.dumps({"defaultViewport": VIEWPORT, "args": [f"--window-size={VIEWPORT['width']},{VIEWPORT['height']}"]}))
    browser = await pw.chromium.connect_over_cdp(f"wss://production-{region}.browserless.io?token={token}&launch={launch}")
    return browser, None, 0          # no separate session API: the session starts on CDP connect


async def _browserbase(pw):
    from browserbase import Browserbase
    bb = Browserbase(api_key=os.environ["BROWSERBASE_TOKEN"])
    kw = {"project_id": os.environ["BROWSERBASE_PROJECT_ID"]} if os.getenv("BROWSERBASE_PROJECT_ID") else {}
    t = time.time()
    session = await asyncio.to_thread(lambda: bb.sessions.create(**kw))
    create_ms = int((time.time() - t) * 1000)

    async def release():
        await asyncio.to_thread(lambda: bb.sessions.update(session.id, status="REQUEST_RELEASE", **kw))

    try:
        return await pw.chromium.connect_over_cdp(session.connect_url), release, create_ms
    except Exception:
        await _quiet(release)
        raise


async def _steel(pw):
    from steel import Steel
    key = os.environ["STEEL_TOKEN"]
    client = Steel(steel_api_key=key)
    t = time.time()
    session = await asyncio.to_thread(client.sessions.create)
    create_ms = int((time.time() - t) * 1000)

    async def release():
        await asyncio.to_thread(client.sessions.release, session.id)

    try:
        return await pw.chromium.connect_over_cdp(f"wss://connect.steel.dev?apiKey={key}&sessionId={session.id}"), release, create_ms
    except Exception:
        await _quiet(release)
        raise


async def _hyperbrowser(pw):
    from hyperbrowser import AsyncHyperbrowser
    client = AsyncHyperbrowser(api_key=os.environ["HYPERBROWSER_TOKEN"])
    t = time.time()
    try:
        session = await client.sessions.create()
        create_ms = int((time.time() - t) * 1000)
    except Exception:
        await _quiet(client.close)
        raise

    async def release():
        try:
            await client.sessions.stop(session.id)
        finally:
            await _quiet(client.close)

    try:
        return await pw.chromium.connect_over_cdp(session.ws_endpoint), release, create_ms
    except Exception:
        await _quiet(release)
        raise


CLOUD = {"browserless": _browserless, "browserbase": _browserbase, "steel": _steel, "hyperbrowser": _hyperbrowser}


RELEASE_FAILURES = Path(__file__).parent / "logs" / "release_failures.jsonl"


async def close_browser(browser):
    """Disconnect, then release the remote session (stops billing). Release is retried with backoff, and a
    final failure is logged: a silently leaked session keeps billing and blocks a concurrency slot
    (observed with Steel at its 10-session cap, 2026-11-10)."""
    await _quiet(browser.close)
    release = getattr(browser, "_release", None)
    if not release:
        return
    err = None
    for attempt in range(3):
        try:
            await release()
            return
        except Exception as e:
            err = e
            await asyncio.sleep(1.5 * (attempt + 1))
    try:
        with RELEASE_FAILURES.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.time(), "error": f"{type(err).__name__}: {str(err)[:200]}"}) + "\n")
    except Exception:
        pass


async def open_browser(pw, provider, storage_state, headed=False):
    t = time.time()
    if provider == "local":
        browser = await pw.chromium.launch(headless=not headed)
        browser._release = None
        browser._timing = {"create_ms": 0, "cdp_ms": int((time.time() - t) * 1000)}
        try:
            kw = {"storage_state": str(storage_state)} if storage_state.exists() else {}
            ctx = await browser.new_context(viewport=VIEWPORT, **kw)
            page = await ctx.new_page()
        except Exception:
            await close_browser(browser)
            raise
    elif provider in CLOUD:
        browser, release, create_ms = await CLOUD[provider](pw)
        browser._release = release
        # create_ms = provider REST call that allocates the session; cdp_ms = websocket/CDP attach
        browser._timing = {"create_ms": create_ms, "cdp_ms": int((time.time() - t) * 1000) - create_ms}
        try:
            # cloud browsers hand you a default context; use it (it is what the providers record/replay)
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context()
            if storage_state.exists():
                cookies = json.loads(storage_state.read_text()).get("cookies", [])
                if cookies:
                    await ctx.add_cookies(cookies)
            page = await ctx.new_page()
            await _quiet(lambda: page.set_viewport_size(VIEWPORT))
        except Exception:
            await close_browser(browser)
            raise
    else:
        raise ValueError(f"no adapter for provider '{provider}'")
    return browser, ctx, page, int((time.time() - t) * 1000)
