"""Connectivity check: connect to each provider, load /about once, release. A few seconds each.

Run this BEFORE the benchmark. It validates tokens, SDK installs and the adapters, and
prints the provider's connect time and the server page load time.

Usage:  python check_providers.py
        python check_providers.py --providers steel hyperbrowser
"""
import argparse
import asyncio
import time

from playwright.async_api import async_playwright

import harness as H

ALL = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]


async def check(pw, provider):
    browser = None
    try:
        browser, ctx, page, connect_ms = await H.open_browser(pw, provider, H.ROOT / "state" / "_none.json", False)
        t = time.time()
        await page.goto(f"{H.BASE}/about", wait_until="domcontentloaded", timeout=30000)
        nav_ms = int((time.time() - t) * 1000)
        print(f"OK    {provider:13} connect {connect_ms:>5} ms | /about {nav_ms:>5} ms | {await page.title()!r}")
        return True
    except Exception as e:
        print(f"FAIL  {provider:13} {type(e).__name__}: {str(e)[:220]}")
        return False
    finally:
        if browser:
            await H.close_browser(browser)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--providers", nargs="+", default=ALL)
    a = ap.parse_args()
    async with async_playwright() as pw:
        results = [await check(pw, p) for p in a.providers]      # one at a time: respects free-tier concurrency
    print(f"\n{sum(results)}/{len(results)} providers OK")


if __name__ == "__main__":
    asyncio.run(main())
