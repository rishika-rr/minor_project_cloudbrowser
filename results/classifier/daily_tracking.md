# Daily tracking: frozen v1 vs adaptive v2, night by night

Humanized + naive agent windows each evening (after 19:25 IST), scored by both frozen classifiers without retraining. **v1** never saw humanized agents (the attack); **v2** was trained once on Day 1's humanized agents (the defence). Browserbase is skipped from runs after Day 1 (free-tier 402).

## Humanized bots caught, by night (the headline)

| Evening | Humanized windows | Frozen v1 | Adaptive v2 |
|---|---|---|---|
| 2026-11-22 | 599 | 2% | 99% *(v2 train day — in-sample)* |
| 2026-11-23 | 371 | 2% | 99% |
| 2026-11-24 | 187 | 1% | 99% |

The row marked *v2 train day* is in-sample for v2 (it was trained on that evening's humanized agents); every later night is a genuine out-of-sample test. v1 keeps missing humanized agents (the attack keeps working against a static detector); v2, frozen after its train day, keeps catching them on later nights (the one-time retraining stays effective). Naive agents are caught 100% by both every night (per-provider tables below).

## 2026-11-22

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 122 | 100% | 100% |
| local | humanized | 153 | 2% | 100% |
| browserless | naive | 121 | 100% | 100% |
| browserless | humanized | 132 | 4% | 98% |
| steel | naive | 131 | 100% | 100% |
| steel | humanized | 136 | 1% | 99% |
| browserbase | naive | 45 | 100% | 100% |
| browserbase | humanized | 46 | 2% | 100% |
| hyperbrowser | naive | 118 | 100% | 100% |
| hyperbrowser | humanized | 132 | 0% | 100% |

## 2026-11-23

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 80 | 100% | 100% |
| local | humanized | 104 | 2% | 100% |
| browserless | naive | 81 | 100% | 100% |
| browserless | humanized | 89 | 4% | 98% |
| steel | naive | 88 | 100% | 100% |
| steel | humanized | 89 | 1% | 100% |
| browserbase | naive | 4 | 100% | 100% |
| hyperbrowser | naive | 74 | 100% | 100% |
| hyperbrowser | humanized | 89 | 0% | 100% |

## 2026-11-24

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 40 | 100% | 100% |
| local | humanized | 50 | 0% | 100% |
| browserless | naive | 39 | 100% | 100% |
| browserless | humanized | 45 | 2% | 96% |
| steel | naive | 45 | 100% | 100% |
| steel | humanized | 44 | 0% | 100% |
| hyperbrowser | naive | 39 | 100% | 100% |
| hyperbrowser | humanized | 48 | 0% | 100% |
