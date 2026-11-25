# Browser fingerprints by cloud browser (probe check-ins from 2026-11-14)

What each provider's browser reveals to the website, independent of how the agent behaves. % = share of probe check-ins. Rule IDs as in detection.md (rules v1-2026-11-12, hash ea34dc032d).

## Summary

| Provider | Check-ins | BotD says bot (F1) | webdriver / headless UA (F2) | Software GPU (F3) | Timezone vs IP mismatch (F4) | Datacenter IP (N1) | Reported OS | Timezone | IP country | Classifier: humanized flagged (D1 / D2) |
|---|---|---|---|---|---|---|---|---|---|---|
| local | 224 | 100% | 100% | 100% | 100% | 100% | Linux (100%) | UTC (100%) | US (100%) | 3% / 4% |
| browserless | 222 | 100% | 100% | 100% | 100% | 100% | Linux (100%) | UTC (100%) | US (100%) | 5% / 7% |
| steel | 221 | 0% | 0% | 0% | 38% | 57% | Linux (100%) | America/New_York (99%) | US (62%), GB (37%) | 2% / 2% |
| browserbase | 105 | 0% | 0% | 0% | 0% | 100% | Linux (100%) | America/Los_Angeles (100%) | US (100%) | 2% / 0% * |
| hyperbrowser | 215 | 0% | 0% | 100% | 100% | 100% | Linux (100%) | America/Los_Angeles (100%) | GB (100%) | 0% / 0% |

Classifier column: frozen behaviour classifier v1 (full model, threshold set so 95% of held-out volunteer windows pass), share of 45-s humanized-agent windows flagged as bot on each test evening (Day 1 = 22 Nov / Day 2 = 23 Nov). Naive bots were flagged 100% on every provider both days, so only the humanized rate is shown; * = too few windows (Browserbase free-tier 402 on Day 2). This column measures behaviour; the others measure the browser itself and are the same for naive and humanized agents.

Rules: F1 BotD (FingerprintJS) classifies the browser as automated; F2 webdriver flag or "HeadlessChrome" user agent; F3 software-rendered graphics; F4 browser timezone not plausible for the IP's country; N1 IP belongs to a hosting/datacenter network.

## Detail per provider

### local

- Check-ins: 224 (human 41, naive 183), distinct IPs: 1
- Automation tells: navigator.webdriver = true 100%, "HeadlessChrome" in user agent 100%, software GPU (SwiftShader / llvmpipe) 100%, no browser plugins 100%, window.chrome missing 100%, notification permission inconsistent 100%
- Browser build: HeadlessChrome (100%); OS claimed: Linux (100%)
- Graphics (WebGL): SwiftShader (100%)
- Screen: 1280x800 (100%); hardware: 2 CPU / 8 GB (100%)
- Timezone: UTC (100%)
- Network: MICROSOFT-CORP-MSN-AS-BLOCK - Microsoft  (100%)
- Check-ins with any tell, by mode: human 100%, naive 100%

### browserless

- Check-ins: 222 (human 40, naive 182), distinct IPs: 154
- Automation tells: navigator.webdriver = true 100%, "HeadlessChrome" in user agent 100%, software GPU (SwiftShader / llvmpipe) 100%
- Browser build: HeadlessChrome (100%); OS claimed: Linux (100%)
- Graphics (WebGL): SwiftShader (100%)
- Screen: 1920x1080 (100%); hardware: 4 CPU / 8 GB (100%)
- Timezone: UTC (100%)
- Network: DIGITALOCEAN-ASN - DigitalOcean, LLC (100%)
- Check-ins with any tell, by mode: human 100%, naive 100%

### steel

- Check-ins: 221 (human 39, naive 182), distinct IPs: 133
- Automation tells: none
- Browser build: Chrome (100%); OS claimed: Linux (100%)
- Graphics (WebGL): WebKit WebGL (100%)
- Screen: 1280x800 (100%); hardware: 12 CPU / 16 GB (20%), 16 CPU / 16 GB (15%)
- Timezone: America/New_York (99%), America/Toronto (1%)
- Network: CDN77 Datacamp Limited (29%), CACHENETWORKS - CacheFly (24%)
- Check-ins with any tell, by mode: human 0%, naive 0%

### browserbase

- Check-ins: 105 (human 14, naive 91), distinct IPs: 8
- Automation tells: none
- Browser build: Chrome (100%); OS claimed: Linux (100%)
- Graphics (WebGL): Mesa (100%)
- Screen: 1280x800 (100%); hardware: 2 CPU / 8 GB (100%)
- Timezone: America/Los_Angeles (100%)
- Network: AMAZON-02 - Amazon.com, Inc. (100%)
- Check-ins with any tell, by mode: human 0%, naive 0%

### hyperbrowser

- Check-ins: 215 (human 39, naive 176), distinct IPs: 4
- Automation tells: software GPU (SwiftShader / llvmpipe) 100%
- Browser build: Chrome (100%); OS claimed: Linux (100%)
- Graphics (WebGL): SwiftShader (100%)
- Screen: 1280x800 (100%); hardware: 4 CPU / 4 GB (100%)
- Timezone: America/Los_Angeles (100%)
- Network: CDN77 Datacamp Limited (100%)
- Check-ins with any tell, by mode: human 100%, naive 100%
