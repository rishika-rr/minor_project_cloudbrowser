#!/usr/bin/env bash
# Set up the Workload B agent runner on the VM (option b: runs every day without the laptop).
# Upload the project first (code + config/agents.json + .env + state/ for the agent accounts), then ON the VM:
#   cd ~/cbtestbed && bash server/deploy_runner.sh
# Local-provider agents run Chromium on the VM itself, ONE at a time (config: provider_concurrency.local = 1),
# at nice 10, so Mastodon keeps priority on the 2 vCPUs. Cloud agents only hold a CDP connection here.
set -euo pipefail
cd "$(dirname "$0")/.."
WINDOW_UTC_HOUR="${WINDOW_UTC_HOUR:-14}"     # 14:00 UTC = 19:30 IST start of the daily window
WINDOW_UTC_MIN="${WINDOW_UTC_MIN:-0}"
MODES="${MODES:-naive}"                      # MODES="naive human" once humanized mode is deployed

echo "== capacity check"
MEM_AVAIL=$(free -m | awk '/Mem:/{print $7}'); DISK_FREE=$(df -m / | awk 'NR==2{print $4}')
echo "mem_available=${MEM_AVAIL}MB disk_free=${DISK_FREE}MB"
[ "$MEM_AVAIL" -lt 1500 ] && { echo "ABORT: need 1.5 GB RAM free for one Chromium + runner"; exit 1; }
[ "$DISK_FREE" -lt 2000 ] && { echo "ABORT: need 2 GB disk for Chromium"; exit 1; }

echo "== python venv + packages"
sudo apt-get install -y python3-venv >/dev/null
python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt psutil
.venv/bin/python -m playwright install --with-deps chromium

echo "== sanity: config, agents, sessions"
test -f .env && test -f config/agents.json || { echo "ABORT: upload .env and config/agents.json"; exit 1; }
.venv/bin/python workload_b.py day --dry-run | head -3
# The VM is not on the laptop's network: Mailpit is reached directly, no tunnel needed.
grep -q "^MAILPIT_URL" .env || echo "MAILPIT_URL=http://127.0.0.1:8025" >> .env

echo "== cron: modes [$MODES], daily window at ${WINDOW_UTC_HOUR}:$(printf %02d "$WINDOW_UTC_MIN") UTC"
LINE="$WINDOW_UTC_MIN $WINDOW_UTC_HOUR * * * cd $PWD && nice -n 10 .venv/bin/python workload_b.py day --modes $MODES >> logs/workload_b_cron.log 2>&1"
# (`|| true`: on a fresh user crontab, `crontab -l` fails, which set -e/pipefail would turn into an empty crontab)
( { crontab -l 2>/dev/null || true; } | { grep -v "workload_b.py day" || true; } ; echo "$LINE" ) | crontab -
crontab -l | grep workload_b
echo "== done. Test one burst now:  .venv/bin/python workload_b.py burst --agent steel_naive"
