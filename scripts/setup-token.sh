#!/usr/bin/env bash
# Prepare the one step that only the owner can do: create the settings token.
#
#   scripts/setup-token.sh             explain, ask, do it, then prove that it works
#   scripts/setup-token.sh --dry-run   only show what it would do
#
# GitHub creates these tokens in the browser only. This script does the rest with gh.
# The token is typed into a hidden prompt. It is never printed, saved to a file or put in a command line.
set -euo pipefail

REPO="${REPO:-aymanaboghonim/agent-groundwork}"
ENVIRONMENT="repo-settings"
SECRET="SETTINGS_TOKEN"
BRANCH="main"
DAYS=180
URL="https://github.com/settings/personal-access-tokens/new?name=groundwork-settings&description=Applies+config/repo-settings.json&expires_in=${DAYS}&administration=write&contents=write"

say() { printf '%s\n' "$*"; }
stop() { printf 'STOPPED: %s\n' "$*" >&2; exit 1; }

open_page() {  # on Windows (WSL) ask PowerShell first: it reports a failure
  if command -v powershell.exe >/dev/null 2>&1; then powershell.exe -NoProfile -Command "Start-Process '$1'"
  elif command -v wslview >/dev/null 2>&1; then wslview "$1"
  elif command -v open >/dev/null 2>&1; then open "$1"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$1"
  else say "   No program found that opens a browser."; return 1; fi
}

say "This will change $REPO:"
say "  1. Create the environment '$ENVIRONMENT', open to the branch '$BRANCH' only."
say "  2. Open GitHub in your browser, with the token form filled in. You choose the repo and press Generate."
say "  3. Save the token as the secret '$SECRET' in that environment, after testing it."
if [ "${1:-}" = "--dry-run" ]; then say "Dry run: nothing was changed."; say "$URL"; exit 0; fi
[ $# -eq 0 ] || stop "unknown option $1"

command -v gh >/dev/null 2>&1 || stop "gh is not installed: https://cli.github.com"
[ "$(gh api "repos/$REPO" --jq .permissions.admin 2>/dev/null)" = "true" ] || stop "gh is not signed in as an admin of $REPO"
answer=""
while [ -z "$answer" ]; do  # an empty line, such as one pasted with the command, is not an answer
  read -r -p "Go on? Type the word yes, then press Enter: " answer || stop "nothing was changed"
done
[ "$answer" = "yes" ] || stop "nothing was changed"

printf '%s' '{"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}' |
  gh api -X PUT "repos/$REPO/environments/$ENVIRONMENT" --input - --silent
policies="repos/$REPO/environments/$ENVIRONMENT/deployment-branch-policies"
if [ -z "$(gh api "$policies" --jq ".branch_policies[] | select(.name == \"$BRANCH\") | .name")" ]; then
  gh api -X POST "$policies" -f name="$BRANCH" -f type=branch --silent
fi
[ "$(gh api "$policies" --jq '[.branch_policies[].name] | join(",")')" = "$BRANCH" ] ||
  stop "the environment is open to more than '$BRANCH'"
say "1. Done: the environment is ready, for '$BRANCH' only."

say "2. The token is a key that lets the workflow on '$BRANCH' change the settings of $REPO for you."
say "   It has these permissions, already filled in, and no others:"
say "     Administration: read and write   changes the settings, such as the rules that protect '$BRANCH'"
say "     Contents: read and write         GitHub shows the merge settings only to a token that has it"
say "     Metadata: read                   GitHub adds it by itself"
say "   Open this link, if your browser does not open it now:"
say "   $URL"
open_page "$URL" || say "   The browser did not open. Use the link above."
say "   In the page: Repository access > Only select repositories > ${REPO#*/}. Then Generate token, and copy it."
read -r -s -p "   Paste the token here (it stays hidden), then press Enter: " token
say ""
case "$token" in github_pat_*) ;; *) stop "this is not a fine-grained token (it should start with github_pat_)";; esac

GH_TOKEN="$token" gh api "repos/$REPO/actions/permissions" --silent 2>/dev/null ||
  stop "the token cannot manage $REPO. Check the chosen repo and the Administration permission"
[ "$(GH_TOKEN="$token" gh api "repos/$REPO" --jq .delete_branch_on_merge)" != "null" ] ||
  stop "the token cannot read the merge settings. Check the Contents permission"
others="$(GH_TOKEN="$token" gh api 'user/repos?visibility=private&per_page=1' --jq length 2>/dev/null || echo unknown)"
case "$others" in
  0) ;;
  unknown) say "   Not checked: GitHub did not say whether this token opens other repos. Look at the page again.";;
  *) stop "the token also opens private repos. Delete it and choose only ${REPO#*/}";;
esac

printf '%s' "$token" | gh secret set "$SECRET" --repo "$REPO" --env "$ENVIRONMENT"
unset token
[ -n "$(gh api "repos/$REPO/environments/$ENVIRONMENT/secrets" --jq ".secrets[] | select(.name == \"$SECRET\") | .name")" ] ||
  stop "the secret was not saved"
say "3. Done: the token was tested and saved. It stops working in at most $DAYS days unless you chose another date."
