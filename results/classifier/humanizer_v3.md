# What survives maximal humanization (humanizer v3, Day 4)

Humanizer v3 is the attacker's fullest behavioural effort — physiological tremor, 1–3 corrective sub-movements, mid-move micro-pauses, pre-click hover, wide per-agent personalities. Against the saved detectors: **v1 flags 3.7%, v2 99.0%, the Test-1-only replication 98.4%** of its windows (daily_tracking.md). The table compares per-window feature medians.

Windows: real humans 55, v2 bots 599, v3 bots 191.

| Feature (meaning) | Real human | v2 bot | v3 bot | v3 vs human |
|---|---|---|---|---|
| `dt_median` — ms between pointer samples (input cadence) **(set by the frame rate)** | 11.00 | 16.00 | 16.00 | no better |
| `speed_p90` — peak pointer speed (fast flicks) | 2.30 | 0.79 | 0.76 | no better |
| `move_rate` — pointer samples per second | 16.54 | 12.60 | 14.27 | closed a bit |
| `preclick_moves_mean` — pointer moves in the 500 ms before a click | 12.00 | 0.00 | 0.00 | no better |
| `step_entropy` — variety of step sizes | 4.15 | 3.09 | 3.04 | no better |
| `jerk_std` — jerk of the motion (smoothness) | 0.02 | 0.77 | 0.67 | closed a bit |
| `turn_mean` — mean turn angle between steps | 0.20 | 0.59 | 0.59 | no better |
| `straight_mean` — path straightness | 0.76 | 0.78 | 0.76 | closed a bit |
| `tiny_frac` — fraction of tiny movements | 0.25 | 0.39 | 0.41 | no better |

> Corrected 2026-11-29: an earlier version double-counted evenings (942 'v2' windows, which included the v3 evening) and attributed every feature to the frame rate.

## Reading it

- **The features changed little.** Our strongest humanizer did not close the gaps that a retrained classifier uses.
- **They do not share one cause.** `dt_median` (16 ms against 11 ms) matches one 60 Hz frame. `speed_p90` is *not* capped by the frame rate, since a pointer can move any distance between frames; the generator's slow drift and movement mix is the likelier reason. `preclick_moves_mean` = 0 is what our generator does while it settles on a target.
- **So the claim is limited:** our own best attempt did not close these gaps. Another humanizer might.