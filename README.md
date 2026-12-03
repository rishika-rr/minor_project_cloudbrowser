# Cloud Browsers for Automated Social-Media Agents

**Performance, reliability and bot-detection resistance of commercial cloud browsers.**
B.Tech minor project, Department of CSE, Punjab Engineering College (Deemed to be University), Chandigarh.
Group 51, session 26271, guided by Dr. Manish Kumar.

- **Report (PDF):** [report/main.pdf](report/main.pdf)
- **Demo video (3:53):** [youtu.be/sgCxiePJ0_o](https://youtu.be/sgCxiePJ0_o)
- **All results and corrections:** [FINDINGS.md](FINDINGS.md)

## What this project does

Cloud browsers rent out real Chromium instances that a script controls over the Chrome DevTools Protocol (CDP).
Combined with an LLM that writes posts, they make it cheap to run many convincing social-media accounts. We asked two
questions on a private, self-hosted Mastodon server:

1. How do four cloud browsers (**Browserless, Steel, Browserbase, Hyperbrowser**) compare with a local Chromium
   control for running many accounts?
2. Can LLM-driven agents, whose mouse and keyboard input is sampled from real volunteers, get past a layered bot
   detector, and what still gives them away?

Three kinds of account used the same site: real volunteers, deliberately simple scripted bots, and LLM-driven agents.
Every account was judged by the same 13 frozen detection rules and the same frozen behaviour classifier.

![An LLM-driven agent composing a post on the Mastodon testbed](report/figures/demo_composing.png)

## Key results

| Research question | Answer |
|---|---|
| **RQ1** Cloud browsers vs local | Cloud sign-up takes **35–42 s** against **3.3 s** locally, consistent with CDP round trips of ~0.3 s. Speed does not separate the providers (p = 0.45); reliability under free-tier limits does (Steel 28/28, Hyperbrowser 14/26). Browserbase and Browserless tie at the top of the evaluation matrix. |
| **RQ2** Can the agents evade detection? | Yes for behaviour: a classifier that never saw them flagged only **0.5–3.7%** of their windows, below the 5% human false-alarm budget. But the provider's fingerprint and datacentre IP still exposed **9 of 10**. |
| **RQ3** What still separates them? | Retrained once on samples of the agents, the classifier flagged **~99%** of their windows on later evenings, even after maximal humanization. The giveaways: peak pointer speed, step-length variety, pre-click motion, path turning, jerk and sampling interval. |
| **RQ4** Does TLS (JA4) expose them? | No. Cloud browsers share real Chrome's cipher fingerprint; JA4 separates browser builds, not bots. |

![Frozen vs retrained classifier across four evenings](report/figures/fig_classifier_nights.png)

Only the sampling interval (~16 ms, set by headless Chromium's ~60 Hz frames) is a hard browser limit; the other
gaps come from our open-loop input generator and could narrow with a better one. The lesson for defenders: a
behaviour detector that has never seen an attack is cheap to defeat, so combine network, transport and account-graph
signals with a behaviour model retrained on observed attacks.

## How it works

| Part | What it does |
|---|---|
| **Testbed** | Mastodon v4.7.5 in Docker on an Azure VM, behind Caddy, with Mailpit catching confirmation e-mail |
| **Provider adapter** | `providers.py` hides each provider behind `open_browser` / `close_browser`, so every comparison runs identical code |
| **Workload A** | One plain sign-up script through all five browsers at 1, 2 and 4 sessions at once, timed phase by phase (286 attempts) |
| **Workload B** | 20 agents (2 scripted + 2 LLM-driven per browser) active for four evenings, 22–25 Nov 2026 |
| **Humanizer** | Fitts'-law timed, minimum-jerk mouse paths, per-key typing and trackpad-style scrolling, sampled from volunteer statistics |
| **Detection** | 13 rules in browser, network and behaviour layers, plus a classifier on 45-second windows of input timing, all frozen before testing |

## Repository layout

| Path | What |
|---|---|
| `providers.py` | Provider adapters: the only provider-specific code |
| `harness.py`, `check_providers.py` | Shared helpers; connectivity check |
| `benchmark_register.py`, `analyze_benchmark.py` | **Workload A**: registration benchmark and evaluation matrix |
| `register_cohort.py`, `workload_b.py` | **Workload B**: agent registration; scripted and LLM-driven agents |
| `humanize.py`, `fit_profile.py`, `content.py` | Human-like input, its volunteer-fitted profile, post text (Gemini API with a text-bank fallback) |
| `detect.py`, `fingerprint_report.py` | Frozen rule detector; per-provider fingerprint report |
| `classifier.py`, `daily_scores.py`, `test_summary.py`, `humanizer_analysis.py` | Behaviour classifier and its reports |
| `tls_fingerprint.py`, `parse_ja4.py`, `tls_report.py` | TLS JA4 capture and report |
| `fetch_signals.py`, `server/` | Pulling the server's exports; everything deployed to the VM (probe, recorder, collector) |
| `config/`, `models/`, `results/` | Settings, saved models, derived result tables (no raw data) |
| `report/` | LaTeX report, diagrams, figure script, demo-video scripts |

Not in the repository (private or large): `.env`, keys, account files, `state/`, `logs/`, `data/`, recordings and
videos. The scripts import each other, so keep them together at the top level.

## Setup

```
pip install -r requirements.txt
playwright install chromium
```

Create a `.env` with `MASTODON_URL`, `MAILPIT_URL=http://127.0.0.1:8025`, `BROWSERLESS_TOKEN`, `BROWSERBASE_TOKEN`,
`STEEL_TOKEN` and `HYPERBROWSER_TOKEN`. For LLM-written posts also set `GEMINI_BASE_URL` and `GEMINI_KEY`; without them
the agents use the built-in text bank.

Registration needs Mailpit reachable on port 8025, for example through an SSH tunnel to your server:

```
ssh -i <key.pem> -N -L 8025:127.0.0.1:8025 <user>@<your-server>
```

## Reproduce

```
# Workload A: registration benchmark
python check_providers.py
python benchmark_register.py                 # 5 browsers x 3 rounds x levels 1, 2, 4
python analyze_benchmark.py                  # -> results/evaluation_matrix.md

# Workload B: agents
python workload_b.py day --dry-run           # print today's schedule
python workload_b.py day --modes naive human
python fetch_signals.py                      # pull the server's exports

# Detection (needs data/server and the Iliou dataset in data/external/iliou)
python detect.py --since 2026-11-22
python classifier.py score --from 2026-11-25 --since "2026-11-25 19:25"
python classifier.py adaptive                # Test-1-only replication -> results/classifier/adaptive.md
python daily_scores.py                       # every evening, every saved model
python humanizer_analysis.py

# Report (figures need logs/ and data/; the PDF is already in the repo)
python report/figures/make_figures.py
cd report && latexmk -pdf main.tex
```

## Saved models

| Folder | Trained on | Out-of-sample for |
|---|---|---|
| `models/classifier_v1` | Calibration day (22 Nov, frozen before Test 1) | Tests 1–4 |
| `models/classifier_v2_adaptive` | Tests 1 **and** 2 (a missing end date let Test 2 in; kept as saved, see FINDINGS) | Tests 3–4 |
| `models/classifier_v2_test1only` | Test 1 only (corrected, post hoc replication) | Tests 2–4 |

## Ethics and data

All experiments ran on our own private Mastodon server with throw-away accounts; no public platform or real user
population was targeted, and confirmation e-mail never left the server. Four volunteers took part knowingly; the
recorder stores the timing and position of input, never which keys were pressed, and volunteers appear only as V1–V4.

External dataset: Iliou et al., "Detection of Advanced Web Bots by Combining Web Logs with Mouse Behavioural
Biometrics", *Digital Threats: Research and Practice*, 2021 (CC BY-NC-SA). Used for the baseline comparison and not
redistributed here.

## Team

| Member | Roll no. |
|---|---|
| Rishika Rai (lead) | 24106019 |
| Tejas Kaur | 24106056 |
| Payal Jindal | 24106064 |
| Owais Raza Khan | 24103007 |
| Saahas Sirohi | 22103003 |

Guide: Dr. Manish Kumar, Department of Computer Science and Engineering, PEC Chandigarh.
