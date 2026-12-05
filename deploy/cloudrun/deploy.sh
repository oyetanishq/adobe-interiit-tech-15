#!/usr/bin/env bash
# Build every image, push it to Artifact Registry and deploy service.yaml as one Cloud Run service. The app is then
# served at https://<service>-<project number>.<region>.run.app: the page and its /api share that address.
#
#   deploy/cloudrun/deploy.sh                 build on Cloud Build (works from a Mac), then deploy
#   BUILD=local deploy/cloudrun/deploy.sh     build here instead (amd64 Linux only), then deploy
#   BUILD=none TAG=20261201-171309 deploy/cloudrun/deploy.sh
#                                             no build: deploy the images of an earlier build (service.yaml changes)
#
# The usual way is the GitHub workflow (.github/workflows/deploy-cloudrun.yml, run by hand from the Actions tab),
# which runs this with BUILD=local on GitHub's machine. It sets DEPLOY_SETUP=0 and GCP_PROJECT_NUMBER, because its
# deployer account may deploy but not change the project (setup-github.sh did that once).
#
# Settings come from the repo-root .env (see the Cloud Run section of .env.example); the command line wins over it.
# Needs: gcloud, logged in (`gcloud auth login`). BUILD=local also needs Docker.
set -euo pipefail
cd "$(dirname "$0")/../.."
TAG_GIVEN="${TAG:-}"

# Read .env the way compose and the api do (quotes, inline comments), not as shell code; values already set on the
# command line win
if [ -f .env ]; then eval "$(python3 deploy/cloudrun/read_env.py .env)"; fi
PROJECT="${GCP_PROJECT:-}"
REGION="${GCP_REGION:-asia-south1}"
SERVICE="${CLOUD_RUN_SERVICE:-learning-buddy}"
BUILD="${BUILD:-cloud}"
[ -n "$PROJECT" ] || { echo "Set GCP_PROJECT (your project id) in .env" >&2; exit 1; }

LLM_MODEL="${LLM_MODEL:-}" LLM_API_KEY="${LLM_API_KEY:-}" LLM_API_BASE="${LLM_API_BASE:-}"
LLM_MAX_TOKENS_BUDDY="${LLM_MAX_TOKENS_BUDDY:-4000}" LLM_MAX_TOKENS_WRITTEN="${LLM_MAX_TOKENS_WRITTEN:-3000}"
LLM_MAX_TOKENS_MEMORY="${LLM_MAX_TOKENS_MEMORY:-6000}" LLM_MAX_TOKENS_PROFILE="${LLM_MAX_TOKENS_PROFILE:-2500}"
LLM_MAX_TOKENS_BELL="${LLM_MAX_TOKENS_BELL:-2000}"
# Study Together calls need a LiveKit server Cloud Run can't host (no UDP): a small VM (docs/community/circle-video-calls.md).
# Left empty, calls are off on the deployed app; sessions can still be scheduled.
LIVEKIT_URL="${LIVEKIT_URL:-}" LIVEKIT_PUBLIC_URL="${LIVEKIT_PUBLIC_URL:-}"
LIVEKIT_API_KEY="${LIVEKIT_API_KEY:-}" LIVEKIT_API_SECRET="${LIVEKIT_API_SECRET:-}"
SEED_ADMIN_NAME="${SEED_ADMIN_NAME:-Admin}"
SEED_ADMIN_EMAIL="${SEED_ADMIN_EMAIL:-admin@mycollege.edu}"
SEED_ADMIN_PASSWORD="${SEED_ADMIN_PASSWORD:-}" SEED_STUDENT_PASSWORD="${SEED_STUDENT_PASSWORD:-}"
# The app will be public: the passwords in .env.example are in this repo for anyone to read
case "$SEED_ADMIN_PASSWORD" in "" | admin12345) echo "Set your own SEED_ADMIN_PASSWORD (.env, or the GitHub secret)" >&2; exit 1 ;; esac
case "$SEED_STUDENT_PASSWORD" in "" | student123) echo "Set your own SEED_STUDENT_PASSWORD (.env, or the GitHub secret)" >&2; exit 1 ;; esac

AR_REPO=learning-buddy
REGISTRY="$REGION-docker.pkg.dev/$PROJECT/$AR_REPO"
TAG="${TAG:-$(date +%Y%m%d-%H%M%S)}"
SA_NAME="$SERVICE-run"
SERVICE_ACCOUNT="$SA_NAME@$PROJECT.iam.gserviceaccount.com"
PROJECT_NUMBER="${GCP_PROJECT_NUMBER:-$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')}"
# Known before the service exists: the api must list it (the websocket checks the page's Origin against it)
PUBLIC_URL="https://$SERVICE-$PROJECT_NUMBER.$REGION.run.app"

if [ "${DEPLOY_SETUP:-1}" != 0 ]; then
echo "== Setup (each step is skipped or harmless when already done)"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com --project "$PROJECT"
gcloud artifacts repositories describe "$AR_REPO" --location "$REGION" --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud artifacts repositories create "$AR_REPO" --repository-format docker --location "$REGION" --project "$PROJECT"
# The service runs as an account with no roles, so student code that reaches the metadata server gets a useless token
gcloud iam service-accounts describe "$SERVICE_ACCOUNT" --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud iam service-accounts create "$SA_NAME" --display-name "$SERVICE (no roles)" --project "$PROJECT"
fi

echo "== Build ($BUILD), tag $TAG"
if [ "$BUILD" = none ]; then
	# Only service.yaml or settings changed: deploy images already pushed under TAG
	[ -n "${TAG_GIVEN:-}" ] || { echo "BUILD=none needs TAG=<tag of an earlier build>" >&2; exit 1; }
	echo "Reusing the images tagged $TAG"
elif [ "$BUILD" = cloud ]; then
	# New projects run builds as the Compute Engine default account, which may lack the rights to push and log
	gcloud projects add-iam-policy-binding "$PROJECT" --condition None --quiet \
		--member "serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" \
		--role roles/cloudbuild.builds.builder >/dev/null
	gcloud builds submit . --project "$PROJECT" --region "$REGION" --config deploy/cloudrun/cloudbuild.yaml \
		--substitutions "_REGISTRY=$REGISTRY,_TAG=$TAG"
else
	gcloud auth configure-docker "$REGION-docker.pkg.dev" --quiet
	deploy/cloudrun/build.sh "$REGISTRY" "$TAG"
	for img in web api grader executor-cpp executor-python executor-dwsim executor-freecad executor-openfoam; do
		docker push "$REGISTRY/$img:$TAG"
	done
fi

echo "== Deploy"
export SERVICE SERVICE_ACCOUNT REGISTRY TAG PUBLIC_URL LLM_MODEL LLM_API_KEY LLM_API_BASE \
	LLM_MAX_TOKENS_BUDDY LLM_MAX_TOKENS_WRITTEN LLM_MAX_TOKENS_MEMORY LLM_MAX_TOKENS_PROFILE LLM_MAX_TOKENS_BELL \
	SEED_ADMIN_NAME SEED_ADMIN_EMAIL SEED_ADMIN_PASSWORD SEED_STUDENT_PASSWORD \
	LIVEKIT_URL LIVEKIT_PUBLIC_URL LIVEKIT_API_KEY LIVEKIT_API_SECRET
RENDERED="$(mktemp)"
trap 'rm -f "$RENDERED"' EXIT
python3 -c 'import os, string, sys; sys.stdout.write(string.Template(sys.stdin.read()).substitute(os.environ))' \
	<deploy/cloudrun/service.yaml >"$RENDERED"
gcloud run services replace "$RENDERED" --region "$REGION" --project "$PROJECT"
# Public: anyone can open the app (logins are still checked by the app)
gcloud run services add-iam-policy-binding "$SERVICE" --region "$REGION" --project "$PROJECT" \
	--member allUsers --role roles/run.invoker >/dev/null

# Use this address. Cloud Run also lists an older-style one, which the websocket's Origin check would refuse.
echo "== Done: $PUBLIC_URL"
