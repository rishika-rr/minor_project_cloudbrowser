"""Make each cloud browser produce one TLS ClientHello to our own server, for JA4 fingerprinting.

    .venv/bin/python tls_fingerprint.py [provider ...]      # default: all five
    .venv/bin/python tls_fingerprint.py --real <tag> <seconds>   # idle window while a real browser visits

Run ON THE VM, with a tcpdump on :443 running around it (see server/tls_capture.sh). For each provider it
opens the browser through providers.open_browser, loads the site once (one ClientHello from that provider's
egress), and records the capture window; parse_ja4.py then labels each ClientHello by window. The real-browser
mode just holds a labelled window open while you visit the site in a normal browser, for a human baseline.

Only the TLS handshake is used (cleartext). HTTP/2 settings are encrypted and would need server-side h2
introspection - out of scope here.
"""
import asyncio
import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
import providers as P                                       # noqa: E402
from playwright.async_api import async_playwright           # noqa: E402

URL = "https://mastodon.centralindia.cloudapp.azure.com/about"
PROVS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]
SCHED = Path("/tmp/ja4_schedule.json")


async def one(pw, prov, sched):
    t0 = time.time()
    ok, err = True, None
    try:
        b, ctx, page, ms = await P.open_browser(pw, prov, Path("state/__tls__.json"))
        try:
            await page.goto(URL, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(2)
        finally:
            await P.close_browser(b)
    except Exception as e:
        ok, err = False, f"{type(e).__name__}: {str(e)[:120]}"
    sched.append({"tag": prov, "t0": t0, "t1": time.time() + 1, "ok": ok, "err": err})
    print(f"{prov:14} {'ok' if ok else 'ERR ' + (err or '')}")


async def main():
    sched = json.loads(SCHED.read_text()) if SCHED.exists() else []
    if sys.argv[1:2] == ["--real"]:
        tag, secs = f"real_{sys.argv[2]}", float(sys.argv[3])
        t0 = time.time()
        print(f"Visit {URL} in your {sys.argv[2]} browser now - window open {secs:.0f}s ...")
        await asyncio.sleep(secs)
        sched.append({"tag": tag, "t0": t0, "t1": time.time(), "ok": True, "err": None})
    else:
        async with async_playwright() as pw:
            for prov in (sys.argv[1:] or PROVS):
                await one(pw, prov, sched)
                await asyncio.sleep(2)
    SCHED.write_text(json.dumps(sched))
    print(f"schedule ({len(sched)} windows) -> {SCHED}")


if __name__ == "__main__":
    asyncio.run(main())
