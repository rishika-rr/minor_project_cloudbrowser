#!/usr/bin/env bash
# Run on the VM, inside ~/live (where docker-compose.yml is).
#
# 1. Creates the background accounts (NOT part of the experiment cohorts) with tootctl.
# 2. Creates an API token for each one via the Rails runner and saves them to
#    background_tokens.txt, which seed_background.py reads.
#
# Safe to re-run: existing accounts are skipped and existing tokens are reused.
set -u

ACCOUNTS=(bg_ava bg_ben bg_chloe bg_dev bg_elena)

for u in "${ACCOUNTS[@]}"; do
  echo "--- creating $u"
  # --confirmed skips email confirmation; --approve skips manual approval.
  docker compose run --rm -T web bin/tootctl accounts create "$u" \
    --email "$u@gmail.com" --confirmed --approve 2>&1 | grep -v -E 'INFO|dotenv' || true
done

# Ruby that finds (or creates) an OAuth app and one access token per account.
cat > make_tokens.rb <<'RUBY'
app = Doorkeeper::Application.find_by(name: 'bg-seeder') ||
      Doorkeeper::Application.create!(
        name: 'bg-seeder',
        redirect_uri: 'urn:ietf:wg:oauth:2.0:oob',
        scopes: 'read write follow'
      )

ENV.fetch('BG_ACCOUNTS').split(',').each do |name|
  account = Account.find_local(name)
  if account.nil? || account.user.nil?
    puts "SKIP #{name} (account not found)"
    next
  end
  token = Doorkeeper::AccessToken.find_by(application_id: app.id, resource_owner_id: account.user.id, revoked_at: nil) ||
          Doorkeeper::AccessToken.create!(
            application: app,
            resource_owner_id: account.user.id,
            scopes: 'read write follow',
            expires_in: nil
          )
  puts "TOKEN #{name} #{token.token}"
end
RUBY

echo "--- creating API tokens"
BG_LIST=$(IFS=,; echo "${ACCOUNTS[*]}")
docker compose run --rm -T \
  -e BG_ACCOUNTS="$BG_LIST" \
  -v "$(pwd)/make_tokens.rb:/tmp/make_tokens.rb:ro" \
  web bin/rails runner /tmp/make_tokens.rb 2>&1 | grep -E '^(TOKEN|SKIP) ' | tee background_tokens.txt

chmod 600 background_tokens.txt
echo
echo "Saved $(grep -c '^TOKEN ' background_tokens.txt) tokens to background_tokens.txt (keep this file private)."
