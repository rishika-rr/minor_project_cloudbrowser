# Full Evaluation Matrix: every tracked metric (Workload A)

One row per metric, providers as columns. **Bold** = best cloud provider on that row (local is the control and never marked). `info` rows are descriptive, not scored. Plain mode only.

## Speed (concurrency 1)

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Registration time, provider-attributable - median | ms | lower | 40167 | 41543 | **35318** | 44654 | 3043 |
| Connect (session API + CDP attach) - median | ms | lower | 4696 | **3303** | 4245 | 4951 | 134 |
|   Session API call - median | ms | lower | 1181 | - | **532** | 658 | - |
|   CDP attach - median | ms | lower | 2590 | **2402** | 2650 | 3119 | 64 |
| Load sign-up form - median | ms | lower | 7565 | **7075** | 7426 | 7656 | 579 |
|   Sign-up page TTFB - median | ms | lower | 224 | 236 | 229 | **210** | 94 |
| Fill + submit form (excl. form hold) - median | ms | lower | **16217** | 16639 | 17770 | 16753 | 641 |
| Confirm email + log in - median | ms | lower | 10469 | 12741 | **6174** | 9571 | 1639 |
| Release / close session - median | ms | lower | 1350 | **305** | 821 | 1358 | 119 |
| Registration time - p95 | ms | lower | 57505 | 47788 | **39764** | 58790 | 3740 |
| Registration time - min | ms | lower | 37000 | 33461 | 34459 | **30604** | 2094 |
| Registration time - max | ms | lower | 57505 | 47788 | **39764** | 58790 | 3740 |
| Total incl. mail + form hold - median | ms | info | 42676 | 42243 | 36712 | 46336 | 7049 |
| Mail delivery wait (server-side) - median | ms | info | 456 | 384 | 459 | 359 | 439 |
| Samples (successful registrations) | n | info | 5 | 5 | 5 | 5 | 5 |

## Reliability

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Registrations attempted (all levels) | n | info | 24 | 25 | 26 | 27 | 23 |
| Success rate - all levels | ratio | higher | 0.833 | 0.68 | 0.538 | **1.0** | 1.0 |
| Success rate - concurrency 1 | ratio | higher | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Success rate - concurrency 2 | ratio | higher | **1.0** | **1.0** | 0.667 | **1.0** | 1.0 |
| Success rate - concurrency 4 | ratio | higher | 0.692 | 0.429 | 0.333 | **1.0** | 1.0 |
| Connect refusals (all levels) | n | lower | 4 | 8 | 12 | **0** | 0 |
| Failures in other phases | n | lower | 0 | 0 | 0 | 0 | 0 |
| Unexpected disconnects | n | lower | 0 | 0 | 0 | 0 | 0 |
| Probe session failures | n | lower | 1 | **0** | **0** | **0** | 0 |
| Failure reasons |  | info | connect:4 | connect:8 | connect:12 | none | none |

## Concurrency

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Slowdown vs concurrency 1 - at 2 | x | lower | 0.99 | 0.79 | 0.91 | **0.78** | 1.07 |
| Slowdown vs concurrency 1 - at 4 | x | lower | 0.95 | **0.76** | 0.87 | 0.83 | 1.02 |
| Throughput - at 1 | reg/min | higher | 1.36 | 1.36 | **1.59** | 1.2 | 8.24 |
| Throughput - at 2 | reg/min | higher | 2.67 | **3.15** | 1.65 | 2.96 | 15.75 |
| Throughput - at 4 | reg/min | higher | 4.08 | 3.04 | 2.69 | **5.71** | 29.36 |
| Max parallel sessions observed without refusal | n | higher | 2 | 2 | 1 | **4** | 4 |

## Stability

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Registration time IQR / median (concurrency 1) | ratio | lower | 0.101 | 0.21 | **0.071** | 0.432 | 0.454 |
| Registration time coefficient of variation (concurrency 1) | ratio | lower | 0.187 | 0.145 | **0.062** | 0.277 | 0.257 |
| p95 / median registration time (all levels) | x | lower | 1.1 | 1.38 | **1.08** | 1.41 | 1.64 |
| Connect time p95 (all levels) | ms | lower | 5653 | **3939** | 4628 | 6806 | 303 |

## Network

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Script<->browser CDP round-trip - median | ms | lower | 309 | **308** | 311 | 364 | 2 |
| Script<->browser CDP round-trip - p95 | ms | lower | **613** | 819 | 712 | 718 | 8 |
| Static page TTFB (browser->server) - median | ms | lower | 224 | 236 | 227 | **202** | 99 |
| Static page DOMContentLoaded - median | ms | lower | 549 | 564 | **398** | 642 | 458 |
| Static page load, script-observed - median | ms | lower | 3381 | 2830 | **900** | 4377 | 460 |
| Egress country |  | info | US | US | US | US | IN |
| Egress network (ASN) |  | info | AS16509 Amazon.com, Inc. | AS14061 DigitalOcean, LLC | AS60068 Datacamp Limited | AS396356 Latitude.sh | AS9829 National Internet Backbone |
| Distinct egress IPs across probes | n | info | 4 | 6 | 4 | 6 | 1 |
| Probe sessions | n | info | 5 | 6 | 6 | 6 | 6 |

## Fingerprint

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Automation tells (count) | n | lower | **0** | 3 | 1 | **0** | 5 |
| Tells |  | info | none | webdriver,headless_ua,software_gpu | software_gpu | none | webdriver,headless_ua,software_gpu,no_plugins,no_window_chrome |
| navigator.webdriver |  | info | False | True | False | False | True |
| Headless user agent |  | info | False | True | False | False | True |
| WebGL renderer |  | info | ANGLE (Intel, Mesa Intel(R) UHD Graphics 630 (CFL GT2), OpenGL 4.6) | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) | WebKit WebGL | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) |
| Platform |  | info | Linux x86_64 | Linux x86_64 | Linux x86_64 | Linux x86_64 | Win32 |
| CPU cores |  | info | 2 | 4 | 4 | 8 | 20 |
| Device memory (GB) |  | info | 8 | 8 | 4 | 8 | 16 |
| Plugins |  | info | 5 | 5 | 5 | 5 | 0 |
| Languages |  | info | en-US,en | en-US | en-US,en | en-US,en | en-GB |
| Timezone |  | info | America/Los_Angeles | UTC | America/Los_Angeles | America/New_York | Asia/Calcutta |
| Screen |  | info | 1280x800 | 1920x1080 | 1280x800 | 1280x800 | 1280x800 |
| Window |  | info | 1280x800 | 1280x800 | 1280x800 | 1280x800 | 1280x800 |
| User agent |  | info | Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36 | Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/156.0.0.0 Safari/537.36 | Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36 | Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36 | Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/156.0.8078.4 Safari/537.36 |

## Integration

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| SDK |  | info | browserbase | none (raw CDP URL) | hyperbrowser | steel-sdk | playwright (built-in) |
| Adapter lines of code | LOC | lower | 14 | **6** | 20 | 14 | - |
| Setup steps | n | lower | 3 | **2** | 3 | 3 | - |
| Provider-specific workarounds | n | lower | 1 | **0** | 1 | 1 | - |
| Free tier (as documented) |  | info | 1 browser-hour, 1-3 concurrent, 15 min sessions | 1,000 units/month (30 s each), 2 concurrent, 60 s session cap | 3,000-5,000 credits, 1-5 concurrent (check dashboard) | $30 one-time credit, 10 concurrent, 15 min sessions | - |

## Cost

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Browser-minutes used (registrations) | min | info | 14.0 | 10.7 | 8.1 | 16.9 | 2.8 |
| Browser-minutes used (probes) | min | info | 1.8 | 2.3 | 1.7 | 2.7 | 0.3 |
| Browser-seconds per successful registration | s | lower | 42.1 | 37.8 | **34.7** | 37.6 | 7.3 |

## Overall

| Metric | Unit | Better | browserbase | browserless | hyperbrowser | steel | local |
|---|---|---|---|---|---|---|---|
| Weighted score (/100) |  | higher | **55.6** | 52.3 | 49.0 | 47.4 | - |
| Rank |  | info | 1 | 2 | 3 | 4 | control |
| Rank 1 % (weights perturbed) | % | higher | **38.6** | 31.2 | 13.4 | 16.6 | - |
| Rank 1 % (any weights) | % | higher | 27.8 | **48.8** | 10.6 | 12.8 | - |
