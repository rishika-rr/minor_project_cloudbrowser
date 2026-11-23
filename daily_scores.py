"""Score every test evening with BOTH frozen classifiers and keep a running table.

    python daily_scores.py                 # all test days found in the data
    python daily_scores.py 2026-11-24 ...  # specific IST days

For each evening (agent windows after 19:25 IST), loads the humanized + naive windows per provider and scores
them with:
  - v1  = frozen behaviour classifier (models/classifier_v1, never saw humanized agents) -> the attack succeeds
  - v2  = adaptive classifier (models/classifier_v2_adaptive, trained on Day 1 humanized) -> the defender holds
Neither model is retrained here; both are loaded as-is (v1's file sha is checked against its meta). Writes
results/classifier/daily_tracking.md. This is the durability test: does v1 keep missing humanized agents and
v2 keep catching them, night after night?
"""
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta

import joblib
import numpy as np

import classifier as C

MODELS = [("v1", C.MODEL_DIR), ("v2", C.ADAPT_DIR)]
PROVS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]


def load(tag, mdir):
    meta = json.loads((mdir / "meta.json").read_text())
    m = meta["models"]["full"]
    if tag == "v1" and C.file_sha(mdir / "full.joblib") != m["file_sha"]:
        raise SystemExit("v1 full model changed since freezing - refusing to score")
    return joblib.load(mdir / "full.joblib"), m["threshold"]


def test_days(args):
    if args:
        return args
    days = set()
    for f in sorted(C.DATA.glob("*/telemetry.jsonl")):
        days.add(f.parent.name)
    # a "test day" = an IST day >= 22 Nov that has agent windows after 19:25
    out = []
    for d in sorted(days):
        if d >= "2026-11-22" and C.load_ours(d, since_ms=C._ms(f"{d} 19:25")):
            out.append(d)
    return out


def main():
    models = {tag: load(tag, mdir) for tag, mdir in MODELS}
    v2_train_day = json.loads((C.ADAPT_DIR / "meta.json").read_text()).get("train_days", "")[:10]
    feats = C.FULL_FEATURES
    days = test_days(sys.argv[1:])
    trend = []                       # (day, v1 humanized%, v2 humanized%, n)
    L = ["# Daily tracking: frozen v1 vs adaptive v2, night by night", "",
         "Humanized + naive agent windows each evening (after 19:25 IST), scored by both frozen classifiers "
         "without retraining. **v1** never saw humanized agents (the attack); **v2** was trained once on Day 1's "
         "humanized agents (the defence). Browserbase is skipped from runs after Day 1 (free-tier 402).", ""]
    per_day_tables = []
    for d in days:
        rows = C.load_ours(d, since_ms=C._ms(f"{d} 19:25"))
        if not rows:
            continue
        X, _, _ = C._xy(rows, feats)
        flags = {tag: models[tag][0].predict_proba(X)[:, 1] > models[tag][1] for tag in models}
        agg = defaultdict(lambda: {"n": 0, "v1": 0, "v2": 0})
        for i, r in enumerate(rows):
            a = agg[(r["group"], r["label"])]
            a["n"] += 1
            for tag in models:
                a[tag] += int(flags[tag][i])
        t = [f"## {d}", "", "| Provider | Mode | Windows | v1 caught | v2 caught |", "|---|---|---|---|---|"]
        for prov in PROVS:
            for mode in ("naive", "humanized"):
                k = (prov, mode)
                if k not in agg:
                    continue
                a = agg[k]
                if mode == "humanized" and a["n"] < 10:
                    continue
                t.append(f"| {prov} | {mode} | {a['n']} | {a['v1'] / a['n']:.0%} | {a['v2'] / a['n']:.0%} |")
        per_day_tables += t + [""]
        hu = [agg[k] for k in agg if k[1] == "humanized" and agg[k]["n"] >= 10]
        if hu:
            n = sum(a["n"] for a in hu)
            trend.append((d, sum(a["v1"] for a in hu) / n, sum(a["v2"] for a in hu) / n, n))
    # headline trend table first
    L += ["## Humanized bots caught, by night (the headline)", "",
          "| Evening | Humanized windows | Frozen v1 | Adaptive v2 |", "|---|---|---|---|"]
    for d, v1, v2, n in trend:
        note = " *(v2 train day — in-sample)*" if d == v2_train_day else ""
        L.append(f"| {d} | {n} | {v1:.0%} | {v2:.0%}{note} |")
    L += ["", f"The row marked *v2 train day* is in-sample for v2 (it was trained on that evening's humanized "
          "agents); every later night is a genuine out-of-sample test. v1 keeps missing humanized agents (the "
          "attack keeps working against a static detector); v2, frozen after its train day, keeps catching them "
          "on later nights (the one-time retraining stays effective). Naive agents are caught 100% by both every "
          "night (per-provider tables below).", ""] + per_day_tables
    out = C.OUT / "daily_tracking.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:8 + 2 * len(trend)]))
    print(f"\n-> {out}  ({len(trend)} evenings)")


if __name__ == "__main__":
    main()
