"""What survives maximal humanization: compare real humans vs humanizer v2 vs v3 on the key input features.

    python humanizer_analysis.py   -> results/classifier/humanizer_v3.md

Humanizer v3 (Day 4, 25 Nov) is the attacker's fullest behavioural effort (tremor, corrective sub-movements,
micro-pauses, pre-click hover, wide personalities). Scored by the FROZEN v1/v2 it is still caught (v1 ~4%,
v2 ~99%). This script shows WHY: it compares the per-window feature medians of real humans, v2 bots
(Tests 1-3) and v3 bots (Test 4), and marks which features v3 moved toward human and which it did not.
Reporting only; no model is touched.
"""
import numpy as np

import classifier as C

FEATS = [
    ("dt_median", "ms between pointer samples (input cadence)", "lower=faster"),
    ("speed_p90", "peak pointer speed (fast flicks)", "higher=faster"),
    ("move_rate", "pointer samples per second", "higher"),
    ("preclick_moves_mean", "pointer moves in the 500 ms before a click", "higher"),
    ("step_entropy", "variety of step sizes", "higher"),
    ("jerk_std", "jerk of the motion (smoothness)", "lower=smoother"),
    ("turn_mean", "mean turn angle between steps", "lower=straighter"),
    ("straight_mean", "path straightness", "-"),
    ("tiny_frac", "fraction of tiny movements", "-"),
]
FRAME_RATE = {"dt_median"}      # the only feature directly set by the ~60 Hz headless frame rate


def med(rows, f):
    v = [r[f] for r in rows if r.get(f) is not None]
    return float(np.median(v)) if v else float("nan")


def main():
    cut = lambda d: C._ms(f"{d} 19:25")
    humans = [r for r in C.load_ours("2026-11-22", "2026-11-22", until_ms=cut("2026-11-22")) if r["label"] == "human"]
    v2 = [r for d in C.TESTS[:3] for r in C.evening(d) if r["label"] == "humanized"]
    v3 = [r for r in C.evening(C.TESTS[3]) if r["label"] == "humanized"]

    L = ["# What survives maximal humanization (humanizer v3, Day 4)", "",
         "Humanizer v3 is the attacker's fullest behavioural effort — physiological tremor, 1–3 corrective "
         "sub-movements, mid-move micro-pauses, pre-click hover, wide per-agent personalities. Against the "
         "saved detectors: **v1 flags 3.7%, v2 99.0%, the Test-1-only replication 98.4%** of its windows "
         "(daily_tracking.md). The table compares per-window feature medians.", "",
         f"Windows: real humans {len(humans)}, v2 bots {len(v2)}, v3 bots {len(v3)}.", "",
         "| Feature (meaning) | Real human | v2 bot | v3 bot | v3 vs human |",
         "|---|---|---|---|---|"]
    for f, desc, _ in FEATS:
        h, a, b = med(humans, f), med(v2, f), med(v3, f)
        moved = abs(b - h) < abs(a - h) - 1e-9
        gap = "closed a bit" if moved else "no better"
        tag = " **(set by the frame rate)**" if f in FRAME_RATE else ""
        L.append(f"| `{f}` — {desc}{tag} | {h:.2f} | {a:.2f} | {b:.2f} | {gap} |")
    L += ["", "> Corrected 2026-11-29: an earlier version double-counted evenings (942 'v2' windows, which included the v3 "
          "evening) and attributed every feature to the frame rate.", "", "## Reading it", "",
          "- **The features changed little.** Our strongest humanizer did not close the gaps that a retrained classifier "
          "uses.",
          "- **They do not share one cause.** `dt_median` (16 ms against 11 ms) matches one 60 Hz frame. `speed_p90` is "
          "*not* capped by the frame rate, since a pointer can move any distance between frames; the generator's slow "
          "drift and movement mix is the likelier reason. `preclick_moves_mean` = 0 is what our generator does while it "
          "settles on a target.",
          "- **So the claim is limited:** our own best attempt did not close these gaps. Another humanizer might."]
    out = C.OUT / "humanizer_v3.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
