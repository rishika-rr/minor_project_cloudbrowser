# Scaling: registration under rising concurrency

Slowdown = median registration time at this level / concurrency-1 time **in the same round** (cancels server drift). CPU/RAM are the machine running the script: for `local` it hosts the browsers, for cloud providers only the Playwright client, so the difference is the compute offloaded to the provider.

| provider | concurrency | success_rate | reg_ms_median | slowdown_same_round | throughput_per_min | level_wall_s | cpu_mean_pct | cpu_peak_pct | ram_peak_pct | local_browser_ram_mb | failures |
|---|---|---|---|---|---|---|---|---|---|---|---|
| local | 1 | 1.0 | 3043 | 1.0 | 8.24 | 7.0 | - | - | - | - | none |
| local | 2 | 1.0 | 3260 | 1.09 | 15.75 | 7.2 | - | - | - | - | none |
| local | 4 | 1.0 | 3098 | 1.47 | 29.36 | 7.3 | - | - | - | - | none |
| browserbase | 1 | 1.0 | 40167 | 1.0 | 1.36 | 42.0 | - | - | - | - | none |
| browserbase | 2 | 1.0 | 39961 | 1.03 | 2.67 | 41.2 | - | - | - | - | none |
| browserbase | 4 | 0.692 | 38122 | 0.97 | 4.08 | 40.5 | - | - | - | - | connect:4 |
| browserless | 1 | 1.0 | 41543 | 1.0 | 1.36 | 39.6 | - | - | - | - | none |
| browserless | 2 | 1.0 | 32703 | 0.94 | 3.15 | 33.4 | - | - | - | - | none |
| browserless | 4 | 0.429 | 31706 | 0.89 | 3.04 | 32.4 | - | - | - | - | connect:8 |
| hyperbrowser | 1 | 1.0 | 35318 | 1.0 | 1.59 | 36.2 | - | - | - | - | none |
| hyperbrowser | 2 | 0.667 | 32024 | 1.01 | 1.65 | 33.4 | - | - | - | - | connect:2 |
| hyperbrowser | 4 | 0.333 | 30893 | 0.91 | 2.69 | 32.3 | - | - | - | - | connect:10 |
| steel | 1 | 1.0 | 44654 | 1.0 | 1.2 | 40.4 | - | - | - | - | none |
| steel | 2 | 1.0 | 34640 | 1.04 | 2.96 | 36.8 | - | - | - | - | none |
| steel | 4 | 1.0 | 37266 | 0.89 | 5.71 | 42.0 | - | - | - | - | none |
