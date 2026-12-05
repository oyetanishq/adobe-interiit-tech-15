#!/usr/bin/env bash
# One-time setup so the GitHub workflow (.github/workflows/deploy-ec2.yml) can deploy. Run it from your Mac once
# deploy/ec2/deploy.sh works from there (the VM accepts your key). Run it again after changing .env.
#
#   deploy/ec2/setup-github.sh           settings from .env (EC2_*, APP_DOMAIN, passwords, LLM_*, LIVEKIT_*)
#
# What it does:
#   1. Makes an SSH key only the workflow uses and lets it log in to the VM (replacing the one an earlier run made).
#   2. Reads the VM's host key over that same login, so the workflow refuses an impostor at the VM's address.
#   3. Sets the GitHub repo's variables and secrets the workflow reads, with gh, from your .env.
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ -f .env ]; then eval "$(python3 deploy/cloudrun/read_env.py .env)"; fi
HOST="${EC2_HOST:?Set EC2_HOST in .env}"
SSH_USER="${EC2_USER:-ubuntu}"
APP_DOMAIN="${APP_DOMAIN:?Set APP_DOMAIN in .env}"
LIVEKIT_DOMAIN="${LIVEKIT_DOMAIN:-lk.$APP_DOMAIN}"
REPO="${GITHUB_REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
case "${SEED_ADMIN_PASSWORD:-}" in "" | admin12345) echo "Set your own SEED_ADMIN_PASSWORD in .env" >&2; exit 1 ;; esac
case "${SEED_STUDENT_PASSWORD:-}" in "" | student123) echo "Set your own SEED_STUDENT_PASSWORD in .env" >&2; exit 1 ;; esac
case "${LIVEKIT_API_SECRET:-}" in "" | kibo-dev-secret-change-me-0123456789abcdef)
	echo "Set your own LIVEKIT_API_SECRET in .env (e.g. openssl rand -hex 24)" >&2; exit 1 ;; esac

SSH=(ssh -o StrictHostKeyChecking=accept-new)
[ -n "${EC2_SSH_KEY_FILE:-}" ] && SSH+=(-i "$EC2_SSH_KEY_FILE")
SSH+=("$SSH_USER@$HOST")
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
LABEL="github-deploy-learning-buddy"

echo "== Deploy key for the workflow ($SSH_USER@$HOST)"
ssh-keygen -q -t ed25519 -N '' -C "$LABEL" -f "$WORK/key"
"${SSH[@]}" "mkdir -p ~/.ssh && chmod 700 ~/.ssh && touch ~/.ssh/authorized_keys &&
	{ grep -v ' $LABEL\$' ~/.ssh/authorized_keys || true; cat; } >~/.ssh/authorized_keys.new &&
	chmod 600 ~/.ssh/authorized_keys.new && mv ~/.ssh/authorized_keys.new ~/.ssh/authorized_keys" <"$WORK/key.pub"
# The host key as the VM itself reports it, in known_hosts form
HOST_KEY="$HOST $("${SSH[@]}" 'cut -d" " -f1,2 /etc/ssh/ssh_host_ed25519_key.pub')"

echo "== GitHub variables and secrets on $REPO (names only; empty values are skipped)"
set_var() {
	if [ -n "$2" ]; then gh variable set "$1" --repo "$REPO" --body "$2" && echo "  variable $1"; fi
}
set_secret() {
	if [ -n "$2" ]; then printf '%s' "$2" | gh secret set "$1" --repo "$REPO" && echo "  secret   $1"; fi
}
set_var EC2_HOST "$HOST"
set_var EC2_USER "$SSH_USER"
set_secret EC2_SSH_PRIVATE_KEY "$(cat "$WORK/key")"
set_secret EC2_KNOWN_HOSTS "$HOST_KEY"
set_var APP_DOMAIN "$APP_DOMAIN"
set_var LIVEKIT_DOMAIN "$LIVEKIT_DOMAIN"
set_var LIVEKIT_NODE_IP "${LIVEKIT_NODE_IP:-}"
set_var LIVEKIT_API_KEY "${LIVEKIT_API_KEY:-}"
set_secret LIVEKIT_API_SECRET "$LIVEKIT_API_SECRET"
set_var LLM_MODEL "${LLM_MODEL:-}"
set_var LLM_API_BASE "${LLM_API_BASE:-}"
set_var LLM_TIMEOUT_S "${LLM_TIMEOUT_S:-}"
for k in BUDDY WRITTEN MEMORY PROFILE BELL; do v="LLM_MAX_TOKENS_$k"; set_var "$v" "${!v:-}"; done
set_var APP_TZ "${APP_TZ:-}"
set_var BUDDY_LOOP "${BUDDY_LOOP:-}"
set_var SEED_ADMIN_NAME "${SEED_ADMIN_NAME:-}"
set_var SEED_ADMIN_EMAIL "${SEED_ADMIN_EMAIL:-}"
set_secret SEED_ADMIN_PASSWORD "$SEED_ADMIN_PASSWORD"
set_secret SEED_STUDENT_PASSWORD "$SEED_STUDENT_PASSWORD"
set_secret LLM_API_KEY "${LLM_API_KEY:-}"

echo "== Done. Deploy from GitHub: Actions → Deploy to EC2 → Run workflow."
