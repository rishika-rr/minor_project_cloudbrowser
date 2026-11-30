# Adaptive classifier (v2): the defender retrains on humanized agents

v1 never saw humanized agents. Here the defender retrains once with them labelled as bots.

> **Correction (2026-11-29).** The first version of this file reported a Day 1 -> Day 2 result. A missing end date had put Test 2 into v2's training set (374 = 210+164 naive, 412 = 226+186 humanized windows), so that result was in-sample and is withdrawn. Below: (a) the saved v2 on the evenings it never saw (Tests 3-4) and (b) a replication trained strictly on Test 1. The replication is post hoc: it was run after all data were collected.

Replication training set: 55 volunteer windows (3 people), 210 naive and 226 humanized windows from Test 1 (the mouse model also uses 2053 Iliou human windows).

## Full model (best by grouped CV: forest, held-out AUC 0.995, held-out human false-positive rate 5.5%)

Share of humanized windows flagged. * = in-sample for that model.

| Evening | Humanized windows | v1 | saved v2 (Tests 1-2) | replication (Test 1 only) |
|---|---|---|---|---|
| Test 1 (2026-11-22) | 226 | 1.8% | 99.6%* | 99.6%* |
| Test 2 (2026-11-23) | 186 | 3.2% | 100.0%* | 100.0% |
| Test 3 (2026-11-24) | 187 | 0.5% | 98.9% | 99.5% |
| Test 4 (2026-11-25) | 191 | 3.7% | 99.0% | 98.4% |

Naive windows are flagged 100% by every model on every evening (daily_tracking.md).

### Key finding: the features that separate these agents from people

Random-forest importance on the replication's training set. The same eight features led the saved v2 (speed_p90 0.154, step_entropy 0.143, preclick_moves_mean 0.106, speed_mean 0.093, turn_mean 0.070, jerk_std 0.062, click_hold_mean 0.038, speed_std 0.034).

| Feature | Importance |
|---|---|
| step_entropy | 0.143 |
| speed_p90 | 0.143 |
| preclick_moves_mean | 0.102 |
| speed_mean | 0.097 |
| turn_mean | 0.084 |
| jerk_std | 0.055 |
| speed_std | 0.039 |
| click_hold_mean | 0.037 |

## Reading this result

- **What it shows:** a defender with samples of these agents flags about 99% of their windows on later evenings within the 5% human false-positive budget, including Test 4 (humanizer v3, unseen).
- **What it does not show:** the accounts, browsers and humanizer family are the same on every evening (the *known-attack* case). A different humanizer is untested, and the human side is three volunteers.
- **Cause:** only the sampling interval is tied to the ~60 Hz frame rate. Peak speed, step entropy, turning, jerk and pre-click motion depend at least partly on how our generator moves the pointer.