# Cloud Browsers for Automated Social-Media Agents

Comparative analysis of cloud browsers (Browserless, Steel, Browserbase, Hyperbrowser; local Chromium as control) on a
self-hosted Mastodon server: performance, reliability and bot-detection resistance. Minor project, Punjab Engineering
College, Group 51.

- **Report:** [report/main.pdf](report/main.pdf)
- **Results summary and corrections:** [FINDINGS.md](FINDINGS.md)

All experiments ran on our own private server with throw-away accounts and consenting volunteers (V1–V4).

## Layout

| Path | What |
|---|---|
| `providers.py` | Provider adapters: the only provider-specific code (`open_browser`, `close_browser`) |
| `harness.py`, `check_providers.py` | Shared helpers; connectivity check |
| `benchmark_register.py`, `analyze_benchmark.py` | **Workload A**: registration benchmark and evaluation matrix |
| `register_cohort.py`, `workload_b.py` | **Workload B**: cohort registration; scripted and LLM-driven agents |
| `humanize.py`, `fit_profile.py`, `content.py` | Humanized input, its volunteer-fitted profile, post text |
| `detect.py`, `fingerprint_report.py` | Frozen rule detector; provider fingerprint report |
| `classifier.py`, `daily_scores.py`, `test_summary.py`, `humanizer_analysis.py` | Behaviour classifier and its reports |
| `tls_fingerprint.py`, `parse_ja4.py`, `tls_report.py` | TLS JA4 capture and report |
| `fetch_signals.py`, `server/` | Pulling exports; everything deployed to the VM |
| `config/`, `models/`, `results/` | Settings, saved models, derived tables (no raw data) |
| `report/` | LaTeX report, diagrams, figure script, demo-video scripts |

Not in the repo (private or large): `.env`, keys, account files, `state/`, `logs/`, `data/`, recordings and videos.
The Python scripts import each other, so keep them together at the top level.

## Setup

```
pip install -r requirements.txt
playwright install chromium
```

`.env`: `MASTODON_URL`, `MAILPIT_URL=http://127.0.0.1:8025`, `BROWSERLESS_TOKEN`, `BROWSERBASE_TOKEN`, `STEEL_TOKEN`,
`HYPERBROWSER_TOKEN`; for LLM text also `GEMINI_BASE_URL` and `GEMINI_KEY` (Gemini API) (a text bank is used without them).

Mailpit tunnel (keep open during any registration):

```
ssh -i <key.pem> -N -L 8025:127.0.0.1:8025 -o ServerAliveInterval=30 azureuser@mastodon.centralindia.cloudapp.azure.com
```

## Reproduce

```
# Workload A
python check_providers.py
python benchmark_register.py                 # 5 providers x 3 rounds x levels 1, 2, 4
python analyze_benchmark.py                  # -> results/evaluation_matrix.md

# Workload B
python workload_b.py day --dry-run           # print today's schedule
python workload_b.py day --modes naive human
python fetch_signals.py                      # pull the server's exports

# Detection (needs data/server and data/external/iliou, which are not in the repo)
python detect.py --since 2026-11-22
python classifier.py score --from 2026-11-25 --since "2026-11-25 19:25"
python classifier.py adaptive                # Test-1-only replication -> results/classifier/adaptive.md
python daily_scores.py                       # every evening, all saved models
python humanizer_analysis.py

# Report (needs logs/ and data/ for the figures; the PDF alone does not)
python report/figures/make_figures.py
cd report && latexmk -pdf main.tex
```

## Saved models

| Folder | Trained on | Out-of-sample for |
|---|---|---|
| `models/classifier_v1` | calibration day (22 Nov, before Test 1) | Tests 1–4 |
| `models/classifier_v2_adaptive` | Tests 1 **and** 2 (kept as it was; see FINDINGS) | Tests 3–4 |
| `models/classifier_v2_test1only` | Test 1 only (corrected, post-hoc replication) | Tests 2–4 |

External dataset: Iliou et al., *Digital Threats* 2021 (CC BY-NC-SA), not redistributed here.
