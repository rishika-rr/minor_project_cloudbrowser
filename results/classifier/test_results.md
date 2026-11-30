# Classifier test results: Day 1 vs Day 2

Share of 45-second activity windows flagged as bot by the frozen behaviour classifier (v1), on each test evening. Window count in brackets. A row marked * is too thin to trust (Browserbase exhausted its free-tier browser minutes and returned 402, so Day 2 has almost no Browserbase data — use its Day 1 figures). The classifier was frozen on the 22 Nov calibration data, before either test.

**Finding:** naive bots are caught on every provider both days; humanized bots are flagged at roughly the human false-positive rate (threshold set so 95% of volunteer windows pass). The result reproduces across the two days.

### Full model (mouse + clicks + keys + scroll)

| Provider | Mode | Day 1 (22 Nov) | Day 2 (23 Nov) |
|---|---|---|---|
| local | naive | 100% (42) | 100% (40) |
| local | humanized | 2% (49) | 4% (54) |
| browserless | naive | 100% (40) | 100% (42) |
| browserless | humanized | 2% (43) | 7% (44) |
| steel | naive | 100% (43) | 100% (43) |
| steel | humanized | 2% (47) | 2% (45) |
| browserbase | naive | 100% (41) | 100% (4) * |
| browserbase | humanized | 2% (44) | 0% (2) * |
| hyperbrowser | naive | 100% (44) | 100% (35) |
| hyperbrowser | humanized | 0% (43) | 0% (41) |

### Mouse-only model

| Provider | Mode | Day 1 (22 Nov) | Day 2 (23 Nov) |
|---|---|---|---|
| local | naive | 100% (42) | 100% (40) |
| local | humanized | 2% (49) | 2% (54) |
| browserless | naive | 100% (40) | 100% (42) |
| browserless | humanized | 0% (43) | 0% (44) |
| steel | naive | 100% (43) | 100% (43) |
| steel | humanized | 0% (47) | 0% (45) |
| browserbase | naive | 100% (41) | 100% (4) * |
| browserbase | humanized | 0% (44) | 0% (2) * |
| hyperbrowser | naive | 100% (44) | 100% (35) |
| hyperbrowser | humanized | 0% (43) | 0% (41) |

Real volunteers (held-out humans) are not bots and are reported in the detection results; none were flagged as bots by the classifier beyond the designed 5% window rate.