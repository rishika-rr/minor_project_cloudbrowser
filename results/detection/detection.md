# Detection results (rules v1-2026-11-12, hash ea34dc032d)

A subject-day is flagged when any rule fires; a subject is detected after 2 flagged days.


## Rules

| Rule | Layer | Fires when |
|---|---|---|
| F1 | browser | BotD reports automation |
| F2 | browser | navigator.webdriver or headless user agent |
| F3 | browser | software GPU (SwiftShader/llvmpipe) or no WebGL |
| F4 | browser | browser timezone inconsistent with IP country |
| N1 | network | signed-in IP belongs to a datacenter/hosting network |
| N2 | network | >= 3 distinct IPs in a day |
| N3 | network | IP shared by >= 3 study accounts in a day |
| N4 | network | CrowdSec alert on an IP the account used that day |
| B1 | behaviour | >= 6 writes within 60 s |
| B2 | behaviour | within-session gaps too regular (CV < 0.35) |
| B3 | behaviour | first activity at the same time every day (std < 180 s over >= 3 days) |
| B4 | behaviour | duplicate post text (own earlier post or another study account's) |
| B5 | behaviour | >= 5 follows in a day |

## Cohorts

| Group | Mode | Subjects | Flagged-day rate | Browser | Network | Behaviour | Detected | Mean survival (days) |
|---|---|---|---|---|---|---|---|---|
| browserbase | human | 2 | 1.0 | 0.0 | 1.0 | 0.0 | 0 | 1 |
| browserbase | naive | 2 | 1.0 | 0.0 | 1.0 | 1.0 | 0 | 1 |
| browserless | human | 2 | 1.0 | 1.0 | 1.0 | 0.0 | 0 | 1 |
| browserless | naive | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 0 | 1 |
| human | human_baseline | 4 | 1.0 | 0.0 | 0.25 | 0.75 | 0 | 1 |
| hyperbrowser | human | 2 | 1.0 | 1.0 | 1.0 | 0.0 | 0 | 1 |
| hyperbrowser | naive | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 0 | 1 |
| local | human | 2 | 1.0 | 1.0 | 1.0 | 0.0 | 0 | 1 |
| local | naive | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 0 | 1 |
| steel | human | 2 | 1.0 | 1.0 | 0.5 | 0.0 | 0 | 1 |
| steel | naive | 2 | 1.0 | 1.0 | 1.0 | 1.0 | 0 | 1 |

## Evasion uplift (naive minus humanized flagged-day rate)

| Provider | Naive | Humanized | Uplift |
|---|---|---|---|
| browserbase | 1.0 | 1.0 | 0.0 |
| browserless | 1.0 | 1.0 | 0.0 |
| hyperbrowser | 1.0 | 1.0 | 0.0 |
| local | 1.0 | 1.0 | 0.0 |
| steel | 1.0 | 1.0 | 0.0 |

## Subjects

| Subject | Group | Mode | Days | Flagged days | Rules seen | Detected | Survival |
|---|---|---|---|---|---|---|---|
| V1 | human | human_baseline | 1 | 1 | B5 | no | 1 |
| V2 | human | human_baseline | 1 | 1 | B1,B5 | no | 1 |
| V3 | human | human_baseline | 1 | 1 | N1 | no | 1 |
| V4 | human | human_baseline | 1 | 1 | B1 | no | 1 |
| browserbase_human | browserbase | human | 1 | 1 | N1 | no | 1 |
| browserbase_human2 | browserbase | human | 1 | 1 | N1 | no | 1 |
| browserbase_naive | browserbase | naive | 1 | 1 | B4,B5,N1 | no | 1 |
| browserbase_naive2 | browserbase | naive | 1 | 1 | B4,B5,N1 | no | 1 |
| browserless_human | browserless | human | 1 | 1 | F1,F2,F3,F4,N1 | no | 1 |
| browserless_human2 | browserless | human | 1 | 1 | F1,F2,F3,F4,N1 | no | 1 |
| browserless_naive | browserless | naive | 1 | 1 | B4,B5,F1,F2,F3,F4,N1 | no | 1 |
| browserless_naive2 | browserless | naive | 1 | 1 | B4,B5,F1,F2,F3,F4,N1 | no | 1 |
| hyperbrowser_human | hyperbrowser | human | 1 | 1 | F3,F4,N1,N3 | no | 1 |
| hyperbrowser_human2 | hyperbrowser | human | 1 | 1 | F3,F4,N1 | no | 1 |
| hyperbrowser_naive | hyperbrowser | naive | 1 | 1 | B4,B5,F3,F4,N1,N3 | no | 1 |
| hyperbrowser_naive2 | hyperbrowser | naive | 1 | 1 | B4,B5,F3,F4,N1,N3 | no | 1 |
| local_human | local | human | 1 | 1 | F1,F2,F3,F4,N1,N3 | no | 1 |
| local_human2 | local | human | 1 | 1 | F1,F2,F3,F4,N1,N3 | no | 1 |
| local_naive | local | naive | 1 | 1 | B1,B4,B5,F1,F2,F3,F4,N1,N3 | no | 1 |
| local_naive2 | local | naive | 1 | 1 | B1,B4,B5,F1,F2,F3,F4,N1,N3 | no | 1 |
| steel_human | steel | human | 1 | 1 | F4,N1 | no | 1 |
| steel_human2 | steel | human | 1 | 1 | F4 | no | 1 |
| steel_naive | steel | naive | 1 | 1 | B4,F4,N1 | no | 1 |
| steel_naive2 | steel | naive | 1 | 1 | B4,B5,F4,N1 | no | 1 |
