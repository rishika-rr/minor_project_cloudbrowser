# Daily tracking: frozen v1 vs adaptive v2, night by night

Humanized + naive agent windows each evening (after 19:25 IST), scored by both frozen classifiers without retraining. **v1** never saw humanized agents (the attack); **v2** was trained once on Day 1's humanized agents (the defence). Browserbase is skipped from runs after Day 1 (free-tier 402).

## Humanized bots caught, by night (the headline)

| Evening | Humanized windows | Frozen v1 | Adaptive v2 |
|---|---|---|---|
| 2026-11-22 | 412 | 2% | 100% *(v2 train day — in-sample)* |
| 2026-11-23 | 184 | 3% | 100% |

The row marked *v2 train day* is in-sample for v2 (it was trained on that evening's humanized agents); every later night is a genuine out-of-sample test. v1 keeps missing humanized agents (the attack keeps working against a static detector); v2, frozen after its train day, keeps catching them on later nights (the one-time retraining stays effective). Naive agents are caught 100% by both every night (per-provider tables below).

## 2026-11-22

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 82 | 100% | 100% |
| local | humanized | 103 | 3% | 100% |
| browserless | naive | 82 | 100% | 100% |
| browserless | humanized | 87 | 5% | 100% |
| steel | naive | 86 | 100% | 100% |
| steel | humanized | 92 | 2% | 99% |
| browserbase | naive | 45 | 100% | 100% |
| browserbase | humanized | 46 | 2% | 100% |
| hyperbrowser | naive | 79 | 100% | 100% |
| hyperbrowser | humanized | 84 | 0% | 100% |

## 2026-11-23

| Provider | Mode | Windows | v1 caught | v2 caught |
|---|---|---|---|---|
| local | naive | 40 | 100% | 100% |
| local | humanized | 54 | 4% | 100% |
| browserless | naive | 42 | 100% | 100% |
| browserless | humanized | 44 | 7% | 100% |
| steel | naive | 43 | 100% | 100% |
| steel | humanized | 45 | 2% | 100% |
| browserbase | naive | 4 | 100% | 100% |
| hyperbrowser | naive | 35 | 100% | 100% |
| hyperbrowser | humanized | 41 | 0% | 100% |
