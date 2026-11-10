# Full Evaluation Matrix: every tracked metric (Workload A)

One row per metric, providers as columns. **Bold** = best cloud provider on that row (local is the control and never marked). `info` rows are descriptive, not scored. Plain mode only.

## Speed (concurrency 1)

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Registration time, provider-attributable - median | ms | lower | 64478 | 3612 |
| Connect (session API + CDP attach) - median | ms | lower | 5535 | 242 |
|   Session API call - median | ms | lower | 662 | - |
|   CDP attach - median | ms | lower | 3664 | 119 |
| Load sign-up form - median | ms | lower | 12483 | 1095 |
|   Sign-up page TTFB - median | ms | lower | 204 | 98 |
| Fill + submit form (excl. form hold) - median | ms | lower | 24373 | 860 |
| Confirm email + log in - median | ms | lower | 21304 | 1570 |
| Release / close session - median | ms | lower | 1458 | 117 |
| Registration time - p95 | ms | lower | 65028 | 4067 |
| Registration time - min | ms | lower | 63929 | 3446 |
| Registration time - max | ms | lower | 65028 | 4067 |
| Total incl. mail + form hold - median | ms | info | 66362 | 7688 |
| Mail delivery wait (server-side) - median | ms | info | 426 | 352 |
| Samples (successful registrations) | n | info | 2 | 3 |

## Reliability

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Registrations attempted (all levels) | n | info | 57 | 75 |
| Success rate - all levels | ratio | higher | 0.351 | 0.973 |
| Success rate - concurrency 1 | ratio | higher | 0.667 | 1.0 |
| Success rate - concurrency 2 | ratio | higher | - | - |
| Success rate - concurrency 4 | ratio | higher | - | - |
| Connect refusals (all levels) | n | lower | 1 | 0 |
| Failures in other phases | n | lower | 36 | 2 |
| Unexpected disconnects | n | lower | 10 | 0 |
| Probe session failures | n | lower | 1 | 0 |
| Failure reasons |  | info | connect:1; confirm_login:24; fill_submit:6; load_form:6 | mail_wait:2 |

## Concurrency

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Slowdown vs concurrency 1 - at 2 | x | lower | - | - |
| Slowdown vs concurrency 1 - at 4 | x | lower | - | - |
| Throughput - at 1 | reg/min | higher | 0.9 | 7.8 |
| Throughput - at 2 | reg/min | higher | - | - |
| Throughput - at 4 | reg/min | higher | - | - |
| Max parallel sessions observed without refusal | n | higher | 0 | 1 |

## Stability

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Registration time IQR / median (concurrency 1) | ratio | lower | 0.017 | 0.172 |
| Registration time coefficient of variation (concurrency 1) | ratio | lower | 0.012 | 0.087 |
| p95 / median registration time (all levels) | x | lower | 1.32 | 3.62 |
| Connect time p95 (all levels) | ms | lower | 10936 | 1443 |

## Network

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Script<->browser CDP round-trip - median | ms | lower | 408 | 2 |
| Script<->browser CDP round-trip - p95 | ms | lower | 816 | 10 |
| Static page TTFB (browser->server) - median | ms | lower | 198 | 171 |
| Static page DOMContentLoaded - median | ms | lower | 632 | 446 |
| Static page load, script-observed - median | ms | lower | 5584 | 449 |
| Egress country |  | info | US | IN |
| Egress network (ASN) |  | info | AS60068 Datacamp Limited | AS9829 National Internet Backbone |
| Distinct egress IPs across probes | n | info | 2 | 1 |
| Probe sessions | n | info | 2 | 3 |

## Fingerprint

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Automation tells (count) | n | lower | 0 | 5 |
| Tells |  | info | none | webdriver,headless_ua,software_gpu,no_plugins,no_window_chrome |
| navigator.webdriver |  | info | False | True |
| Headless user agent |  | info | False | True |
| WebGL renderer |  | info | WebKit WebGL | ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver) |
| Platform |  | info | Linux x86_64 | Win32 |
| CPU cores |  | info | 16 | 20 |
| Device memory (GB) |  | info | 8 | 16 |
| Plugins |  | info | 5 | 0 |
| Languages |  | info | en-US,en | en-GB |
| Timezone |  | info | America/New_York | Asia/Calcutta |
| Screen |  | info | 1280x800 | 1280x800 |
| Window |  | info | 1280x800 | 1280x800 |
| User agent |  | info | Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36 | Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/156.0.8078.4 Safari/537.36 |

## Integration

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| SDK |  | info | steel-sdk | playwright (built-in) |
| Adapter lines of code | LOC | lower | 14 | - |
| Setup steps | n | lower | 3 | - |
| Provider-specific workarounds | n | lower | 1 | - |
| Free tier (as documented) |  | info | $30 one-time credit, 10 concurrent, 15 min sessions | - |

## Cost

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Browser-minutes used (registrations) | min | info | 73.1 | 24.7 |
| Browser-minutes used (probes) | min | info | 1.3 | 0.1 |
| Browser-seconds per successful registration | s | lower | 219.3 | 20.3 |

## Overall

| Metric | Unit | Better | steel | local |
|---|---|---|---|---|
| Weighted score (/100) |  | higher | 100.0 | - |
| Rank |  | info | 1 | control |
| Rank 1 % (weights perturbed) | % | higher | 100.0 | - |
| Rank 1 % (any weights) | % | higher | 100.0 | - |
