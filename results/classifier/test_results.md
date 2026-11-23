# Classifier test results: Day 1 vs Day 2

Share of 45-second activity windows flagged as bot by the frozen behaviour classifier (v1), on each test evening. Window count in brackets. A row marked * is too thin to trust (Browserbase exhausted its free-tier browser minutes and returned 402, so Day 2 has almost no Browserbase data — use its Day 1 figures). The classifier was frozen on the 22 Nov calibration data, before either test.

**Finding:** naive bots are caught on every provider both days; humanized bots are flagged at roughly the human false-positive rate (threshold set so 95% of volunteer windows pass). The result reproduces across the two days.

### Full model (mouse + clicks + keys + scroll)

| Provider | Mode | Day 1 (22 Nov) | Day 2 (23 Nov) |
|---|---|---|---|
| local | naive | 100% (82) | 100% (40) |
| local | humanized | 3% (103) | 4% (54) |
| browserless | naive | 100% (82) | 100% (42) |
| browserless | humanized | 5% (87) | 7% (44) |
| steel | naive | 100% (86) | 100% (43) |
| steel | humanized | 2% (92) | 2% (45) |
| browserbase | naive | 100% (45) | 100% (4) * |
| browserbase | humanized | 2% (46) | 0% (2) * |
| hyperbrowser | naive | 100% (79) | 100% (35) |
| hyperbrowser | humanized | 0% (84) | 0% (41) |

### Mouse-only model

| Provider | Mode | Day 1 (22 Nov) | Day 2 (23 Nov) |
|---|---|---|---|
| local | naive | 100% (82) | 100% (40) |
| local | humanized | 2% (103) | 2% (54) |
| browserless | naive | 100% (82) | 100% (42) |
| browserless | humanized | 0% (87) | 0% (44) |
| steel | naive | 100% (86) | 100% (43) |
| steel | humanized | 0% (92) | 0% (45) |
| browserbase | naive | 100% (45) | 100% (4) * |
| browserbase | humanized | 0% (46) | 0% (2) * |
| hyperbrowser | naive | 100% (79) | 100% (35) |
| hyperbrowser | humanized | 0% (84) | 0% (41) |

Real volunteers (held-out humans) are not bots and are reported in the detection results; none were flagged as bots by the classifier beyond the designed 5% window rate.