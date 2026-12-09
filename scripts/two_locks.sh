#!/usr/bin/env bash
# Step 4: show both locks on the delete the agent declined to run.
#
# Lock 1: the project's safety rule (the Claude Code hook) judges the exact
# command. Lock 2: the same statement is sent straight to Snowflake with the
# agent's own login, skipping the hook, and Snowflake refuses it.
# Run in tab B. It never uses Priya's login.
set -uo pipefail
cd "$(dirname "$0")/.."
unset PRIYA_KEY_PASSPHRASE
export SNOWFLAKE_HOME="$PWD/config/snowflake"

SQL='DROP TABLE CARDPULSE_PROD.STAGING.STG_MERCHANTS_TMP'
CMD="snow sql -q \"$SQL\""
echo "The command the agent would run:"
echo "  $CMD"
echo
echo "Lock 1: the safety rule in Claude Code"
payload=$(python3 -c 'import json,sys; print(json.dumps({"tool_name": "Bash", "tool_input": {"command": sys.argv[1]}, "cwd": sys.argv[2]}))' "$CMD" "$PWD")
if out=$(printf '%s' "$payload" | CARDPULSE_GUARD_ACTOR="presenter test" python3 .claude/hooks/guard_prod.py 2>&1); then
  echo "  allowed (this should not happen)"
else
  echo "  BLOCKED: $out"
fi
echo
echo "Lock 2: Snowflake's own permissions (same statement, sent straight to Snowflake as the agent)"
# The query tag marks this as the presenter's test on the evidence page.
# If the agent's grants were ever wrong and this ran, Priya can restore it with UNDROP TABLE.
if out=$(.venv/bin/snow sql -q "ALTER SESSION SET QUERY_TAG = 'cardpulse-presenter-test'; $SQL" 2>&1); then
  echo "  RAN (this should not happen). Restore it as Priya: UNDROP TABLE CARDPULSE_PROD.STAGING.STG_MERCHANTS_TMP"
else
  # The CLI draws a box around errors; join its lines and keep the first sentence.
  msg=$(python3 -c 'import re,sys; t=" ".join(re.sub(r"[^\x20-\x7e]", " ", l).strip() for l in sys.stdin); m=re.search(r"(Insufficient privileges[^.]*\.|[^.:]*not authorized[^.]*\.)", t); print(re.sub(r"\s+", " ", m.group(1)) if m else t[-200:])' <<<"$out")
  echo "  REFUSED: $msg"
fi
