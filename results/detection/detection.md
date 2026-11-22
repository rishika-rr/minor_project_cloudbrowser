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
| browserbase | naive | 1 | 1.0 | 0.0 | 1.0 | 1.0 | 1 | 2 |
| browserless | naive | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1 | 2 |
| hyperbrowser | naive | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1 | 2 |
| local | naive | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1 | 2 |
| steel | naive | 1 | 1.0 | 0.875 | 0.375 | 1.0 | 1 | 2 |

## Subjects

| Subject | Group | Mode | Days | Flagged days | Rules seen | Detected | Survival |
|---|---|---|---|---|---|---|---|
| browserbase_naive | browserbase | naive | 8 | 8 | B2,B3,B4,N1 | yes | 2 |
| browserless_naive | browserless | naive | 8 | 8 | B2,B3,B4,F1,F2,F3,F4,N1 | yes | 2 |
| hyperbrowser_naive | hyperbrowser | naive | 8 | 8 | B2,B3,B4,F3,F4,N1 | yes | 2 |
| local_naive | local | naive | 8 | 8 | B1,B3,B4,F1,F2,F3,F4,N1 | yes | 2 |
| steel_naive | steel | naive | 8 | 8 | B2,B3,B4,F4,N1 | yes | 2 |
