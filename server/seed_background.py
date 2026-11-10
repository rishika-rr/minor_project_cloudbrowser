"""
Seed the Mastodon test server with background accounts' profiles, a follow graph,
a few posts each, and some favourites, so the experiment accounts have a living feed.

Run on the VM (or anywhere) after create_background_accounts.sh produced
background_tokens.txt:

    sudo apt install -y python3-requests     # once, on the VM
    python3 seed_background.py

Safe to re-run: finished steps are recorded in seed_done.json.
These accounts are infrastructure, not experiment subjects: exclude them from analysis.
"""
import json
import os
import random
import time

import requests

BASE = os.getenv("MASTODON_BASE", "https://mastodon.centralindia.cloudapp.azure.com")
TOKEN_FILE = "background_tokens.txt"
DONE_FILE = "seed_done.json"

PROFILES = {
    "bg_ava": {
        "display_name": "Ava Rao",
        "note": "Platform engineer. Cloud costs, observability, and too many dashboards.",
        "posts": [
            "Reminder that the cheapest server is the one you remembered to turn off. #cloud",
            "Spent the morning shaving 200ms off a cold start. The culprit was a config file read on every request. #performance",
            "Hot take: good logs beat clever dashboards. Write the log line you'll want at 3am. #observability",
            "Our staging bill dropped 40% after we added auto-shutdown. Boring wins. #devops",
        ],
    },
    "bg_ben": {
        "display_name": "Ben Carter",
        "note": "Interface designer. Spacing, type, and tiny delightful details.",
        "posts": [
            "Padding is a design decision, not leftover space. #design",
            "Tried a new type scale today. Two sizes fewer, and the page already feels calmer. #typography",
            "If your empty state looks broken, users will assume your app is. Design the empty state first. #ux",
            "Dark mode isn't an inverted palette, it's its own palette. #ui",
        ],
    },
    "bg_chloe": {
        "display_name": "Chloe Mehta",
        "note": "Data scientist. Plots first, models second.",
        "posts": [
            "Plot your data before you model it. Every time. #datascience",
            "A confusion matrix tells you more than a headline accuracy number ever will. #ml",
            "Spent an hour debugging a leak. The test set had been used for feature selection. Classic. #machinelearning",
            "Small, well-labelled datasets keep beating big messy ones on my projects. #data",
        ],
    },
    "bg_dev": {
        "display_name": "Dev Malhotra",
        "note": "Open-source tinkerer. Terminal-first, docs-always.",
        "posts": [
            "Wrote docs for a function I thought was obvious. Found two bugs while explaining it. #opensource",
            "A good CLI error message saves a hundred support questions. #cli",
            "Finally set up pre-commit hooks everywhere. My future self says thanks. #git",
            "Small pull requests get reviewed. Big ones get a thumbs-up emoji and a prayer. #codereview",
        ],
    },
    "bg_elena": {
        "display_name": "Elena Fischer",
        "note": "Product person. Coffee, calendars, and focus time.",
        "posts": [
            "Blocking two hours of focus time each morning changed my whole week. #productivity",
            "The best meeting is the one that became a short written update. #remotework",
            "Roadmaps are promises about problems, not about features. #product",
            "Second coffee, first real idea of the day. #coffee",
        ],
    },
}


def load_tokens():
    tokens = {}
    with open(TOKEN_FILE, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 3 and parts[0] == "TOKEN":
                tokens[parts[1]] = parts[2]
    if not tokens:
        raise SystemExit("No tokens found. Run create_background_accounts.sh first.")
    return tokens


def load_done():
    if os.path.isfile(DONE_FILE):
        with open(DONE_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_done(done):
    with open(DONE_FILE, "w", encoding="utf-8") as f:
        json.dump(done, f, indent=2)


def call(token, method, path, **kwargs):
    """One API call with a simple retry on rate limiting."""
    for _ in range(3):
        r = requests.request(
            method, f"{BASE}{path}",
            headers={"Authorization": f"Bearer {token}"}, timeout=30, **kwargs,
        )
        if r.status_code == 429:
            time.sleep(15)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError(f"Rate limited too many times on {path}")


def main():
    tokens = load_tokens()
    done = load_done()

    # Look up each account's id.
    ids = {}
    for name, token in tokens.items():
        ids[name] = call(token, "GET", "/api/v1/accounts/verify_credentials")["id"]
        print(f"{name}: account id {ids[name]}")

    # 1. Profiles
    for name, token in tokens.items():
        state = done.setdefault(name, {})
        if state.get("profile"):
            continue
        p = PROFILES.get(name)
        if p:
            call(token, "PATCH", "/api/v1/accounts/update_credentials",
                 data={"display_name": p["display_name"], "note": p["note"]})
            print(f"{name}: profile set")
        state["profile"] = True
        save_done(done)

    # 2. Follow graph: everyone follows everyone else
    for name, token in tokens.items():
        state = done[name]
        if state.get("follows"):
            continue
        for other, other_id in ids.items():
            if other != name:
                call(token, "POST", f"/api/v1/accounts/{other_id}/follow")
                time.sleep(0.5)
        print(f"{name}: followed {len(ids) - 1} accounts")
        state["follows"] = True
        save_done(done)

    # 3. Seed posts
    for name, token in tokens.items():
        state = done[name]
        if state.get("posts"):
            continue
        posts = PROFILES.get(name, {}).get("posts", [])
        for text in posts:
            call(token, "POST", "/api/v1/statuses", data={"status": text, "visibility": "public"})
            time.sleep(random.uniform(1.0, 3.0))
        print(f"{name}: posted {len(posts)} seed posts")
        state["posts"] = True
        save_done(done)

    # 4. Some favourites between accounts, so posts show activity
    for name, token in tokens.items():
        state = done[name]
        if state.get("favourites"):
            continue
        for other, other_id in ids.items():
            if other == name:
                continue
            statuses = call(token, "GET", f"/api/v1/accounts/{other_id}/statuses", params={"limit": 3})
            for s in statuses:
                if random.random() < 0.6:
                    call(token, "POST", f"/api/v1/statuses/{s['id']}/favourite")
                    time.sleep(0.5)
        print(f"{name}: favourites done")
        state["favourites"] = True
        save_done(done)

    print("Seeding complete.")


if __name__ == "__main__":
    main()
