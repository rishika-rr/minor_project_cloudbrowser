# What survives maximal humanization (humanizer v3, Day 4)

Humanizer v3 is the attacker's fullest behavioural effort — physiological tremor, 1–3 corrective sub-movements, mid-move micro-pauses, pre-click hover, wide per-agent personalities. Against the **frozen** detectors it is still caught: **v1 ~4%, v2 ~99%** (daily_tracking.md). Per-window feature medians show why — and which tells v3 moved toward human.

Windows: real humans 55, v2 bots 942, v3 bots 191.

| Feature (meaning) | Real human | v2 bot | v3 bot | v3 vs human |
|---|---|---|---|---|
| `dt_median` — ms between pointer samples (input cadence) **(frame-rate bound)** | 11.00 | 16.00 | 16.00 | no better |
| `speed_p90` — peak pointer speed (fast flicks) **(frame-rate bound)** | 2.30 | 0.78 | 0.76 | no better |
| `move_rate` — pointer samples per second **(frame-rate bound)** | 16.54 | 13.19 | 14.27 | closed a bit |
| `preclick_moves_mean` — pointer moves in the 1 s before a click | 12.00 | 0.00 | 0.00 | no better |
| `step_entropy` — variety of step sizes | 4.15 | 3.07 | 3.04 | no better |
| `jerk_std` — jerk of the motion (smoothness) | 0.02 | 0.73 | 0.67 | closed a bit |
| `turn_mean` — mean turn angle between steps | 0.20 | 0.59 | 0.59 | closed a bit |
| `straight_mean` — path straightness | 0.76 | 0.77 | 0.76 | closed a bit |
| `tiny_frac` — fraction of tiny movements | 0.25 | 0.40 | 0.41 | no better |

## Reading it

- **The tells that still betray v3 are the ones it cannot fix from a cloud browser.** `dt_median` (16 ms vs a human's 11 ms) and `speed_p90` (0.76 vs 2.30) are set by the **~60 Hz headless frame-rate cap**: the agent cannot sample faster or produce a real hand's fast flicks. v3 left them unchanged.
- **`preclick_moves_mean` = 0 for both bots vs 12 for humans:** a person's hand keeps micro-moving in the instant before a click; the agent holds still during its pre-click settle. A behavioural tell the hover did not remove.
- **Where v3 helped, it helped only marginally** (`jerk_std`, `move_rate`) and nowhere near the human value — and real human motion is actually *smoother* (`jerk_std` 0.02) than any synthetic curve.

## Conclusion

Maximal behavioural humanization matches the **low-order** statistics of human input but cannot reproduce the **high-frequency temporal structure** — input cadence and fast-flick dynamics bounded by the browser's frame-rate event dispatch, and the fine pre-action dynamics of a real sensorimotor loop. **That residue is an irreducible tell.** It is why a detector trained on an *earlier* humanizer still catches an *improved* one: the attacker can vary the curves, but not the clock.