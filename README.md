# Cloud Browser Evaluation on a Mastodon Testbed

Compares cloud browser providers (Browserless, Steel, Browserbase, Hyperbrowser; local Chromium as control)
on a self-hosted Mastodon server, and produces a ranked Browser Evaluation Matrix.

## Layout

| Path | What |
|---|---|
| `providers.py` | Provider adapters: the only provider-specific code (`open_browser`, `close_browser`) |
| `harness.py` | Shared helpers, humanization layer, Workload B session runner |
| `check_providers.py` | Connectivity check, a few seconds per provider |
| `benchmark_register.py` | **Workload A**: plain-script registration benchmark |
| `analyze_benchmark.py` | Workload A tables + ranked matrix -> `results/` |
| `register_cohort.py` | Registers the persona accounts (humanized) |
| `analyze.py` | Workload B session metrics -> `results/` |
| `config/` | `personas.json`, `accounts.json` (passwords!), `integration.json` |
| `server/` | One-off scripts run on the VM (background accounts, seeding) |
| `logs/` | Raw append-only data: `benchmark.jsonl` (A), `events.jsonl` (B). Never edit. |
| `state/`, `memory/`, `shots/`, `results/` | Saved sessions, persona memory, screenshots, derived tables |

The Python scripts import each other, so keep them together at the top level.

## Setup

```
pip install -r requirements.txt
playwright install chromium
```

`.env`: `MASTODON_URL`, `MAILPIT_URL=http://127.0.0.1:8025`, `BROWSERLESS_TOKEN`, `BROWSERBASE_TOKEN`,
`STEEL_TOKEN`, `HYPERBROWSER_TOKEN`.

Mailpit tunnel (keep open during any registration):

```
ssh -i <path>\RISHISVM_key.pem -N -L 8025:127.0.0.1:8025 -o ServerAliveInterval=30 azureuser@mastodon.centralindia.cloudapp.azure.com
```

## Workload A: registration benchmark

```
python check_providers.py
python benchmark_register.py --providers local --levels 1 --rounds 1 --no-probe   # smoke test
python benchmark_register.py                                                     # full: 5 providers x 3 rounds x levels 1,2,4
python analyze_benchmark.py                                                      # -> results/evaluation_matrix.md
```

## Workload B: humanized 10-day activity

```
python register_cohort.py --cohort local --headed
python harness.py run --cohort local
python analyze.py
```
