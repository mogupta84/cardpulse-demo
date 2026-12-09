#!/usr/bin/env bash
# Priya's review checks for a pull request, run on her laptop (tab B).
#
# The same three checks the GitHub workflow runs (.github/workflows/ci.yml):
# guardrail tests, SQL lint, and dbt build plus all data tests as CARDPULSE_CI
# in CARDPULSE_DEV.CI. Used because GitHub Actions is not available on the
# presenter's account. Posts the result as a comment on the pull request.
#
#   scripts/review_checks.sh 7        # pull request number 7 (recommended)
#   scripts/review_checks.sh          # the newest open pull request
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
# The pull request's code (tests, dbt macros) runs below. Give it nothing but the
# CI login: no Priya passphrase, no agent token, only the account name.
unset PRIYA_KEY_PASSPHRASE CARDPULSE_AGENT_PAT
export SNOWFLAKE_ACCOUNT="$(grep '^SNOWFLAKE_ACCOUNT=' config/demo.env | cut -d= -f2-)"
keyfile="${CARDPULSE_KEY_DIR:-$HOME/.snowflake/keys/cardpulse}/ci.p8"
[ -r "$keyfile" ] || { echo "No CI key at $keyfile"; exit 1; }

pr="${1:-$(gh pr list --state open --limit 1 --json number -q '.[0].number')}"
[ -n "$pr" ] || { echo "No open pull request."; exit 1; }
title=$(gh pr view "$pr" --json title -q .title)
echo "Checking pull request #$pr: $title"

# Check the PR's code in a separate folder, so the shared working tree is untouched.
wt="$ROOT/.demo_state/review-pr-$pr-$(date +%H%M%S)"
git worktree prune
git fetch -q origin "pull/$pr/head" && git worktree add -q --detach "$wt" FETCH_HEAD || exit 1
trap 'cd "$ROOT"; git worktree remove --force "$wt" 2>/dev/null' EXIT
cd "$wt"

export CARDPULSE_CI_PRIVATE_KEY="$(cat "$keyfile")"
results=()
run() {
  local name=$1; shift
  printf '  %-34s ' "$name"
  if out=$("$@" 2>&1); then
    echo "PASS"; results+=("PASS  $name")
  else
    echo "FAIL"; results+=("FAIL  $name"); echo "$out" | tail -15 | sed 's/^/      /'
  fi
}
run "Guardrail tests"                "$ROOT/.venv/bin/python" -m pytest -q scripts/tests
run "SQL lint"                       "$ROOT/.venv/bin/sqlfluff" lint dbt/models
run "dbt build and all data tests"   bash -c "cd dbt && '$ROOT/.venv/bin/dbt' build --target ci --profiles-dir '$ROOT/dbt'"

summary=$(printf '%s\n' "${results[@]}")
body=$(printf 'Review checks run by Priya on %s (commit %s):\n\n```\n%s\n```\n' "$(date '+%d %b %Y %H:%M')" "$(git rev-parse --short HEAD)" "$summary")
gh pr comment "$pr" --body "$body" >/dev/null && echo "Result posted on pull request #$pr."
! grep -q '^FAIL' <<<"$summary"
