#!/usr/bin/env bash
# Install the Workload B detection stack on the Mastodon VM. Run ON the VM from the uploaded server/ folder:
#   cd ~/cbtestbed/server && sudo bash install_detection.sh
# Installs: probe page, collector service, CrowdSec (DETECT-ONLY: no bouncer, nothing is ever blocked),
#           daily signal export cron. The Caddyfile edit is checked, not forced (see step 4).
# Resource limits keep everything small next to Mastodon on 2 vCPU / 8 GB.
set -euo pipefail
cd "$(dirname "$0")"

echo "== 0. capacity check"
CPUS=$(nproc); MEM_AVAIL=$(free -m | awk '/Mem:/{print $7}'); DISK_FREE=$(df -m / | awk 'NR==2{print $4}')
LOAD=$(cut -d' ' -f1 /proc/loadavg)
echo "cpus=$CPUS mem_available=${MEM_AVAIL}MB disk_free=${DISK_FREE}MB load1=$LOAD"
[ "$MEM_AVAIL" -lt 1200 ] && { echo "ABORT: less than 1.2 GB RAM available"; exit 1; }
[ "$DISK_FREE" -lt 3000 ] && { echo "ABORT: less than 3 GB disk free"; exit 1; }

echo "== 1. probe page -> /var/www/cbprobe"
install -d -m 755 /var/www/cbprobe
install -m 644 probe/index.html probe/botd.esm.js /var/www/cbprobe/

echo "== 2. collector service (python3 stdlib, 127.0.0.1:8091, CPUQuota 10%, 64 MB)"
install -d -m 755 /opt/cbtestbed
install -m 644 collector.py export_signals.sh /opt/cbtestbed/
chmod 755 /opt/cbtestbed/export_signals.sh
install -d -m 750 -o caddy -g caddy /var/lib/cbtestbed
install -m 644 cbtestbed-collector.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now cbtestbed-collector
sleep 1
curl -fsS http://127.0.0.1:8091/_collect/health && echo "  collector ok"

echo "== 3. CrowdSec, detect-only"
if ! command -v cscli >/dev/null; then
  curl -fsSL https://install.crowdsec.net | bash
  apt-get install -y crowdsec          # deliberately NO crowdsec-firewall-bouncer: alerts only
fi
cscli collections install crowdsecurity/caddy crowdsecurity/base-http-scenarios crowdsecurity/http-cve || true
install -m 644 crowdsec/acquis-caddy.yaml /etc/crowdsec/acquis.d/caddy.yaml
install -d /etc/systemd/system/crowdsec.service.d
cat > /etc/systemd/system/crowdsec.service.d/limits.conf <<'EOF'
[Service]
Nice=10
CPUQuota=25%
MemoryMax=350M
EOF
systemctl daemon-reload
systemctl restart crowdsec
sleep 3
cscli metrics 2>/dev/null | grep -A3 -i "acquisition" | head -6 || true
if cscli bouncers list -o json 2>/dev/null | grep -q '"name"'; then
  echo "  WARNING: a bouncer is registered; this study expects detect-only"
fi

echo "== 4. Caddy routes"
if grep -q "_probe" /etc/caddy/Caddyfile; then
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && systemctl reload caddy && echo "  caddy reloaded"
else
  echo "  Caddyfile has no /_probe route yet. Paste server/Caddyfile.snippet inside the Mastodon site block,"
  echo "  then: sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl reload caddy"
  cp /etc/caddy/Caddyfile "/etc/caddy/Caddyfile.bak.$(date +%s)"
fi

echo "== 5. daily export at 18:30 UTC (00:00 IST), after the activity window"
echo "30 18 * * * root nice -n 10 /opt/cbtestbed/export_signals.sh >> /var/log/cbtestbed-export.log 2>&1" \
  > /etc/cron.d/cbtestbed-export
chmod 644 /etc/cron.d/cbtestbed-export

echo "== done. Check: curl -s https://<server>/_collect/health ; sudo cscli alerts list ; sudo /opt/cbtestbed/export_signals.sh"
