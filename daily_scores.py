"""Score every test evening with the saved classifiers and keep a running table.

    python daily_scores.py                 # all test evenings in the data
    python daily_scores.py 2026-11-24 ...  # specific IST days

Each evening (agent windows after 19:25 IST, that day only) is scored, without retraining, by
  v1    = models/classifier_v1           (never saw humanized agents)
  v2    = models/classifier_v2_adaptive  (saved v2; trained on Tests 1 and 2, so in-sample there)
  v2-T1 = models/classifier_v2_test1only (corrected replication; trained on Test 1 only)
Writes results/classifier/daily_tracking.md.
"""
import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta

import joblib
import numpy as np

import classifier as C

MODELS = [("v1", C.MODEL_DIR), ("v2", C.ADAPT_DIR), ("v2t1", C.CLEAN_DIR)]
IN_SAMPLE = {"v1": (), "v2": ("2026-11-22", "2026-11-23"), "v2t1": ("2026-11-22",)}
PROVS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]


def load(tag, mdir):
    meta = json.loads((mdir / "meta.json").read_text())
    m = meta["models"]["full"]
    if "file_sha" in m and C.file_sha(mdir / "full.joblib") != m["file_sha"]:
        raise SystemExit(f"{tag} full model changed since it was saved - refusing to score")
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
        if d >= "2026-11-22" and C.evening(d):
            out.append(d)
    return out


def main():
    models = {tag: load(tag, mdir) for tag, mdir in MODELS}
    feats = C.FULL_FEATURES
    days = test_days(sys.argv[1:])
    trend = []                       # (day, v1 humanized%, v2 humanized%, n)
    L = ["# Daily tracking: the saved classifiers, evening by evening", "",
         "Agent windows of each evening only (after 19:25 IST), scored without retraining. **v1** never saw humanized "
         "agents. **v2** (saved) was trained on Tests 1 and 2. **v2-T1** is the corrected replication trained on Test 1 "
         "only. * = in-sample for that model. Browserbase is absent from Test 3 on (free tier exhausted).", "",
         "> Corrected 2026-11-29: earlier versions counted each evening plus all later ones (790 / 562 / 378 / 191 "
         "humanized windows).", ""]
    per_day_tables = []
    for d in days:
        rows = C.evening(d)
        if not rows:
            continue
        X, _, _ = C._xy(rows, feats)
        flags = {tag: models[tag][0].predict_proba(X)[:, 1] > models[tag][1] for tag in models}
        agg = defaultdict(lambda: {"n": 0, "v1": 0, "v2": 0, "v2t1": 0})
        for i, r in enumerate(rows):
            a = agg[(r["group"], r["label"])]
            a["n"] += 1
            for tag in models:
                a[tag] += int(flags[tag][i])
        t = [f"## {d}", "", "| Provider | Mode | Windows | v1 | v2 | v2-T1 |", "|---|---|---|---|---|---|"]
        for prov in PROVS:
            for mode in ("naive", "humanized"):
                k = (prov, mode)
                if k not in agg:
                    continue
                a = agg[k]
                t.append(f"| {prov} | {mode} | {a['n']} | " + " | ".join(
                    f"{a[k2] / a['n']:.0%}" + ("*" if d in IN_SAMPLE[k2] else "") for k2 in ("v1", "v2", "v2t1")) + " |")
        per_day_tables += t + [""]
        hu = [agg[k] for k in agg if k[1] == "humanized"]
        na = [agg[k] for k in agg if k[1] == "naive"]
        if hu:
            nh, nn = sum(a["n"] for a in hu), sum(a["n"] for a in na)
            trend.append((d, nn, nh, sum(a["v1"] for a in na) / nn, {k2: sum(a[k2] for a in hu) / nh for k2 in models}))
    L += ["## Windows flagged, by evening", "",
          "| Evening | Naive windows | Humanized windows | Naive, v1 | Humanized, v1 | Humanized, v2 | Humanized, v2-T1 |",
          "|---|---|---|---|---|---|---|"]
    for d, nn, nh, v1n, h in trend:
        L.append(f"| {d} | {nn} | {nh} | {v1n:.0%} | " + " | ".join(
            f"{h[k]:.1%}" + ("*" if d in IN_SAMPLE[k] else "") for k in ("v1", "v2", "v2t1")) + " |")
    L += [""] + per_day_tables
    out = C.OUT / "daily_tracking.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L[:12 + len(trend)]))
    print(f"\n-> {out}  ({len(trend)} evenings)")


if __name__ == "__main__":
    main()
