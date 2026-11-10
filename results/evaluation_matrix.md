# Browser Evaluation Matrix (Workload A: registration benchmark)

Scores are min-max normalised across the cloud providers (1 = best), then weighted. `local` is the control: same script, same machine, no cloud hop; it is shown but not ranked. Missing values score 0.

| Rank | Provider | Score /100 | Reg. time L1 (ms) | Success | Connect (ms) | CDP RTT (ms) | Success @max | Slowdown @max | Stability (IQR/med) | Integration | Tells |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | browserbase | 55.6 | 40167 | 0.833 | 4430 | 309 | 0.692 | 0.95 | 0.101 | 39 | 0 |
| 2 | browserless | 52.3 | 41543 | 0.68 | 3505 | 308 | 0.429 | 0.76 | 0.21 | 16 | 3 |
| 3 | hyperbrowser | 49.0 | 35318 | 0.538 | 4272 | 311 | 0.333 | 0.87 | 0.071 | 45 | 1 |
| 4 | steel | 47.4 | 44654 | 1.0 | 4714 | 364 | 1.0 | 0.83 | 0.432 | 39 | 0 |
| control | local | - | 3043 | 1.0 | 169 | 2 | 1.0 | 1.02 | 0.454 | - | 5 |

## Rank stability (weight sensitivity, 2,000 draws each)

| Provider | Rank 1 % (weights ±perturbed) | Mean rank (perturbed) | Rank 1 % (any weights) | Mean rank (any weights) |
|---|---|---|---|---|
| browserbase | 38.6 | 1.87 | 27.8 | 2.11 |
| browserless | 31.2 | 2.38 | 48.8 | 1.96 |
| hyperbrowser | 13.4 | 2.84 | 10.6 | 2.86 |
| steel | 16.6 | 2.92 | 12.8 | 3.07 |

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
| local | 1 | 1.0 | 3043 | 1.0 | 8.24 | 0 | 0 |
| local | 2 | 1.0 | 3260 | 1.07 | 15.75 | 0 | 0 |
| local | 4 | 1.0 | 3098 | 1.02 | 29.36 | 0 | 0 |
| browserbase | 1 | 1.0 | 40167 | 1.0 | 1.36 | 0 | 0 |
| browserbase | 2 | 1.0 | 39961 | 0.99 | 2.67 | 0 | 0 |
| browserbase | 4 | 0.692 | 38122 | 0.95 | 4.08 | 4 | 0 |
| browserless | 1 | 1.0 | 41543 | 1.0 | 1.36 | 0 | 0 |
| browserless | 2 | 1.0 | 32703 | 0.79 | 3.15 | 0 | 0 |
| browserless | 4 | 0.429 | 31706 | 0.76 | 3.04 | 8 | 0 |
| hyperbrowser | 1 | 1.0 | 35318 | 1.0 | 1.59 | 0 | 0 |
| hyperbrowser | 2 | 0.667 | 32024 | 0.91 | 1.65 | 2 | 0 |
| hyperbrowser | 4 | 0.333 | 30893 | 0.87 | 2.69 | 10 | 0 |
| steel | 1 | 1.0 | 44654 | 1.0 | 1.2 | 0 | 0 |
| steel | 2 | 1.0 | 34640 | 0.78 | 2.96 | 0 | 0 |
| steel | 4 | 1.0 | 37266 | 0.83 | 5.71 | 0 | 0 |

## Network (probe sessions)

| Provider | Session API (ms) | CDP attach (ms) | CDP RTT (ms) | /about TTFB (ms) | /about DCL (ms) | Egress | Distinct IPs |
|---|---|---|---|---|---|---|---|
| local | 0 | 99 | 2 | 99 | 458 | IN, AS9829 National Internet Backbone | 1 |
| browserbase | 1333 | 2387 | 309 | 224 | 549 | US, AS16509 Amazon.com, Inc. | 4 |
| browserless | 0 | 2911 | 308 | 236 | 564 | US, AS14061 DigitalOcean, LLC | 6 |
| hyperbrowser | 715 | 3266 | 311 | 227 | 398 | US, AS60068 Datacamp Limited | 4 |
| steel | 1546 | 3290 | 364 | 202 | 642 | US, AS396356 Latitude.sh | 6 |

## Fingerprint

| Provider | Tells | webdriver | Headless UA | WebGL | Timezone | Window |
|---|---|---|---|---|---|---|
| local | webdriver,headless_ua,software_gpu,no_plugins,no_window_chrome | True | True | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) | Asia/Calcutta | 1280x800 |
| browserbase | none | False | False | ANGLE (Intel, Mesa Intel(R) UHD Graphics 630 (CFL GT2), OpenGL 4.6) | America/Los_Angeles | 1280x800 |
| browserless | webdriver,headless_ua,software_gpu | True | True | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) | UTC | 1280x800 |
| hyperbrowser | software_gpu | False | False | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) | America/Los_Angeles | 1280x800 |
| steel | none | False | False | WebKit WebGL | America/New_York | 1280x800 |

## Integration overhead

| Provider | SDK | Adapter LOC | Setup steps | Workarounds | Free tier |
|---|---|---|---|---|---|
| browserless | none (raw CDP URL) | 6 | 2 | 0 | 1,000 units/month (30 s each), 2 concurrent, 60 s session cap |
| browserbase | browserbase | 14 | 3 | 1 | 1 browser-hour, 1-3 concurrent, 15 min sessions |
| steel | steel-sdk | 14 | 3 | 1 | $30 one-time credit, 10 concurrent, 15 min sessions |
| hyperbrowser | hyperbrowser | 20 | 3 | 1 | 3,000-5,000 credits, 1-5 concurrent (check dashboard) |

Caveats: small samples (report medians, not significance); the server is in Azure Central India, so latency includes each provider's distance to it (see TTFB); mail delivery and Mastodon's minimum form time are excluded from registration time.
