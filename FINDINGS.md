# Findings & Insights — Comparative Analysis of Cloud Browsers

Living summary of everything the project has established, with pointers to the detailed result files.
Last updated: 2026-11-30.

> **Correction (2026-11-29).** A missing end date in the data query made per-evening counts cumulative and put Test 2 into the saved v2's
> training set. All numbers below are corrected; details in `results/classifier/adaptive.md`. Earlier wording that blamed every feature on the
> 60 Hz frame rate is withdrawn.

> Scope: a self-hosted Mastodon testbed on an Azure VM; five browser environments (local control, Browserless,
> Steel, Browserbase, Hyperbrowser) driven through one Playwright harness; two workloads and a bot-detection
> stack (fingerprint + network + behaviour rules, plus an ML behaviour classifier).

---

## 1. Workload A — comparing the cloud browsers (registration benchmark)

- **Raw speed is not the real differentiator.** Server-side timing drift swamped per-provider latency at a
  single session, so "which is fastest" was the wrong question.
- **Reliability under concurrency is the real axis.** Local Chromium peaked ~8 parallel (39 reg/min) and
  saturated at 16 (CPU 97%, RAM 95%); Steel's free tier degraded at 8–10 parallel (success 46% → 23%), with
  the delay inside Steel, not our server.
- **Cheap server-side friction works:** Mastodon rejecting any form submitted in < ~3 s blocked the fastest
  naive scripts for free.
- Detail: `results/evaluation_matrix.md`, `results/scaling/`.

## 2. Workload B — humanized agents vs the detection stack

### 2a. Behaviour classifier (frozen v1, never saw humanized agents) — the fair test
v1 was trained on 22 Nov at 19:11 IST, before Test 1 began at 19:30 (`results/classifier/daily_tracking.md`):

| Windows flagged by v1 | Test 1 (22 Nov) | Test 2 (23 Nov) | Test 3 (24 Nov) | Test 4 (25 Nov) |
|---|---|---|---|---|
| Naive | 100% (210) | 100% (164) | 100% (163) | 100% (171) |
| Humanized | 1.8% (226) | 3.2% (186) | 0.5% (187) | 3.7% (191) |

- **Humanizing the input gets past this classifier**: the flag rate stays below the 5% human false-positive budget, which
  is fixed by construction from three volunteers (55 windows).
- The humanized agents trip **few behaviour rules** (3 of 35 subject-days for B3, 1 for B4). The naive agents' 100% rate
  comes mainly from duplicate canned text (B4 on 36 of 36 days; B2 never fired), which is part of their design.
- Iliou et al.'s own "advanced" bots are caught ~5% by the same mouse model.

### 2b. What still catches most humanized agents — fingerprint & network (per provider)
From 1,199 probe check-ins (`results/detection/fingerprints.md`):

| Browser | BotD flags bot | webdriver/headless | Software GPU | TZ ≠ IP | Datacenter IP |
|---|---|---|---|---|---|
| Local (on the Azure VM) | 100% | 100% | 100% | 100% | 100% |
| Browserless | 100% | 100% | 100% | 100% | 100% (173 IPs) |
| Steel | 0% | 0% | 0% | 35% | 52% (150 IPs) |
| Browserbase | 0% | 0% | 0% | 0% | 100% (Amazon) |
| Hyperbrowser | 0% | 0% | 100% | 100% | 100% |

- **Fingerprint is a property of the provider, not the agent** — naive and humanized are identical here.
- **Browserbase has the cleanest fingerprint** (caught only by its datacentre IP). **Steel is hardest to pin** on the
  network. **Local and Browserless announce themselves** as automated.

### 2c. Two-day rule detector (`results/detection/detection.md`)
- All 10 naive agents and 9 of 10 humanized agents reach the two-flagged-days threshold (the exception is one Browserbase
  agent, whose data stopped when the free tier ran out). Humanized agents are caught by **network + fingerprint**.
- **0 of 4 volunteers were detected**, although some tripped single-day rules by cramming activity into 15 minutes.

## 3. Classifier vs the published baseline (`results/classifier/benchmark.md`)
- On Iliou et al. 2021's own splits: **D1 1.00 vs their 1.00**, **D2 1.00 vs their 0.93** (mouse module).
  Caveat: their test set is small (~30 sessions).

## 4. Adaptive classifier (v2) — the defender's turn (`results/classifier/adaptive.md`)

| Humanized windows flagged (* in-sample) | Test 1 | Test 2 | Test 3 | Test 4 |
|---|---|---|---|---|
| Saved v2 (trained on Tests 1 and 2) | 99.6%* | 100%* | 98.9% | 99.0% |
| Replication trained on Test 1 only (post hoc) | 99.6%* | 100% | 99.5% | 98.4% |

- **Retraining once on samples of these agents flags about 99% of their windows on later evenings**, at a held-out human
  false-positive rate of 5.5% for the replication.
- **Main contribution — the discriminative features:** `speed_p90`, `step_entropy`, `preclick_moves_mean`, `speed_mean`,
  `turn_mean`, `jerk_std`. They separate these agents' motion from the volunteers' although the agents were calibrated on
  volunteer data, and they tell a defender what to measure.
- **Caveat:** the accounts, browsers and humanizer family are the same on every evening (known attack). Transfer to a
  different humanizer is untested.

## 4b. Transport-layer fingerprint — TLS JA4 (`results/detection/tls_fingerprints.md`)
Controlled capture of each browser's TLS ClientHello (cleartext, survives a residential proxy) vs a real
desktop Chrome and a phone:

- **Every browser captured (local, Browserless, Steel, Hyperbrowser) has real Chrome's cipher fingerprint (`8daaf6152771`).**
  Browserbase was not captured (402).
- **Local headless build is byte-for-byte identical to real Chrome at TLS** (same a-part, cipher hash,
  extension set) — though it's caught by every other layer. The stealth providers differ only by **1–2
  build-specific extensions** (`0xca34`, `0x12e0`) — a weak, brittle tell, not a cloud-vs-human difference.
- A non-Chrome device (the phone, cipher `2b729b4bf6f3`) is clearly different → **JA4 separates engines/builds,
  not bots from humans.**
- **Conclusion:** transport fingerprinting is not a reliable standalone defence against a well-configured cloud
  browser — it only catches engine/build mismatches. (Matches the pre-registered prediction.)
- HTTP/2 settings are encrypted → would need server-side h2 introspection (future work).

## 5. Cross-cutting insights
1. **A behaviour detector that has never seen an attack is cheap to defeat**: LLM text plus input calibrated on 3 volunteers
   passes a classifier that catches every naive bot.
2. **What still shows is what the operator does not control**: the provider's fingerprint and datacentre IP.
3. **Behaviour still carries signal.** Retraining on samples of the attack restored detection for this agent family, and the
   features behind it are the reusable result.
4. **Provider reliability under free-tier concurrency and fingerprint quality, not speed, are the product differences.**

## 5b. Humanizer v3 (Test 4, 25 Nov) (`results/classifier/humanizer_v3.md`)
Our strongest attempt: tremor (~8–12 Hz), 1–3 corrective sub-movements, micro-pauses, pre-click hover, wide personalities.
Saved detectors, no retraining: v1 flags 3.7%, v2 99.0%, the Test-1-only replication 98.4%.

| Feature (median per window) | Human (55) | Humanizer v2 (599) | Humanizer v3 (191) |
|---|---|---|---|
| `dt_median` (ms between samples) | 11 | 16 | 16 |
| `speed_p90` (px/ms) | 2.30 | 0.79 | 0.76 |
| `preclick_moves_mean` | 12 | 0 | 0 |
| `step_entropy` (bits) | 4.15 | 3.09 | 3.04 |
| `jerk_std` | 0.02 | 0.77 | 0.67 |

- The features changed little. Only `dt_median` is tied to the ~60 Hz headless frame rate; pointer speed is not capped by
  it, and pre-click motion, turning and jerk follow at least partly from our generator.
- Known limits of the humanizer: synthetic tremor, open-loop motion, no key-hold model, action choice not tied to content.

## 6. Honesty log (limitations to state in the report)
- Volunteers tripped single-day behaviour rules (follow/write bursts); none reached 2-day detection.
- Classifier "win" over Iliou is on a small test set.
- One volunteer account showed a datacenter IP (VPN) and is excluded.
- **Browserbase free tier exhausts after ~1 hour/month** → Day 2 Browserbase data is thin (402); use Day 1.
  (This is itself a finding about the free tier.)
- Adaptive v2 is the known-attack case, not novel-humanizer generalisation.
- Analysis error found and corrected on 2026-11-29 (cumulative evenings, Test 2 leaked into the saved v2).
- Windows from one subject are not independent; significance tests across windows are descriptive.
- Workload A medians at concurrency 1 rest on 5–6 runs per provider; in the scaling run 36 of Steel's 37 failures came after connect.
- Volunteers n=3 (one never scrolled via wheel); human profile is from a small sample on one site/OS mix.

## 7. Status
Report (`report/main.pdf`) and demo-video tooling (`report/demo/`) are in the repo. Open: multi-site human data, a different
humanizer, residential egress, HTTP/2 and account-graph signals.
