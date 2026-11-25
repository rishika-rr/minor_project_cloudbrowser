# Findings & Insights — Comparative Analysis of Cloud Browsers

Living summary of everything the project has established, with pointers to the detailed result files.
Last updated: 2026-11-25 (Test 4 scored; humanizer v3 did not evade frozen detectors).

> Scope: a self-hosted Mastodon testbed on an Azure VM; five cloud browsers (local control, Browserless,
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
Reproduced across three test evenings (`results/classifier/test_results.md`, `daily_tracking.md`):

| Mode | 22 Nov | 23 Nov | 24 Nov |
|---|---|---|---|
| Naive | 100% caught | 100% caught | 100% caught |
| Humanized | 2% | 2% | 1% |
| Real volunteers | passed (95%+) | passed | passed |

- **Humanizing the input defeats the behaviour classifier**, at roughly the human false-positive rate.
- The humanized agents also beat **every behaviour rule** (duplicate text, write-bursts, cron-like timing).
- For context, Iliou et al.'s own "advanced" bots are caught ~5% by the same model — input-level humanization
  beats this class of detector in their data too.

### 2b. What still catches the humanized agents — fingerprint & network (per provider)
From ~560 probe check-ins (`results/detection/fingerprints.md`):

| Browser | BotD flags bot | webdriver/headless | Software GPU | TZ ≠ IP | Datacenter IP |
|---|---|---|---|---|---|
| Local | 100% | 100% | 100% | 100% | 100% |
| Browserless | 100% | 100% | 100% | 100% | 100% (DigitalOcean) |
| Steel | 0% | 0% | 0% | 40% | 59% (rotating CDNs, 88 IPs) |
| Browserbase | 0% | 0% | 0% | 0% | 100% (Amazon) |
| Hyperbrowser | 0% | 0% | 100% | 100% | 100% (CDN77) |

- **Fingerprint is a property of the provider, not the agent** — naive and humanized are identical here.
- **Browserbase has the cleanest fingerprint** (caught only by its Amazon IP). **Steel is hardest to pin**
  (rotating IPs, some not flagged as datacenter). **Local/Browserless announce themselves** as automated.

### 2c. Two-day rule detector (`results/detection/detection.md`)
- Over the two test days, **every agent cohort reaches the "detected after 2 flagged days" threshold** —
  naive via behaviour+network+fingerprint, humanized via **network + fingerprint only**.
- **0 of 4 real volunteers were detected**, which makes the detector credible. (Some volunteers tripped
  single-day rules — follow/write bursts from cramming activity into 15 min — but none reached 2 days.)

## 3. Classifier vs the published baseline (`results/classifier/benchmark.md`)
- On Iliou et al. 2021's own splits: **D1 1.00 vs their 1.00**, **D2 1.00 vs their 0.93** (mouse module).
  Caveat: their test set is small (~30 sessions).

## 4. Adaptive classifier (v2) — the defender's turn (`results/classifier/adaptive.md`)
Trained on Day 1 **with humanized agents included**, tested on Day 2 (agents unseen that day):

- **Catches 100% of humanized windows on Day 2, at the same 5% human false-positive budget** (frozen v1: 3%).
- **Headline contribution — the discriminative features:** `speed_p90`, `step_entropy`, `preclick_moves_mean`,
  `speed_mean`, `turn_mean`, `jerk_std`. These separate **agentic (humanized-bot) motion from human motion**
  even though the agent was calibrated on human data. A defender can compute them without the attacker's
  samples. They reflect **structural limits of remote browser control** (peak pointer speed capped near the
  headless ~60 Hz frame rate vs ~100 Hz for a real hand; jerk/entropy of synthetic curves) — not behavioural
  mistakes.
- **The 100% is not a sign of a weak humanizer** — it is what supervised detection does when trained on the
  attack's own samples. Humanizer quality is proven by frozen v1 (0–7%, = human floor) and by beating all
  behaviour rules.
- **Caveat (honest):** Day 2 reuses the same humanizer, so this is the *known-attack* case, not generalisation
  to a *novel* humanization method (future work).

## 4b. Transport-layer fingerprint — TLS JA4 (`results/detection/tls_fingerprints.md`)
Controlled capture of each browser's TLS ClientHello (cleartext, survives a residential proxy) vs a real
desktop Chrome and a phone:

- **All providers drive Chromium → identical Chrome cipher fingerprint (`8daaf6152771`) = a real Chrome's.**
- **Local headless build is byte-for-byte identical to real Chrome at TLS** (same a-part, cipher hash,
  extension set) — though it's caught by every other layer. The stealth providers differ only by **1–2
  build-specific extensions** (`0xca34`, `0x12e0`) — a weak, brittle tell, not a cloud-vs-human difference.
- A non-Chrome device (the phone, cipher `2b729b4bf6f3`) is clearly different → **JA4 separates engines/builds,
  not bots from humans.**
- **Conclusion:** transport fingerprinting is not a reliable standalone defence against a well-configured cloud
  browser — it only catches engine/build mismatches. (Matches the pre-registered prediction.)
- HTTP/2 settings are encrypted → would need server-side h2 introspection (future work).

## 5. Cross-cutting insights (the project's thesis)
1. **Behaviour is cheaply solvable for the attacker.** ~$1 of LLM text + input calibrated on 3 volunteers
   defeats a behaviour classifier that catches naive bots perfectly.
2. **The detectable surface moves to what the attacker doesn't control** — provider fingerprint, datacenter
   IP; and, as durable defences, network transport (JA4/HTTP2) and the account graph.
3. **Behavioural detection is not dead — it fails only against an attack it has never seen.** A defender who
   retrains on humanized samples restores it at no extra false-positive cost. Arms-race equilibrium: the
   attacker's one-time humanization is beaten by the defender's one-time retraining.
4. **Provider stealth quality — not speed — is the real product difference** between cloud browsers.

## 5b. Limits of behavioural humanization (humanizer v3, Day 4, 25 Nov)
"Ultimate humanizer" — the attacker's fullest effort — adds physiological tremor (~8–12 Hz), 1–3 corrective
sub-movements, mid-move micro-pauses, pre-click hover, and wide per-agent personalities, aimed at the exact
features the classifier used. Tested against the FROZEN v1 and v2 (no retraining) to see what still gives it
away. **What humanization cannot fix from a cloud browser (irreducible tells):**
1. **Input cadence capped at the headless frame rate (~60 Hz)** vs 100–1000 Hz on real devices — bounds
   `speed_p90`, `dt_median`, high-frequency `jerk`. The hardest, structural tell.
2. **Synthetic tremor/noise** lacks a real hand's physiological-tremor spectrum and sensor quantization.
3. **Open-loop motion** — no real visual-feedback correction loop; corrective-submovement timing only approximated.
4. **Typing** models inter-key intervals, not key-hold (keydown→keyup) durations or n-key rollover.
5. **Action choice is weighted-random**, not coupled to on-screen content as human attention is.
Thesis: humanization matches the *low-order* statistics of human input; the *high-frequency temporal structure*
— bounded by frame-rate dispatch and the absent sensorimotor loop — remains an irreducible tell.

**Day-4 empirical result (`results/classifier/humanizer_v3.md`): maximal humanization did NOT evade the frozen
detectors — v1 ~4%, v2 ~99%, same as the simpler v2 humanizer.** Per-window feature medians show why — the top
tells did not close:

| Feature | Real human | v2 bot | v3 bot | |
|---|---|---|---|---|
| `dt_median` (ms between samples) | 11 | 16 | 16 | frame-rate bound — unchanged |
| `speed_p90` (peak speed) | 2.30 | 0.78 | 0.76 | frame-rate bound — unchanged |
| `preclick_moves_mean` | 12 | 0 | 0 | agent freezes before clicking |
| `step_entropy` | 4.15 | 3.07 | 3.04 | unchanged |
| `jerk_std` | 0.02 | 0.73 | 0.67 | real hands are smoother; barely moved |

So the surviving tells are exactly the irreducible ones: **input cadence / fast-flick dynamics (the ~60 Hz
frame-rate cap) and fine pre-click dynamics.** The attacker can vary the curves, but not the clock — which is
why a detector trained on an earlier humanizer still catches an improved one.

## 6. Honesty log (limitations to state in the report)
- Volunteers tripped single-day behaviour rules (follow/write bursts); none reached 2-day detection.
- Classifier "win" over Iliou is on a small test set.
- One volunteer account showed a datacenter IP (VPN) and is excluded.
- **Browserbase free tier exhausts after ~1 hour/month** → Day 2 Browserbase data is thin (402); use Day 1.
  (This is itself a finding about the free tier.)
- Adaptive v2 is the known-attack case, not novel-humanizer generalisation.
- Humanizer limits: see section 5b (frame-rate cap, synthetic tremor, open-loop motion, no key-hold model,
  content-decoupled action choice).
- Volunteers n=3 (one never scrolled via wheel); human profile is from a small sample on one site/OS mix.

## 7. Status / still open
- [x] Stretch: transport-layer TLS JA4 of the providers vs a real browser — **done** (section 4b);
      separates by build/engine, not cloud-vs-human, as predicted. HTTP/2 settings left as future work.
- [~] More test nights (Day 3+): runner automated, Browserbase skipped (free-tier 402); each night scored by BOTH frozen v1 and adaptive v2 via daily_scores.py -> results/classifier/daily_tracking.md.
- [~] Day 4 (25 Nov): humanizer v3 ("ultimate humanizer") deployed, frozen v1/v2 unchanged — tests what survives maximal humanization.
- [ ] Demo video (2–3 min), report, PPT.
