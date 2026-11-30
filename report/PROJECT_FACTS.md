# PROJECT_FACTS — source-cited fact sheet for the report

> Corrected 2026-11-30: classifier counts, v2 training set, success rates, personas and frame-rate claims (see `results/classifier/adaptive.md`).

Every item cites a repo source (`file:line`, CSV, or committed result). Numbers here are copied into the
report only via `report/figures/stats.json`. **Nothing is invented; gaps are marked `TODO`.**
Framing (user-confirmed): the report **leads with the humanisation-vs-bot-detection story**; the cloud-browser
provider benchmark (Workload A) is supporting context.

---

## 1. Problem statement & research questions
Cloud (remote) browser services let one client drive many real Chromium browsers over CDP, which lowers the
cost of operating many automated social-media accounts. The project asks, on a self-hosted sandbox:

- **RQ1 (benchmark).** How do cloud browser providers compare with a local browser, and with each other, on
  reliability, latency, concurrency, integration cost and fingerprint exposure for a social-platform workload?
  (`README.md:1-6`, `benchmark_register.py:1-20`, `analyze_benchmark.py:29-40`)
- **RQ2 (detection).** Can LLM-driven, human-calibrated agents running through cloud browsers evade a layered
  bot-detection stack (fingerprint + network + behaviour rules + a behaviour classifier) that catches naive
  scripted bots? (`workload_b.py`, `detect.py:30-75`, `classifier.py`)
- **RQ3 (limits of humanisation).** Pushing humanisation to its practical maximum, which behavioural features
  still separate agentic motion from real human motion, and are they fixable from a cloud browser?
  (`humanizer_analysis.py`, `results/classifier/humanizer_v3.md`, `FINDINGS.md:§5b`)
- **RQ4 (durable defence).** Do transport-layer fingerprints (TLS JA4) distinguish cloud browsers from a real
  browser? (`tls_report.py`, `results/detection/tls_fingerprints.md`)

## 2. System architecture & hosting
- **Testbed:** self-hosted **Mastodon v4.7.5** (`ghcr.io/mastodon/mastodon:v4.7.5`, confirmed on VM) on an
  **Azure VM, Central India, 2 vCPU / 7.7 GiB RAM** (confirmed: `nproc`=2, `free -h`=7.7Gi), host
  `mastodon.centralindia.cloudapp.azure.com`.
- **HTTPS / reverse proxy:** Caddy (`server/Caddyfile.snippet`); automatic TLS.
- **Mail:** Mailpit for sign-up confirmation, reached via SSH tunnel to `127.0.0.1:8025`
  (`benchmark_register.py:39,75-93`).
- **Client/harness:** Python + Playwright (async), on the laptop for Workload A, on the VM for Workload B
  (`benchmark_register.py`, `workload_b.py`). One provider-adapter layer (`providers.py`) is the only
  provider-specific code.
- **Server-side signal collection (Workload B):** a collector service (`server/collector.py`,
  `server/cbtestbed-collector.service`) on `127.0.0.1:8091` receives `/_collect/probe` and
  `/_collect/telemetry`; CrowdSec runs in detect-only mode (`server/install_detection.sh`). Exports via
  `server/export_signals.sh`; pulled with `fetch_signals.py`.
- **Data flow:** harness → provider adapter → cloud/local Chromium → Mastodon (Caddy/HTTPS) →
  append-only logs (`logs/benchmark.jsonl`, `logs/workload_b.jsonl`) + server telemetry (`data/server/*`) →
  analysis scripts → `results/`.

## 3. Providers tested & adapter abstraction
- **Five environments:** `local` (control, headless Chromium on the host), **Browserless, Steel, Browserbase,
  Hyperbrowser** (`benchmark_register.py:38`, `providers.py:34-60+`).
- **Adapter contract:** `open_browser(pw, provider, storage_state, headed) -> (browser, ctx, page,
  connect_ms)` with `browser._timing={create_ms, cdp_ms}`; `close_browser` disconnects **and releases** the
  remote session to stop billing (`providers.py:1-6`). Adapters are the only provider-specific code; every
  other script is provider-agnostic.
- **Provider quirk found & handled:** Browserless resets viewport to 800×600 on navigation unless launched
  with `defaultViewport` (`providers.py:37-39`).

## 4. Workload A vs Workload B
- **Workload A — scripted registration benchmark** (`benchmark_register.py`): every provider runs the
  *identical* sign-up → email-confirm → login script; only the adapter differs. Design: **rounds** (each round
  visits every provider once in fresh random order so time-of-day can't favour one), **probe** (per provider
  per round: CDP round-trip, static-page TTFB, fingerprint, egress IP — no account), **levels** (N
  registrations started with `asyncio.gather` → concurrency/free-tier caps). **Phases:** connect, load_form,
  fill_submit, mail_wait, confirm_login, release. `provider_ms = total − mail_wait − form_hold − release`
  (server-side waits not charged to the provider) (`benchmark_register.py:12-20,267-275`). Mastodon rejects
  forms submitted < `FORM_MIN_S=3.5 s` after render ("too fast"); the enforced wait is logged as
  `form_hold_ms` and excluded (`benchmark_register.py:42-44,228-230`).
- **Workload B — persona sessions + humanisation vs detection** (`workload_b.py`, `humanize.py`,
  `content.py`): pre-registered accounts log in through their own provider and act over a daily window; a
  server-side detection stack scores them. Two agent modes (naive, humanized) plus human volunteers.

## 5. Personas, cohorts, the three account types
- **Persona:** Workload B uses ONE shared persona (`config/workload_b.json`). The four archetypes in `config/personas.json`
  belong to the older base harness and were not varied.
- **Workload B agent cohort:** per provider, **2 naive + 2 humanized** accounts (20 agents over 5 providers),
  all pre-registered via Workload A (`config/workload_b.json`, `config/agents.json`).
- **Background seeding:** background accounts + posts seeded on the VM so the timeline is non-empty
  (`server/seed_background.py`, `server/create_background_accounts.sh`).
- **The three account types compared:**
  1. **Human (volunteers V1–V4)** — real people using the site for one ~15-min session via a shared
     Tampermonkey recorder (`server/probe/recorder.user.js`); anonymised to V1–V4
     (`config/volunteers.json`).
  2. **Scripted ("naive") agents** — fixed canned actions/text, no humanisation (`workload_b.py`:
     `choose_naive_action`, `naive_action`).
  3. **LLM-driven ("humanized") agents** — Gemini-written posts (`content.py`) + human-calibrated input
     (`humanize.py`, profile from `fit_profile.py`).
  **How compared:** identical server-side signals for all three (same recorder + collector), then (a) the
  frozen **rule detector** (`detect.py`), (b) the frozen **behaviour classifier** (`classifier.py`,
  `models/classifier_v1`), and (c) **per-window feature distributions** (`humanizer_analysis.py`).

## 6. Metrics — formula, source, justification (viva-critical)
**Workload A evaluation matrix** (weights sum to 1; `analyze_benchmark.py:29-40`):
| Metric | Formula / source | Weight | Why chosen |
|---|---|---|---|
| `provider_ms_L1` | median registration ms at level 1, excl. mail+form hold | 0.20 | pure provider script speed, server waits removed |
| `success_rate` | completed / attempted, all levels | 0.20 | reliability is the primary fitness for multi-account use |
| `connect_ms` | session API + CDP attach median | 0.10 | per-session startup cost |
| `cdp_rtt_ms` | median `page.evaluate('1')` round-trip | 0.10 | dominates every CDP command; integration latency |
| `success_rate_maxlevel` | success at highest concurrency | 0.10 | free-tier concurrency handling |
| `slowdown_maxlevel` | provider_ms(max)/provider_ms(1) | 0.10 | degradation under load |
| `stability_iqr_ratio` | IQR/median of provider_ms at L1 (+ disconnects) | 0.05 | session-to-session consistency |
| `integration_overhead` | adapter LOC + 5·setup_steps + 10·workarounds | 0.05 | engineering cost (`config/integration.json`) |
| `stealth_flags` | automation tells exposed (webdriver, headless UA, software GPU…) | 0.10 | detectability of the raw browser |
Scores min-max normalised across cloud providers, weighted; `local` shown as reference, not ranked. Rank
stability tested with 2,000 weight perturbations (`results/evaluation_matrix.md`).

**Workload B / detection metrics:**
- **Rule detector** (`detect.py:30-75`): browser rules F1–F4 (BotD automation; webdriver/headless UA;
  software GPU; timezone≠IP country), network N1–N4 (datacenter IP; ≥3 IPs/day; IP shared by ≥3 accounts;
  CrowdSec alert), behaviour B1–B5 (≥6 writes/60 s; within-session gap CV<0.35; cron-like daily start;
  duplicate text; ≥5 follows/day). A subject-day is flagged if any rule fires; a subject is **detected** after
  `K_flagged_days=2`. Rules are frozen (`RULES_HASH`). Justification: layered, server-observable signals; no
  single layer suffices against humanised agents.
- **Behaviour classifier** (`classifier.py`): 45-s activity windows; mouse features + full features
  (clicks/keys/wheel); models RF / HistGradientBoosting / logistic + a human-only novelty model; GroupKFold by
  subject; threshold set so **95 % of held-out human windows pass** (`HUMAN_PASS=0.95`). Reported as
  share of windows flagged per cohort, with the frozen v1 model.
- **Discriminative features** (RF importances, `results/classifier/adaptive.md`): speed_p90, step_entropy,
  preclick_moves_mean, speed_mean, turn_mean, jerk_std. Used in the "limits of humanisation" analysis.

## 7. Experiments run (dates, n, free-tier limits)
- **Workload A full run:** 2026-11-10 (`git log`), **286 registration attempts** across 5 providers (local 108,
  steel 88, others 30 each; `logs/benchmark.jsonl`), levels 1/2/4, 3 rounds; scaling run local 1–16, Steel
  1–10 (`results/scaling.csv`).
- **Workload B naive study:** 14–21 Nov 2026 (memory/`FINDINGS.md`); **calibration (volunteers + naive):**
  22 Nov; **Test 1–4 (naive + humanized):** 22/23/24/25 Nov; humanizer v3 on Test 4 (25 Nov).
- **Measured latency** (main runs, concurrency 1, n = 5–6 each): provider_ms median local 3.3 s, Hyperbrowser 35.3,
  Browserbase 40.2, Steel 40.7, Browserless 41.5 s. Success (levels 1/2/4, harness faults excluded): local 26/26, Steel
  28/28, Browserbase 20/24, Browserless 17/25, Hyperbrowser 14/26.
- **Windows per test evening:** scripted 210/164/163/171, humanized 226/186/187/191; 55 volunteer windows.
- **Free-tier limits hit** (`config/integration.json`, `FINDINGS.md`): Browserbase free = **1 browser-hour /
  month** → returned HTTP 402 once exhausted (calibration + Tests; Browserbase skipped from Tests 3–4). Steel
  $30 one-time credit, 10 concurrent, 15-min sessions; Browserless 1,000 units/month, 2 concurrent, 60-s
  session cap (this 60-s cap set `burst_max_s` for all providers); Hyperbrowser 3k–5k credits, 1 concurrent on
  the free tier (caused "max 1 session" collisions on Test 3).

## 8. Known limitations & threats to validity
- Volunteers **n=3 usable** (V1, V2, V4; V3 produced no data; V4 recorded no wheel/scroll — touch/scrollbar)
  on a small OS/browser mix → human profile is a small single-site sample.
- Server-side clock drift made per-provider **L1 latency differences unreliable**; robust Workload A findings
  are reliability, concurrency caps, fingerprint tells, egress (`cloud-browser-testbed` memory).
- Single-region hosting (Central India); all cloud egress is **US datacenter IPs**.
- Classifier benchmark vs Iliou et al. 2021 uses their **small test set** (~30 sessions).
- Adaptive v2 and humanizer v3 share the same humanizer family (known-attack vs novel-attack caveat).
- **Browserbase free-tier 402** truncates its Workload B data (use Day-1/Test-1 figures).
- One volunteer account showed a datacenter IP (VPN) and is excluded.
- Humanizer limits: ~60 Hz input cadence (sets dt_median only), synthetic tremor spectrum, open-loop motion,
  no key-hold model, content-decoupled action choice (`humanize.py` docstring, `FINDINGS.md:§5b`).

## 9. Data inventory
| File | Rows (data) | Key columns | Dates | Workload / providers | Notes |
|---|---|---|---|---|---|
| `logs/benchmark.jsonl` | 428 (286 account) | provider, level, mode, phases, provider_ms, total_ms, browser_s, fingerprint | 2026-11-10 | A / all 5 | raw; local, gitignored |
| `results/benchmark_summary.csv` | 19 | provider×conc latency medians/p95, success, throughput, browser_minutes | — | A / all 5 | committed |
| `results/benchmark_concurrency.csv` | 15 | success, slowdown, throughput, disconnects | — | A | committed |
| `results/benchmark_fingerprint.csv` | 5 | webdriver, UA, WebGL, tz, screen | — | A | committed |
| `results/benchmark_network.csv` | 5 | connect split, cdp_rtt, TTFB, egress IP/ASN | — | A | committed |
| `results/scaling.csv` | 15 | conc, success, reg_ms, throughput, cpu/ram peak | — | A / local, steel | committed |
| `results/evaluation_matrix.{md,csv}` | 5 | ranked score, weighted metrics, rank stability | — | A | committed |
| `results/full_matrix.csv` | 70 | all raw matrix inputs | — | A | committed |
| `results/harness_faults.csv` | 25 | fault taxonomy (our-side vs provider) | — | A | committed |
| `data/server/<day>/telemetry.jsonl` | 13 days | subject, events [m/d/u/w/k/p] | 13–25 Nov | B / all | raw; local/private (IPs) |
| `logs/workload_b.jsonl` (+ `.vm`) | — | burst/action events, ms, provider, mode | 14–25 Nov | B | local |
| `results/classifier/windows_test1.csv` | 872 | model, subject, group, label, day, score, flagged | 22 Nov | B | committed |
| `results/classifier/windows_test2.csv` | 700 | same | 23 Nov | B | committed |
| `results/classifier/{daily_tracking,adaptive,humanizer_v3,test_results,benchmark,training}.md` | — | derived tables | 22–25 Nov | B | committed |
| `results/detection/subject_days.csv` | 62 | day, subject, rule firings F*/N*/B*, flagged | 13–25 Nov | B / all | committed |
| `results/detection/{cohort_summary,subject_summary,fingerprints}.csv`, `detection.md`, `tls_fingerprints.md` | — | derived | — | B | committed |
