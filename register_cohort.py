"""Register the accounts in accounts.json on the Mastodon server, each through ITS OWN
provider (browserless / local), confirm the email via Mailpit, and save a logged-in
session to state/<account>.json, which harness.py picks up.

Put this file next to harness.py; config lives in config/.

Usage:
  python register_cohort.py --account local_poster --headed     # try ONE account first
  python register_cohort.py --cohort local --headed
  python register_cohort.py --cohort browserless
  python register_cohort.py --cohort local --force              # redo accounts that already have a state file

Needs:
  - the SSH tunnel to Mailpit open:  ssh -L 8025:127.0.0.1:8025 -i RISHISVM_key.pem azureuser@<server>
  - optional .env line:              MAILPIT_URL=http://127.0.0.1:8025
Accounts whose password is "CHANGE_ME" get a random password, written back to accounts.json
(keep that file out of git).
"""
import argparse
import asyncio
import json
import os
import re
import secrets
import time

import requests
from playwright.async_api import async_playwright
from providers import close_browser

import harness as H

MAILPIT = os.getenv("MAILPIT_URL", "http://127.0.0.1:8025")
ACCOUNTS_PATH = H.CONFIG / "accounts.json"


def save_accounts():
    ACCOUNTS_PATH.write_text(json.dumps(H.ACCOUNTS, indent=1))


def get_confirmation_link(email, timeout=90):
    """Poll Mailpit until the confirmation email for this address arrives (blocking)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = requests.get(f"{MAILPIT}/api/v1/search", params={"query": f"to:{email}"}, timeout=10)
        messages = r.json().get("messages") or []
        if messages:
            msg = requests.get(f"{MAILPIT}/api/v1/message/{messages[0]['ID']}", timeout=10).json()
            body = (msg.get("Text") or "") + (msg.get("HTML") or "")
            m = re.search(r'https?://[^\s"<>]+confirmation_token=[^\s"<>]+', body)
            if m:
                return m.group(0).replace("&amp;", "&")
        time.sleep(2)
    raise TimeoutError(f"No confirmation email for {email} within {timeout}s (is the SSH tunnel to Mailpit open?)")


async def register_one(acc_id, headed=False, force=False):
    acct = H.ACCOUNTS[acc_id]
    provider = acct["provider"]
    state_path = H.ROOT / "state" / f"{acc_id}.json"
    log = H.Logger(acc_id, provider)

    if state_path.exists() and not force:
        print(f"[{acc_id}] already has a saved session, skipping (use --force to redo)")
        return

    # Give the account a real password before anything else, and save it straight away.
    if acct["password"] == "CHANGE_ME":
        acct["password"] = secrets.token_urlsafe(14)
        save_accounts()

    status = "ok"
    reg_ms = confirm_ms = 0
    async with async_playwright() as pw:
        browser = None
        try:
            # No saved state yet, so this opens a fresh, logged-out browser on the provider.
            browser, ctx, page, connect_ms = await H.open_browser(pw, provider, state_path, headed)
            log.log("connected", connect_ms=connect_ms, purpose="register")
            browser.on("disconnected", lambda: log.log("disconnected"))
            page.set_default_timeout(20000)

            # ---- sign up ----
            t0 = time.time()
            await page.goto(f"{H.BASE}/auth/sign_up", wait_until="domcontentloaded")
            await H.pause(1, 2)
            agree = page.get_by_role("button", name=re.compile(r"^(I agree|Accept|Continue)", re.I))
            if await agree.count():
                await H.human_click(page, agree.first)

            username_box = page.locator('input[name="user[account_attributes][username]"]')
            await username_box.wait_for(state="visible", timeout=20000)
            await H.human_type(page, username_box, acct["username"])
            await H.human_type(page, page.locator('input[name="user[email]"]'), acct["email"])
            await H.human_type(page, page.locator('input[name="user[password]"]'), acct["password"])
            await H.human_type(page, page.locator('input[name="user[password_confirmation]"]'), acct["password"])
            checkbox = page.locator('input#user_agreement')
            if await checkbox.count():
                    await checkbox.check()
            await H.pause(0.8, 1.8)
            await H.human_click(page, page.get_by_role("button", name=re.compile(r"sign up", re.I)))
            await page.wait_for_load_state("domcontentloaded")
            reg_ms = int((time.time() - t0) * 1000)
            log.log("signup_submitted", ms=reg_ms)

            # ---- confirm email through Mailpit, then log in ----
            t1 = time.time()
            link = await asyncio.to_thread(get_confirmation_link, acct["email"])
            await page.goto(link, wait_until="domcontentloaded")
            await H.pause(1, 2)
            await page.goto(f"{H.BASE}/auth/sign_in", wait_until="domcontentloaded")
            await H.pause(1, 2)
            email_box = page.locator('input[name="user[email]"]')
            if await email_box.count():  # not auto-logged-in, so use the form
                await H.human_type(page, email_box, acct["email"])
                await H.human_type(page, page.locator('input[name="user[password]"]'), acct["password"])
                await H.human_click(page, page.get_by_role("button", name=re.compile(r"^log in$|^login$", re.I)).first)
            await page.wait_for_function("() => !location.pathname.startsWith('/auth')", timeout=25000)
            confirm_ms = int((time.time() - t1) * 1000)
            log.log("registered", register_ms=reg_ms, confirm_login_ms=confirm_ms)

            await ctx.storage_state(path=str(state_path))
            await page.screenshot(path=str(H.ROOT / "shots" / f"register_{acc_id}.png"))
        except Exception as e:
            status = "error"
            log.log("register_error", error=str(e)[:300])
        finally:
            if browser:
                try:
                    await close_browser(browser)
                except Exception:
                    pass
    log.log("register_end", status=status)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--account")
    ap.add_argument("--cohort")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if not a.account and not a.cohort:
        ap.error("give --account or --cohort")

    ids = [a.account] if a.account else [k for k, v in H.ACCOUNTS.items() if v["provider"] == a.cohort]
    for i, acc_id in enumerate(ids):
        await register_one(acc_id, a.headed, a.force)
        if i < len(ids) - 1:
            await H.pause(20, 60)  # space signups out like separate visitors


if __name__ == "__main__":
    asyncio.run(main())
