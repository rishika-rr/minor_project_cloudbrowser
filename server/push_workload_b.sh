#!/usr/bin/env bash
# Deploy the 3-day Workload B run to the VM. Run FROM THE LAPTOP (home network: campus blocks SSH):
#   bash server/push_workload_b.sh            # deploy, log the new agents in, install the cron
#   bash server/push_workload_b.sh --dry-run  # only show what would be uploaded
#   MODES=naive bash server/push_workload_b.sh  # calibration evening: naive agents only (volunteers join by hand)
#   NOCRON=1 bash server/push_workload_b.sh      # deploy without touching the cron (e.g. to start a run by hand)
# Safe to re-run. It never overwrites the VM's saved sessions or memory for agents that already run there
# (the VM has been refreshing those since 13 Nov); only NEW agents' session files are uploaded.
set -euo pipefail
cd "$(dirname "$0")/.."
KEY="${VM_KEY:-RISHISVM_key.pem}"
HOST="${VM_HOST:-azureuser@mastodon.centralindia.cloudapp.azure.com}"
SSH=(ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=15 "$HOST")
DRY="${1:-}"
MODES="${MODES:-naive human}"

CODE="harness.py providers.py workload_b.py content.py humanize.py fit_profile.py config/human_profile.json requirements.txt config/workload_b.json config/agents.json config/personas.json server/probe/recorder.js server/probe/recorder.user.js"
echo "== 1. code + config: $CODE"
[ "$DRY" = "--dry-run" ] || tar -cz $CODE | "${SSH[@]}" "cd ~/cbtestbed && tar -xz && chmod 600 config/agents.json && sudo install -m 644 server/probe/recorder.js server/probe/recorder.user.js /var/www/cbprobe/"

echo "== 2. .env (proxy settings, provider tokens), merged: VM-only lines are kept"
if [ "$DRY" != "--dry-run" ]; then
  "${SSH[@]}" "cat ~/cbtestbed/.env" > .env.vm.tmp
  python - <<'EOF'
local = dict(l.split("=", 1) for l in open(".env", encoding="utf-8").read().splitlines() if "=" in l and not l.startswith("#"))
vm = [l for l in open(".env.vm.tmp", encoding="utf-8").read().splitlines()]
keys = set()
out = []
for l in vm:
    k = l.split("=", 1)[0] if "=" in l else None
    if k in local:
        out.append(f"{k}={local[k]}"); keys.add(k)          # laptop value wins (e.g. a new token)
    else:
        out.append(l)                                       # VM-only (e.g. MAILPIT_URL) stays
out += [f"{k}={v}" for k, v in local.items() if k not in keys]
open(".env.vm.tmp", "w", encoding="utf-8").write("\n".join(out) + "\n")
EOF
  "${SSH[@]}" "cat > ~/cbtestbed/.env && chmod 600 ~/cbtestbed/.env" < .env.vm.tmp
  rm -f .env.vm.tmp
fi

echo "== 3. session files for agents the VM does not have yet"
NEW=$(python -c "
import json; a=json.load(open('config/agents.json'))
print(' '.join(f'state/{v[\"username\"]}.json' for v in a.values()))")
MISSING=$("${SSH[@]}" "cd ~/cbtestbed && for f in $NEW; do [ -f \$f ] || echo \$f; done")
echo "   uploading: ${MISSING:-none}"
if [ -n "$MISSING" ] && [ "$DRY" != "--dry-run" ]; then tar -cz $MISSING | "${SSH[@]}" "cd ~/cbtestbed && tar -xz"; fi
[ "$DRY" = "--dry-run" ] && { echo "(dry run: nothing changed)"; exit 0; }

echo "== 4. packages (google-genai for Gemini via the proxy)"
"${SSH[@]}" "cd ~/cbtestbed && .venv/bin/pip install -q -r requirements.txt"

echo "== 5. log the new agents in, each through its own cloud browser"
NEWIDS=$(python -c "
import json; a=json.load(open('config/agents.json')); m='''$MISSING'''.split()
print(' '.join(k for k,v in a.items() if f'state/{v[\"username\"]}.json' in m))")
[ -n "$NEWIDS" ] && "${SSH[@]}" "cd ~/cbtestbed && nice -n 10 .venv/bin/python workload_b.py login --agent $NEWIDS 2>&1 | grep -E 'session_ok|session_lost|login|burst_error' | cut -c1-160"

echo "== 6. checks: proxy reachable from the VM, tonight's schedule"
"${SSH[@]}" "cd ~/cbtestbed && .venv/bin/python -c \"
from dotenv import load_dotenv; load_dotenv()
import content as C; print('llm provider:', C.llm_provider(), C.gemini_route(), C.llm_model('gemini'))\" && .venv/bin/python workload_b.py day --modes naive human --dry-run | head -1"

[ -n "${NOCRON:-}" ] && { echo "== 7. cron: skipped (NOCRON set)"; exit 0; }
echo "== 7. cron: modes [$MODES], 19:30 IST (14:00 UTC), 120-minute window"
"${SSH[@]}" 'cd ~/cbtestbed && ( { crontab -l 2>/dev/null || true; } | { grep -v "workload_b.py day" || true; }; echo "0 14 * * * cd $PWD && nice -n 10 .venv/bin/python workload_b.py day --modes '"$MODES"' >> logs/workload_b_cron.log 2>&1" ) | crontab - && crontab -l'
echo "== done. Day 1 starts at the next 19:30 IST."
