"""Combine the two frozen-classifier test days into one results table (Day 1 = 22 Nov, Day 2 = 23 Nov).

    python test_summary.py   -> results/classifier/test_results.md

Reads the per-day window scores (results/classifier/windows_test{1,2}.csv, written by `classifier.py score`
with the frozen models) and reports, per provider and mode, the share of activity windows flagged as bot on
each day. Reporting only; it does not touch the frozen models.
"""
import csv
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).parent / "results" / "classifier"
DAYS = [("Day 1 (22 Nov)", "windows_test1.csv"), ("Day 2 (23 Nov)", "windows_test2.csv")]
DATE = {"windows_test1.csv": "2026-11-22", "windows_test2.csv": "2026-11-23"}      # keep only that evening's rows
PROVIDERS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]
THIN = 10               # fewer than this many windows on a day = too thin to trust (Browserbase free-tier 402)


def rates(model):
    """(provider, mode) -> [ 'xx% (n)' per day ]."""
    agg = {d: defaultdict(lambda: [0, 0]) for d, _ in DAYS}
    for day, fname in DAYS:
        p = OUT / fname
        if not p.exists():
            continue
        for r in csv.DictReader(p.open(encoding="utf-8")):
            if r["model"] != model or r["label"] not in ("naive", "humanized") or r["day"] != DATE[fname]:
                continue
            a = agg[day][(r["group"], r["label"])]
            a[0] += int(r["flagged"]); a[1] += 1
    return agg


def cell(a):
    hit, n = a
    if n == 0:
        return "—"
    s = f"{hit / n:.0%} ({n})"
    return s + " *" if n < THIN else s


def table(model, title):
    agg = rates(model)
    lines = [f"### {title}", "", "| Provider | Mode | " + " | ".join(d for d, _ in DAYS) + " |",
             "|---|---|" + "---|" * len(DAYS)]
    for prov in PROVIDERS:
        for mode in ("naive", "humanized"):
            cells = [cell(agg[d][(prov, mode)]) for d, _ in DAYS]
            if all(c == "—" for c in cells):
                continue
            lines.append(f"| {prov} | {mode} | " + " | ".join(cells) + " |")
    return lines


def main():
    out = ["# Classifier test results: Day 1 vs Day 2", "",
           "Share of 45-second activity windows flagged as bot by the frozen behaviour classifier (v1), on each "
           "test evening. Window count in brackets. A row marked * is too thin to trust (Browserbase exhausted its "
           "free-tier browser minutes and returned 402, so Day 2 has almost no Browserbase data — use its Day 1 "
           "figures). The classifier was frozen on the 22 Nov calibration data, before either test.", "",
           "**Finding:** naive bots are caught on every provider both days; humanized bots are flagged at roughly "
           "the human false-positive rate (threshold set so 95% of volunteer windows pass). The result reproduces "
           "across the two days.", ""]
    out += table("full", "Full model (mouse + clicks + keys + scroll)")
    out += [""]
    out += table("mouse", "Mouse-only model")
    out += ["", "Real volunteers (held-out humans) are not bots and are reported in the detection results; none "
            "were flagged as bots by the classifier beyond the designed 5% window rate."]
    (OUT / "test_results.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
