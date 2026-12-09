#!/usr/bin/env bash
# Jump to a demo checkpoint, keeping any live work in a git stash.
#   scripts/goto.sh step-4-built
# Checkpoints: main (start), step-2-profiled, step-3-spec, step-4-built, step-5-fixed, step-6-merged
set -euo pipefail
cd "$(dirname "$0")/.."
target="${1:?usage: scripts/goto.sh <checkpoint branch>}"
if [[ -n "$(git status --porcelain)" ]]; then
  git stash push --include-untracked -m "goto $target $(date +%H:%M)" >/dev/null
  echo "live work saved with git stash"
fi
git switch -q "$target"
echo "now on $target"
