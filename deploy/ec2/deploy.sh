#!/usr/bin/env bash
# Deploy the whole app (docker-compose.yml + deploy/ec2/compose.prod.yml) to one Linux VM over SSH: Caddy for https,
# the app, the grader and its five executors, and LiveKit for video calls. Built for EC2 (Ubuntu, x86_64); any
# Ubuntu VM with a public IP works. The VM's one-time setup is in deploy/ec2/README.md.
#
#   deploy/ec2/deploy.sh       from your Mac, or from the GitHub workflow (.github/workflows/deploy-ec2.yml)
#
# What it does, every time (each step is quick when there is nothing to do):
#   1. Host setup: installs Docker (logs rotated), adds 4 GB of swap, if not already there.
#   2. Uploads this working tree (git's tracked and unignored files; never .env) to releases/<tag> on the VM.
#   3. Writes the VM's .env from your settings, with only what the production stack reads.
#   4. Builds the images on the VM, then switches to them and waits until every service is up and healthy. A
#      failed build leaves the running app alone.
#   5. Keeps the 3 newest releases and prunes old images and build cache.
#
# Settings come from the repo-root .env (the EC2 section of .env.example); the environment wins over it.
# Needs: ssh, tar, git; the VM must accept your key (EC2_SSH_KEY_FILE, or your ssh agent / ~/.ssh/config).
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ -f .env ]; then eval "$(python3 deploy/cloudrun/read_env.py .env)"; fi
HOST="${EC2_HOST:?Set EC2_HOST to the Elastic IP of the VM, or a name that resolves to it}"
SSH_USER="${EC2_USER:-ubuntu}"
APP_DOMAIN="${APP_DOMAIN:?Set APP_DOMAIN, e.g. app.example.com, pointed at the VM}"
LIVEKIT_DOMAIN="${LIVEKIT_DOMAIN:-lk.$APP_DOMAIN}"
TAG="$(date -u +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD)"

# The app is public: the defaults in .env.example are in this repo for anyone to read
case "${SEED_ADMIN_PASSWORD:-}" in "" | admin12345) echo "Set your own SEED_ADMIN_PASSWORD (.env, or the GitHub secret)" >&2; exit 1 ;; esac
case "${SEED_STUDENT_PASSWORD:-}" in "" | student123) echo "Set your own SEED_STUDENT_PASSWORD (.env, or the GitHub secret)" >&2; exit 1 ;; esac
case "${LIVEKIT_API_SECRET:-}" in "" | kibo-dev-secret-change-me-0123456789abcdef)
	echo "Set your own LIVEKIT_API_SECRET, 32+ characters (e.g. openssl rand -hex 24)" >&2; exit 1 ;; esac
[ "${#LIVEKIT_API_SECRET}" -ge 32 ] || { echo "LIVEKIT_API_SECRET must be at least 32 characters" >&2; exit 1; }

# One SSH connection, reused by every step below
WORK="$(mktemp -d)"
SSH=(ssh -o ControlMaster=auto -o "ControlPath=$WORK/cm" -o ControlPersist=120 -o StrictHostKeyChecking=accept-new
	-o ServerAliveInterval=30)
[ -n "${EC2_SSH_KEY_FILE:-}" ] && SSH+=(-i "$EC2_SSH_KEY_FILE")
SSH+=("$SSH_USER@$HOST")
cleanup() { "${SSH[@]}" -O exit >/dev/null 2>&1 || true; rm -rf "$WORK"; }
trap cleanup EXIT

echo "== Host setup ($SSH_USER@$HOST)"
"${SSH[@]}" bash -s <<'SETUP'
set -euo pipefail
if ! command -v docker >/dev/null; then
	echo "Installing Docker"
	# The "local" log driver rotates logs (100 MB per container), so a long-running VM's disk doesn't fill up
	sudo mkdir -p /etc/docker
	echo '{"log-driver": "local"}' | sudo tee /etc/docker/daemon.json >/dev/null
	curl -fsSL https://get.docker.com | sudo sh >/dev/null
fi
sudo systemctl enable --now docker >/dev/null 2>&1 # the stack comes back by itself after a reboot
# Swap, so a big simulation squeezes the rest instead of getting killed
if [ -z "$(swapon --show --noheadings)" ]; then
	echo "Adding 4 GB of swap"
	sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null && sudo swapon /swapfile
	grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
mkdir -p ~/learning-buddy/releases
SETUP

echo "== Upload, release $TAG"
# Tracked and unignored files only, as they are now in this working tree (deleted ones skipped). No .env, no .git.
git ls-files -z --cached --others --exclude-standard |
	while IFS= read -r -d '' f; do
		case "$f" in .claude/*) continue ;; esac
		[ -f "$f" ] && printf '%s\0' "$f"
	done >"$WORK/files"
COPYFILE_DISABLE=1 tar --null -T "$WORK/files" -czf - |
	"${SSH[@]}" "mkdir -p ~/learning-buddy/releases/$TAG && tar --warning=no-unknown-keyword -xzf - -C ~/learning-buddy/releases/$TAG"

echo "== Settings"
# Written to a file first, so a bad value stops here and the VM keeps its old .env. Single quotes: compose reads the
# value as is. Unset values are left out, so compose's defaults apply.
put() {
	local v="${!1:-}"
	[ -n "$v" ] || return 0
	case "$v" in *"'"* | *$'\n'*) echo "$1 can't contain a single quote or a newline" >&2; return 1 ;; esac
	printf "%s='%s'\n" "$1" "$v"
}
{
	echo "# Written by deploy/ec2/deploy.sh on every deploy: change the settings where it reads them, not here"
	for k in APP_DOMAIN LIVEKIT_DOMAIN LIVEKIT_NODE_IP LIVEKIT_API_KEY LIVEKIT_API_SECRET \
		LLM_MODEL LLM_API_KEY LLM_API_BASE LLM_TIMEOUT_S LLM_MAX_TOKENS_BUDDY LLM_MAX_TOKENS_WRITTEN \
		LLM_MAX_TOKENS_MEMORY LLM_MAX_TOKENS_PROFILE LLM_MAX_TOKENS_BELL APP_TZ BUDDY_LOOP \
		SEED_ADMIN_NAME SEED_ADMIN_EMAIL SEED_ADMIN_PASSWORD SEED_STUDENT_PASSWORD; do
		put "$k"
	done
} >"$WORK/env"
"${SSH[@]}" "umask 077 && cat >~/learning-buddy/.env.new && mv ~/learning-buddy/.env.new ~/learning-buddy/.env" <"$WORK/env"

echo "== Build and start (the first build takes a while: five executor images)"
"${SSH[@]}" bash -s -- "$TAG" <<'START'
set -euo pipefail
TAG="$1"
BASE="$HOME/learning-buddy"
cd "$BASE/releases/$TAG"

# LiveKit tells browsers to send call media to this address: the VM's public IP (the Elastic IP on EC2)
if ! grep -q '^LIVEKIT_NODE_IP=' "$BASE/.env"; then
	token="$(curl -sf -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' || true)"
	ip="$(curl -sf -H "X-aws-ec2-metadata-token: $token" http://169.254.169.254/latest/meta-data/public-ipv4 || true)"
	[ -n "$ip" ] || ip="$(curl -sf https://checkip.amazonaws.com | tr -d '[:space:]' || true)"
	[ -n "$ip" ] || { echo "Can't find the VM's public IP: set LIVEKIT_NODE_IP" >&2; exit 1; }
	echo "LIVEKIT_NODE_IP='$ip'" >>"$BASE/.env"
fi
echo "Call media goes to $(grep '^LIVEKIT_NODE_IP=' "$BASE/.env" | cut -d"'" -f2)"

compose() { sudo docker compose --env-file "$BASE/.env" -f docker-compose.yml -f deploy/ec2/compose.prod.yml "$@"; }
compose build
if ! compose up -d --remove-orphans --wait --wait-timeout 600; then
	compose ps -a
	compose logs --tail 60 api grader-api livekit caddy
	exit 1
fi
ln -sfn "$BASE/releases/$TAG" "$BASE/current"
compose ps --format 'table {{.Service}}\t{{.Status}}'

# Keep the 3 newest releases (current among them), and drop images and build cache no release uses
ls -1dt "$BASE"/releases/*/ | tail -n +4 | xargs -r rm -rf
sudo docker image prune -f >/dev/null
sudo docker builder prune -f --filter until=168h >/dev/null
START

echo "== Done: https://$APP_DOMAIN (calls: wss://$LIVEKIT_DOMAIN). Release $TAG"
