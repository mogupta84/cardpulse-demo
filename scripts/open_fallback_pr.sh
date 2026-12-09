#!/usr/bin/env bash
# Open a ready-made pull request from the step-5-fixed checkpoint, so step 6
# has a PR with green checks even if the live one is slow.
# Run it about 10 minutes before the demo, after preflight.
set -euo pipefail
cd "$(dirname "$0")/.."
branch="demo/merchant-spikes-$(date +%m%d-%H%M)"
git push -q origin "step-5-fixed:refs/heads/$branch"
gh pr create --base main --head "$branch" \
  --title "Merchant spend spikes for the fraud-risk team" \
  --body "$(cat <<'EOF'
## What this adds
A daily list of merchants whose card spending this week is at least 3 times their average for the previous 4 weeks, for the fraud-risk team (spec: docs/spec-merchant-spend-spikes.md).

## What the reviewer should know
- Duplicate transactions are removed on txn_id, and missing merchant category codes show as UNKNOWN (Priya's decisions from profiling).
- Refunds arrive from the card system as positive amounts. The first version added them to spending, which made two travel merchants with mass refunds look like spikes. The finance reconciliation test (AC3) caught it; refunds are now subtracted.
- All 24 tests pass, including net spend matching the finance control total within 0.01% on every day and currency.
- No card numbers or customer personal data in any output.

## Not in this change
Scheduling for 07:00 (separate change).
EOF
)"
