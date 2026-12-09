#!/usr/bin/env bash
# Create key pairs for the three demo users (Priya, the agent, CI) and write
# build/00_bootstrap.sql with the public keys filled in.
#
# Keys go to ~/.snowflake/keys/cardpulse (outside the repo). Existing keys are
# kept; delete a key file yourself if you want a new one.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KEY_DIR="${CARDPULSE_KEY_DIR:-$HOME/.snowflake/keys/cardpulse}"
mkdir -p "$KEY_DIR" "$ROOT/build"
chmod 700 "$KEY_DIR"

# Priya's key is protected by a passphrase that only the presenter types, so
# the agent's terminal cannot sign in as Priya even though the file is on disk.
if [[ ! -f "$KEY_DIR/priya.p8" ]]; then
  read -r -s -p "Choose a passphrase for Priya's key: " P1; echo
  read -r -s -p "Type it again: " P2; echo
  [[ "$P1" == "$P2" && -n "$P1" ]] || { echo "Passphrases differ or are empty"; exit 1; }
  openssl genrsa 2048 2>/dev/null | openssl pkcs8 -topk8 -v2 aes-256-cbc -passout "pass:$P1" -out "$KEY_DIR/priya.p8"
  openssl rsa -in "$KEY_DIR/priya.p8" -passin "pass:$P1" -pubout -out "$KEY_DIR/priya.pub" 2>/dev/null
  chmod 600 "$KEY_DIR/priya.p8"
  unset P1 P2
  echo "created passphrase-protected key for priya"
else
  echo "kept existing key for priya"
fi

# The agent and CI keys have no passphrase: they are the agent's and CI's own identities.
for who in agent ci; do
  if [[ ! -f "$KEY_DIR/$who.p8" ]]; then
    openssl genrsa 2048 2>/dev/null | openssl pkcs8 -topk8 -inform PEM -out "$KEY_DIR/$who.p8" -nocrypt
    openssl rsa -in "$KEY_DIR/$who.p8" -pubout -out "$KEY_DIR/$who.pub" 2>/dev/null
    chmod 600 "$KEY_DIR/$who.p8"
    echo "created key for $who"
  else
    echo "kept existing key for $who"
  fi
done

pub() { grep -v -- "-----" "$KEY_DIR/$1.pub" | tr -d '\n'; }

sed -e "s|{{AGENT_PUBLIC_KEY}}|$(pub agent)|" \
    -e "s|{{PRIYA_PUBLIC_KEY}}|$(pub priya)|" \
    -e "s|{{CI_PUBLIC_KEY}}|$(pub ci)|" \
    "$ROOT/sql/00_bootstrap.sql.template" > "$ROOT/build/00_bootstrap.sql"

echo
echo "Wrote build/00_bootstrap.sql. Paste it into a Snowsight worksheet and run all of it as ACCOUNTADMIN."
echo "For GitHub Actions, the CI private key is: $KEY_DIR/ci.p8"
