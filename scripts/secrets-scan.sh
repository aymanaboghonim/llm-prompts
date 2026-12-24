#!/usr/bin/env bash
# Scan the whole git history for secrets with gitleaks.
# The version and its checksum are pinned in config/gates.json.
set -euo pipefail
cd "$(dirname "$0")/.."

read -r VERSION SHA256 < <(python3 -c '
import json
tool = json.load(open("config/gates.json"))["gitleaks"]
print(tool["version"], tool["sha256"])')

CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/agent-groundwork/gitleaks-$VERSION"
if [ ! -x "$CACHE/gitleaks" ]; then
  if [ "$(uname -sm)" != "Linux x86_64" ]; then
    echo "The pinned gitleaks build is for Linux x86_64 only." >&2
    exit 1
  fi
  TMP=$(mktemp -d)
  trap 'rm -rf "$TMP"' EXIT
  curl --fail --silent --show-error --location --max-time 120 --output "$TMP/gitleaks.tar.gz" \
    "https://github.com/gitleaks/gitleaks/releases/download/v$VERSION/gitleaks_${VERSION}_linux_x64.tar.gz"
  echo "$SHA256  $TMP/gitleaks.tar.gz" | sha256sum --check --quiet
  mkdir -p "$CACHE"
  tar -xzf "$TMP/gitleaks.tar.gz" -C "$CACHE" gitleaks
fi

"$CACHE/gitleaks" git --no-banner --redact --timeout 120 .
