#!/usr/bin/env bash
# Daily export of server-side detection signals (run on the VM by cron, after the activity window).
#   Mastodon DB  -> accounts, login_activities, session_activations, statuses, favourites, follows (CSV)
#   CrowdSec     -> alerts and decisions (JSON)
# Output: /var/lib/cbtestbed/exports/<YYYY-MM-DD>/   (pulled to the laptop with fetch_signals.py)
# Read-only: SELECT queries and cscli list commands only.
set -euo pipefail
DB_CONTAINER="${DB_CONTAINER:-live-db-1}"
DB_USER="${DB_USER:-postgres}"
DB_NAME="${DB_NAME:-postgres}"   # live-web-1 has DB_NAME=postgres
SINCE="${SINCE:-3 days}"
OUT="/var/lib/cbtestbed/exports/$(date -u +%F)"
mkdir -p "$OUT"

q() {  # q <name> <sql>
  docker exec -i "$DB_CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1 -q \
    -c "\\copy ($2) TO STDOUT WITH CSV HEADER" > "$OUT/$1.csv"
}

q accounts "SELECT a.id AS account_id, a.username, u.id AS user_id, u.created_at, u.sign_up_ip
            FROM accounts a JOIN users u ON u.account_id = a.id WHERE a.domain IS NULL"
q login_activities "SELECT l.user_id, a.username, l.authentication_method, l.success, l.failure_reason,
                           l.ip, l.user_agent, l.created_at
                    FROM login_activities l JOIN users u ON u.id = l.user_id JOIN accounts a ON a.id = u.account_id
                    WHERE l.created_at > now() - interval '$SINCE'"
q session_activations "SELECT s.user_id, a.username, s.ip, s.user_agent, s.created_at, s.updated_at
                       FROM session_activations s JOIN users u ON u.id = s.user_id JOIN accounts a ON a.id = u.account_id
                       WHERE s.updated_at > now() - interval '$SINCE'"
q statuses "SELECT s.id, a.username, s.created_at, s.in_reply_to_id IS NOT NULL AS is_reply, s.text
            FROM statuses s JOIN accounts a ON a.id = s.account_id
            WHERE a.domain IS NULL AND s.created_at > now() - interval '$SINCE'"
q favourites "SELECT a.username, f.created_at FROM favourites f JOIN accounts a ON a.id = f.account_id
              WHERE f.created_at > now() - interval '$SINCE'"
q follows "SELECT a.username, t.username AS target, f.created_at FROM follows f
           JOIN accounts a ON a.id = f.account_id JOIN accounts t ON t.id = f.target_account_id
           WHERE f.created_at > now() - interval '$SINCE'"

if command -v cscli >/dev/null; then
  cscli alerts list -o json --since 72h > "$OUT/crowdsec_alerts.json" 2>/dev/null || echo "[]" > "$OUT/crowdsec_alerts.json"
  cscli decisions list -o json > "$OUT/crowdsec_decisions.json" 2>/dev/null || echo "[]" > "$OUT/crowdsec_decisions.json"
fi
cp /var/lib/cbtestbed/probe.jsonl "$OUT/" 2>/dev/null || true
cp /var/lib/cbtestbed/telemetry.jsonl "$OUT/" 2>/dev/null || true
echo "exported to $OUT: $(ls "$OUT" | tr '\n' ' ')"
