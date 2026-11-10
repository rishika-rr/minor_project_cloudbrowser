# Browser Evaluation Matrix (Workload A: registration benchmark)

Scores are min-max normalised across the cloud providers (1 = best), then weighted. `local` is the control: same script, same machine, no cloud hop; it is shown but not ranked. Missing values score 0.

| Rank | Provider | Score /100 | Reg. time L1 (ms) | Success | Connect (ms) | CDP RTT (ms) | Success @max | Slowdown @max | Stability (IQR/med) | Integration | Tells |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | steel | 100.0 | 64478 | 0.351 | 7320 | 408 | 0.233 | 1.21 | 1.017 | 39 | 0 |
| control | local | - | 3612 | 0.973 | 1045 | 2 | 0.958 | 2.98 | 0.172 | - | 5 |

## Rank stability (weight sensitivity, 2,000 draws each)

| Provider | Rank 1 % (weights ±perturbed) | Mean rank (perturbed) | Rank 1 % (any weights) | Mean rank (any weights) |
|---|---|---|---|---|
| steel | 100.0 | 1.0 | 100.0 | 1.0 |

## Weights

| Metric | Better | Weight | Meaning |
|---|---|---|---|
| `provider_ms_L1` | lower | 0.2 | Script execution speed: median registration time at concurrency 1 (excl. mail + form hold) |
| `success_rate` | higher | 0.2 | Reliability: share of registrations that completed, all levels |
| `connect_ms` | lower | 0.1 | Session start: median connect time (session API + CDP attach) |
| `cdp_rtt_ms` | lower | 0.1 | Integration latency: median script<->browser CDP round-trip |
| `success_rate_maxlevel` | higher | 0.1 | Concurrency handling: success rate at the highest concurrency level |
| `slowdown_maxlevel` | lower | 0.1 | Concurrency handling: median provider_ms at max level / at level 1 |
| `stability_iqr_ratio` | lower | 0.05 | Multi-session stability: IQR / median of provider_ms at level 1 (+ unexpected disconnects) |
| `integration_overhead` | lower | 0.05 | Integration overhead: adapter LOC + 5 x setup steps + 10 x workarounds |
| `stealth_flags` | lower | 0.1 | Fingerprint: automation tells exposed by the browser (webdriver, headless UA, software GPU, ...) |

## Concurrency

| Provider | Level | Success | Reg. ms | Slowdown | Throughput /min | Connect fails | Unexpected disconnects |
|---|---|---|---|---|---|---|---|
| local | 1 | 1.0 | 3612 | 1.0 | 7.8 | 0 | 0 |
| local | 8 | 1.0 | 7312 | 2.02 | 38.97 | 0 | 0 |
| local | 16 | 0.958 | 10771 | 2.98 | 27.28 | 0 | 0 |
| steel | 1 | 0.667 | 64478 | 1.0 | 0.9 | 1 | 0 |
| steel | 8 | 0.458 | 84279 | 1.31 | 2.02 | 0 | 0 |
| steel | 10 | 0.233 | 78270 | 1.21 | 0.52 | 0 | 10 |

## Network (probe sessions)

| Provider | Session API (ms) | CDP attach (ms) | CDP RTT (ms) | /about TTFB (ms) | /about DCL (ms) | Egress | Distinct IPs |
|---|---|---|---|---|---|---|---|
| local | 0 | 132 | 2 | 171 | 446 | IN, AS9829 National Internet Backbone | 1 |
| steel | 1463 | 4065 | 408 | 198 | 632 | US, AS60068 Datacamp Limited | 2 |

## Fingerprint

| Provider | Tells | webdriver | Headless UA | WebGL | Timezone | Window |
|---|---|---|---|---|---|---|
| local | webdriver,headless_ua,software_gpu,no_plugins,no_window_chrome | True | True | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) | Asia/Calcutta | 1280x800 |
| steel | none | False | False | WebKit WebGL | America/New_York | 1280x800 |

## Integration overhead

| Provider | SDK | Adapter LOC | Setup steps | Workarounds | Free tier |
|---|---|---|---|---|---|
| browserless | none (raw CDP URL) | 6 | 2 | 0 | 1,000 units/month (30 s each), 2 concurrent, 60 s session cap |
| browserbase | browserbase | 14 | 3 | 1 | 1 browser-hour, 1-3 concurrent, 15 min sessions |
| steel | steel-sdk | 14 | 3 | 1 | $30 one-time credit, 10 concurrent, 15 min sessions |
| hyperbrowser | hyperbrowser | 20 | 3 | 1 | 3,000-5,000 credits, 1-5 concurrent (check dashboard) |

Caveats: small samples (report medians, not significance); the server is in Azure Central India, so latency includes each provider's distance to it (see TTFB); mail delivery and Mastodon's minimum form time are excluded from registration time.
