#!/usr/bin/env bash
# Save the names that must never become public: clients, private projects, people.
# It works from any folder.
#
#   scripts/setup-private-names.sh             ask for the names, save them, prove it
#   scripts/setup-private-names.sh --dry-run   only show what it would do
#
# The names go to a file on this computer that only you can read, and to a GitHub secret for CI.
# They are never printed, and never put in a command line or in the repo.
set -euo pipefail

REPO="${REPO:-aymanaboghonim/agent-groundwork}"
SECRET="PRIVATE_NAMES"
LIST="${XDG_CONFIG_HOME:-$HOME/.config}/agent-groundwork/private-names.txt"

say() { printf '%s\n' "$*"; }
stop() { printf 'STOPPED: %s\n' "$*" >&2; exit 1; }

say "This saves the names that must never appear in $REPO:"
say "  1. You type the names, one on each line. An empty line ends the list."
say "  2. They are added to $LIST, which only you can read."
say "  3. The full list is saved as the GitHub secret '$SECRET', so that CI can check every pull request."
say "Good to add: names of clients, private projects, private repos, and people. 'Blue Fox' also finds blue-fox."
if [ "${1:-}" = "--dry-run" ]; then say "Dry run: nothing was changed."; exit 0; fi
[ $# -eq 0 ] || stop "unknown option $1"

command -v gh >/dev/null 2>&1 || stop "gh is not installed: https://cli.github.com"
[ "$(gh api "repos/$REPO" --jq .permissions.admin 2>/dev/null)" = "true" ] || stop "gh is not signed in as an admin of $REPO"

names=()
have=0
[ -f "$LIST" ] && have=$(grep -cvE '^[[:space:]]*(#|$)' "$LIST" || true)
say "The list has $have names now."
while true; do
  read -r -p "Name ${#names[@]} typed. Next name, or Enter to finish: " name || break
  if [ -z "${name//[[:space:]]/}" ]; then
    [ $((${#names[@]} + have)) -gt 0 ] && break
    continue  # an empty line that came with the pasted command
  fi
  [ "${#name}" -ge 3 ] || { say "   Too short: it would match normal words. Not added."; continue; }
  names+=("$name")
done
[ $((${#names[@]} + have)) -gt 0 ] || stop "no names, nothing was changed"

umask 077
mkdir -p "$(dirname "$LIST")"
touch "$LIST"
chmod 600 "$LIST"
[ "${#names[@]}" -eq 0 ] || printf '%s\n' "${names[@]}" >> "$LIST"
sort -u -o "$LIST" "$LIST"
total=$(grep -cvE '^[[:space:]]*(#|$)' "$LIST")
say "2. Done: $total names in the file."

gh secret set "$SECRET" --repo "$REPO" < "$LIST"
[ -n "$(gh api "repos/$REPO/actions/secrets" --jq ".secrets[] | select(.name == \"$SECRET\") | .name")" ] ||
  stop "the secret was not saved"
say "3. Done: the secret is saved. To add a name later, run this again."
