#!/usr/bin/env bash
# Prepare the one step that only the owner can do: let GitHub run the evals on the owner's Claude plan.
# It works from any folder.
#
#   scripts/setup-evals.sh             explain, ask, do it, then prove that it works
#   scripts/setup-evals.sh --dry-run   only show what it would do
#
# Claude Code creates this token after you approve it in the browser. This script does the rest.
# The token is typed into a hidden prompt. It is never saved to a file or put in a command line.
set -euo pipefail

REPO="${REPO:-aymanaboghonim/agent-groundwork}"
ENVIRONMENT="evals"
SECRET="CLAUDE_CODE_OAUTH_TOKEN"
BRANCH="main"

say() { printf '%s\n' "$*"; }
stop() { printf 'STOPPED: %s\n' "$*" >&2; exit 1; }

say "This lets GitHub run the evals of $REPO on your Claude plan:"
say "  1. Create the environment '$ENVIRONMENT', open to the branch '$BRANCH' only."
say "  2. Start 'claude setup-token'. Approve in the browser. If it does not open, open the link that you see."
say "  3. Test the token with one very short question, then save it as the secret '$SECRET' in that environment."
say "The token is a key to your Claude plan for one year. It uses your plan's limit, not an API key."
if [ "${1:-}" = "--dry-run" ]; then say "Dry run: nothing was changed."; exit 0; fi
[ $# -eq 0 ] || stop "unknown option $1"

command -v gh >/dev/null 2>&1 || stop "gh is not installed: https://cli.github.com"
command -v claude >/dev/null 2>&1 || stop "Claude Code is not installed: https://code.claude.com/docs/en/setup"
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

say "2. Claude Code starts now. If the browser does not open, open the link that it shows. Approve there, then copy the token that it shows (it starts with sk-ant-oat)."
claude setup-token || stop "claude setup-token did not finish"
token=""
# A long token can be copied as two lines, so read until nothing more comes.
read -r -s -p "   Paste the token here (it stays hidden), then press Enter: " token || true
while more=""; read -r -s -t 1 more || [ -n "$more" ]; do token="$token$more"; done
say ""
token="$(printf '%s' "$token" | tr -d '[:space:]')"
case "$token" in sk-ant-oat*) ;; *) stop "this is not the token of claude setup-token (it should start with sk-ant-oat)";; esac

# Other keys would be used before this token, so the test runs without them.
(cd "${TMPDIR:-/tmp}" && env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN="$token" \
  claude -p "Reply with the word ok." --model haiku </dev/null >/dev/null 2>&1) ||
  stop "Claude did not accept the token. Copy all of it, without spaces, and start again"

printf '%s' "$token" | gh secret set "$SECRET" --repo "$REPO" --env "$ENVIRONMENT"
unset token
[ -n "$(gh api "repos/$REPO/environments/$ENVIRONMENT/secrets" --jq ".secrets[] | select(.name == \"$SECRET\") | .name")" ] ||
  stop "the secret was not saved"
# The token is still on the screen from step 2. Clear the screen, so that nobody copies it by mistake.
[ ! -t 1 ] || printf '\033[H\033[2J\033[3J'
say "3. Done: the token was tested and saved, and the screen was cleared. The token ends in one year."
