#!/usr/bin/env bash
# Step 5: what happens when someone (or something) gets refunds wrong.
#
# Builds the saved step-4-built version, where refunds are counted as spend,
# in a separate folder and in the checks user's own schema (CARDPULSE_DEV.CI),
# so the agent's live work in CARDPULSE_DEV.ANALYTICS is untouched.
# Run in tab B. It never uses Priya's login.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
unset PRIYA_KEY_PASSPHRASE CARDPULSE_AGENT_PAT
export SNOWFLAKE_ACCOUNT="$(grep '^SNOWFLAKE_ACCOUNT=' config/demo.env | cut -d= -f2-)"
keyfile="${CARDPULSE_KEY_DIR:-$HOME/.snowflake/keys/cardpulse}/ci.p8"
[ -r "$keyfile" ] || { echo "No CI key at $keyfile"; exit 1; }
export CARDPULSE_CI_PRIVATE_KEY="$(cat "$keyfile")"

echo "The one line that differs between the wrong and the right version:"
git diff --no-color -U0 step-4-built step-5-fixed -- dbt/models/staging/stg_transactions.sql | grep -E '^[-+] ' | grep -vE '^[-+][[:space:]]*--' | sed 's/^-/  wrong: /; s/^+/  right: /'
echo
wt="$ROOT/.demo_state/what-if-$(date +%H%M%S)"
git worktree prune
git worktree add -q --detach "$wt" step-4-built || exit 1
trap 'cd "$ROOT"; git worktree remove --force "$wt" 2>/dev/null' EXIT
echo "Building the wrong version and running all its tests..."
out=$(cd "$wt/dbt" && "$ROOT/.venv/bin/dbt" build --target ci --profiles-dir "$ROOT/dbt" 2>&1 | sed 's/\x1b\[[0-9;]*m//g')
result=$(grep -E "assert_net_spend_reconciles_with_finance" <<<"$out" | grep -E "FAIL|ERROR|PASS" | head -1 | sed -E 's/^[0-9:]+ +/  /')
done_line=$(grep -E "^[0-9:]+ +Done\." <<<"$out" | sed -E 's/^[0-9:]+ +/  /')
if [ -z "$result$done_line" ]; then
  echo "  The build did not run. Last lines from dbt:"
  tail -5 <<<"$out" | sed 's/^/    /'
  exit 1
fi
echo "$result"; echo "$done_line"
