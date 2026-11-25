"""What survives maximal humanization: compare real humans vs humanizer v2 vs v3 on the key input features.

    python humanizer_analysis.py   -> results/classifier/humanizer_v3.md

Humanizer v3 (Day 4, 25 Nov) is the attacker's fullest behavioural effort (tremor, corrective sub-movements,
micro-pauses, pre-click hover, wide personalities). Scored by the FROZEN v1/v2 it is still caught (v1 ~4%,
v2 ~99%). This script shows WHY: it compares the per-window feature medians of real humans, v2 bots
(Days 2-3) and v3 bots (Day 4), and marks which tells v3 managed to move toward human and which did not.
Reporting only; no model is touched.
"""
import numpy as np

import classifier as C

FEATS = [
    ("dt_median", "ms between pointer samples (input cadence)", "lower=faster"),
    ("speed_p90", "peak pointer speed (fast flicks)", "higher=faster"),
    ("move_rate", "pointer samples per second", "higher"),
    ("preclick_moves_mean", "pointer moves in the 1 s before a click", "higher"),
    ("step_entropy", "variety of step sizes", "higher"),
    ("jerk_std", "jerk of the motion (smoothness)", "lower=smoother"),
    ("turn_mean", "mean turn angle between steps", "lower=straighter"),
    ("straight_mean", "path straightness", "-"),
    ("tiny_frac", "fraction of tiny movements", "-"),
]
IRREDUCIBLE = {"dt_median", "speed_p90", "move_rate"}      # bounded by the ~60 Hz headless frame rate


def med(rows, f):
    v = [r[f] for r in rows if r.get(f) is not None]
    return float(np.median(v)) if v else float("nan")


def main():
    cut = lambda d: C._ms(f"{d} 19:25")
    humans = [r for r in C.load_ours("2026-11-22", until_ms=cut("2026-11-22")) if r["label"] == "human"]
    v2 = [r for r in (C.load_ours("2026-11-23", since_ms=cut("2026-11-23"))
                      + C.load_ours("2026-11-24", since_ms=cut("2026-11-24"))) if r["label"] == "humanized"]
    v3 = [r for r in C.load_ours("2026-11-25", since_ms=cut("2026-11-25")) if r["label"] == "humanized"]

    L = ["# What survives maximal humanization (humanizer v3, Day 4)", "",
         "Humanizer v3 is the attacker's fullest behavioural effort — physiological tremor, 1–3 corrective "
         "sub-movements, mid-move micro-pauses, pre-click hover, wide per-agent personalities. Against the "
         "**frozen** detectors it is still caught: **v1 ~4%, v2 ~99%** (daily_tracking.md). Per-window feature "
         "medians show why — and which tells v3 moved toward human.", "",
         f"Windows: real humans {len(humans)}, v2 bots {len(v2)}, v3 bots {len(v3)}.", "",
         "| Feature (meaning) | Real human | v2 bot | v3 bot | v3 vs human |",
         "|---|---|---|---|---|"]
    for f, desc, _ in FEATS:
        h, a, b = med(humans, f), med(v2, f), med(v3, f)
        moved = abs(b - h) < abs(a - h) - 1e-9
        gap = "closed a bit" if moved else "no better"
        tag = " **(frame-rate bound)**" if f in IRREDUCIBLE else ""
        L.append(f"| `{f}` — {desc}{tag} | {h:.2f} | {a:.2f} | {b:.2f} | {gap} |")
    L += ["", "## Reading it", "",
          "- **The tells that still betray v3 are the ones it cannot fix from a cloud browser.** `dt_median` "
          "(16 ms vs a human's 11 ms) and `speed_p90` (0.76 vs 2.30) are set by the **~60 Hz headless frame-rate "
          "cap**: the agent cannot sample faster or produce a real hand's fast flicks. v3 left them unchanged.",
          "- **`preclick_moves_mean` = 0 for both bots vs 12 for humans:** a person's hand keeps micro-moving in "
          "the instant before a click; the agent holds still during its pre-click settle. A behavioural tell the "
          "hover did not remove.",
          "- **Where v3 helped, it helped only marginally** (`jerk_std`, `move_rate`) and nowhere near the human "
          "value — and real human motion is actually *smoother* (`jerk_std` 0.02) than any synthetic curve.",
          "", "## Conclusion", "",
          "Maximal behavioural humanization matches the **low-order** statistics of human input but cannot "
          "reproduce the **high-frequency temporal structure** — input cadence and fast-flick dynamics bounded by "
          "the browser's frame-rate event dispatch, and the fine pre-action dynamics of a real sensorimotor loop. "
          "**That residue is an irreducible tell.** It is why a detector trained on an *earlier* humanizer still "
          "catches an *improved* one: the attacker can vary the curves, but not the clock."]
    out = C.OUT / "humanizer_v3.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
