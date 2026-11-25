# Daily tracking: frozen v1 vs adaptive v2, night by night

Humanized + naive agent windows each evening (after 19:25 IST), scored by both frozen classifiers without retraining. **v1** never saw humanized agents (the attack); **v2** was trained once on Day 1's humanized agents (the defence). Browserbase is skipped from runs after Day 1 (free-tier 402).

## Humanized bots caught, by night (the headline)

| Evening | Humanized windows | Frozen v1 | Adaptive v2 |
|---|---|---|---|
| 2026-11-22 | 790 | 2% | 99% *(v2 train day — in-sample)* |
| 2026-11-23 | 562 | 2% | 99% |
| 2026-11-24 | 378 | 2% | 99% |
| 2026-11-25 | 191 | 4% | 99% |

The row marked *v2 train day* is in-sample for v2 (it was trained on that evening's humanized agents); every later night is a genuine out-of-sample test. v1 keeps missing humanized agents (the attack keeps working against a static detector); v2, frozen after its train day, keeps catching them on later nights (the one-time retraining stays effective). Naive agents are caught 100% by both every night (per-provider tables below).

## 2026-11-22

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 162 | 100% | 100% |
| local | humanized | 205 | 3% | 100% |
| browserless | naive | 164 | 100% | 100% |
| browserless | humanized | 181 | 3% | 98% |
| steel | naive | 173 | 100% | 100% |
| steel | humanized | 181 | 3% | 99% |
| browserbase | naive | 45 | 100% | 100% |
| browserbase | humanized | 46 | 2% | 100% |
| hyperbrowser | naive | 164 | 100% | 100% |
| hyperbrowser | humanized | 177 | 0% | 100% |

## 2026-11-23

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 120 | 100% | 100% |
| local | humanized | 156 | 3% | 100% |
| browserless | naive | 124 | 100% | 100% |
| browserless | humanized | 138 | 4% | 97% |
| steel | naive | 130 | 100% | 100% |
| steel | humanized | 134 | 3% | 100% |
| browserbase | naive | 4 | 100% | 100% |
| hyperbrowser | naive | 120 | 100% | 100% |
| hyperbrowser | humanized | 134 | 0% | 100% |

## 2026-11-24

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 80 | 100% | 100% |
| local | humanized | 102 | 3% | 100% |
| browserless | naive | 82 | 100% | 100% |
| browserless | humanized | 94 | 2% | 96% |
| steel | naive | 87 | 100% | 100% |
| steel | humanized | 89 | 3% | 100% |
| hyperbrowser | naive | 85 | 100% | 100% |
| hyperbrowser | humanized | 93 | 0% | 100% |

## 2026-11-25

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 40 | 100% | 100% |
| local | humanized | 52 | 6% | 100% |
| browserless | naive | 43 | 100% | 100% |
| browserless | humanized | 49 | 2% | 96% |
| steel | naive | 42 | 100% | 100% |
| steel | humanized | 45 | 7% | 100% |
| hyperbrowser | naive | 46 | 100% | 100% |
| hyperbrowser | humanized | 45 | 0% | 100% |
