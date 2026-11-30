# Daily tracking: the saved classifiers, evening by evening

Agent windows of each evening only (after 19:25 IST), scored without retraining. **v1** never saw humanized agents. **v2** (saved) was trained on Tests 1 and 2. **v2-T1** is the corrected replication trained on Test 1 only. * = in-sample for that model. Browserbase is absent from Test 3 on (free tier exhausted).

> Corrected 2026-11-29: earlier versions counted each evening plus all later ones (790 / 562 / 378 / 191 humanized windows).

## Windows flagged, by evening

| Evening | Naive windows | Humanized windows | Naive, v1 | Humanized, v1 | Humanized, v2 | Humanized, v2-T1 |
|---|---|---|---|---|---|---|
| 2026-11-22 | 210 | 226 | 100% | 1.8% | 99.6%* | 99.6%* |
| 2026-11-23 | 164 | 186 | 100% | 3.2% | 100.0%* | 100.0% |
| 2026-11-24 | 163 | 187 | 100% | 0.5% | 98.9% | 99.5% |
| 2026-11-25 | 171 | 191 | 100% | 3.7% | 99.0% | 98.4% |

## 2026-11-22

| Provider | Mode | Windows | v1 | v2 | v2-T1 |
|---|---|---|---|---|---|
| local | naive | 42 | 100% | 100%* | 100%* |
| local | humanized | 49 | 2% | 100%* | 100%* |
| browserless | naive | 40 | 100% | 100%* | 100%* |
| browserless | humanized | 43 | 2% | 100%* | 100%* |
| steel | naive | 43 | 100% | 100%* | 100%* |
| steel | humanized | 47 | 2% | 98%* | 98%* |
| browserbase | naive | 41 | 100% | 100%* | 100%* |
| browserbase | humanized | 44 | 2% | 100%* | 100%* |
| hyperbrowser | naive | 44 | 100% | 100%* | 100%* |
| hyperbrowser | humanized | 43 | 0% | 100%* | 100%* |

## 2026-11-23

| Provider | Mode | Windows | v1 | v2 | v2-T1 |
|---|---|---|---|---|---|
| local | naive | 40 | 100% | 100%* | 100% |
| local | humanized | 54 | 4% | 100%* | 100% |
| browserless | naive | 42 | 100% | 100%* | 100% |
| browserless | humanized | 44 | 7% | 100%* | 100% |
| steel | naive | 43 | 100% | 100%* | 100% |
| steel | humanized | 45 | 2% | 100%* | 100% |
| browserbase | naive | 4 | 100% | 100%* | 100% |
| browserbase | humanized | 2 | 0% | 100%* | 100% |
| hyperbrowser | naive | 35 | 100% | 100%* | 100% |
| hyperbrowser | humanized | 41 | 0% | 100%* | 100% |

## 2026-11-24

| Provider | Mode | Windows | v1 | v2 | v2-T1 |
|---|---|---|---|---|---|
| local | naive | 40 | 100% | 100% | 100% |
| local | humanized | 50 | 0% | 100% | 100% |
| browserless | naive | 39 | 100% | 100% | 100% |
| browserless | humanized | 45 | 2% | 96% | 98% |
| steel | naive | 45 | 100% | 100% | 100% |
| steel | humanized | 44 | 0% | 100% | 100% |
| hyperbrowser | naive | 39 | 100% | 100% | 100% |
| hyperbrowser | humanized | 48 | 0% | 100% | 100% |

## 2026-11-25

| Provider | Mode | Windows | v1 | v2 | v2-T1 |
|---|---|---|---|---|---|
| local | naive | 40 | 100% | 100% | 100% |
| local | humanized | 52 | 6% | 100% | 100% |
| browserless | naive | 43 | 100% | 100% | 100% |
| browserless | humanized | 49 | 2% | 96% | 94% |
| steel | naive | 42 | 100% | 100% | 100% |
| steel | humanized | 45 | 7% | 100% | 100% |
| hyperbrowser | naive | 46 | 100% | 100% | 100% |
| hyperbrowser | humanized | 45 | 0% | 100% | 100% |
