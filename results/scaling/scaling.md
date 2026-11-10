# Scaling: registration under rising concurrency

Slowdown = median registration time at this level / concurrency-1 time **in the same round** (cancels server drift). CPU/RAM are the machine running the script: for `local` it hosts the browsers, for cloud providers only the Playwright client, so the difference is the compute offloaded to the provider.

| provider | concurrency | success_rate | reg_ms_median | slowdown_same_round | throughput_per_min | level_wall_s | cpu_mean_pct | cpu_peak_pct | ram_peak_pct | local_browser_ram_mb | failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| local | 1 | 1.0 | 3612 | 1.0 | 7.8 | 7.7 | 12.5 | 22.7 | 80.9 | 373 | none |
| local | 8 | 1.0 | 7312 | 2.02 | 38.97 | 12.3 | 34.9 | 96.0 | 87.2 | 2993 | none |
| local | 16 | 0.958 | 10771 | 3.11 | 27.28 | 35.2 | 32.7 | 97.2 | 94.8 | 5987 | mail_wait (TimeoutError: no confirmation email for bm_loc_ef7510cd0@gma):1; mail_wait (TimeoutError: no confirmation email for bm_loc_ef75111f51@gm):1 |
| steel | 1 | 0.667 | 64478 | 1.0 | 0.9 | 65.8 | 8.8 | 25.2 | 77.2 | 0 | connect:1 |
| steel | 8 | 0.458 | 84279 | 1.31 | 2.02 | 118.5 | 6.4 | 32.2 | 76.3 | 0 | confirm_login (Error: Page.goto: net::ERR_ABORTED at https://mastodon.centr):2; confirm_login (TimeoutError: Page.goto: Timeout 30000ms exceeded.
Call log:):9; fill_submit (RuntimeError: sign-up rejected: form re-rendered):2 |
| steel | 10 | 0.233 | 78270 | 1.28 | 0.52 | 115.6 | 10.0 | 26.4 | 75.0 | 0 | fill_submit (TargetClosedError: Locator.fill: Target page, context or bro):4; load_form (TargetClosedError: Page.goto: Target page, context or browse):2; load_form (TargetClosedError: Locator.count: Target page, context or br):2; load_form (TargetClosedError: Locator.wait_for: Target page, context or):2; confirm_login (Error: Page.goto: net::ERR_ABORTED at https://mastodon.centr):4; confirm_login (TimeoutError: Page.goto: Timeout 30000ms exceeded.
Call log:):9 |
