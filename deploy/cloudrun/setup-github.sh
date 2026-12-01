#!/usr/bin/env bash
# One-time setup so the GitHub workflow (.github/workflows/deploy-cloudrun.yml) can build and deploy. Run it from
# your Mac, logged in to gcloud as a project owner and to gh. Safe to run again: each step skips what already exists.
#
#   deploy/cloudrun/setup-github.sh           settings from .env (GCP_PROJECT, passwords, LLM_*)
#
# What it does:
#   1. A private bucket holding data/ (git doesn't carry it), filled by upload-data.sh.
#   2. Artifact Registry keeps only the 3 newest builds of each image, so old images stop costing storage.
#   3. A deployer service account that can only deploy this Cloud Run service, push images and read the bucket.
#   4. Workload Identity Federation: GitHub runs of this repo, and no other, may act as the deployer. No key file.
#   5. The GitHub repo's variables and secrets the workflow reads, set with gh from your .env.
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ -f .env ]; then eval "$(python3 deploy/cloudrun/read_env.py .env)"; fi
PROJECT="${GCP_PROJECT:?Set GCP_PROJECT (your project id) in .env}"
REGION="${GCP_REGION:-asia-south1}"
SERVICE="${CLOUD_RUN_SERVICE:-learning-buddy}"
REPO="${GITHUB_REPO:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}"
case "${SEED_ADMIN_PASSWORD:-}" in "" | admin12345) echo "Set your own SEED_ADMIN_PASSWORD in .env" >&2; exit 1 ;; esac
case "${SEED_STUDENT_PASSWORD:-}" in "" | student123) echo "Set your own SEED_STUDENT_PASSWORD in .env" >&2; exit 1 ;; esac

PROJECT_NUMBER="$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')"
BUCKET="$PROJECT-learning-buddy-data"
AR_REPO=learning-buddy
RUNTIME_SA="$SERVICE-run@$PROJECT.iam.gserviceaccount.com"
DEPLOYER_NAME=github-deployer
DEPLOYER="$DEPLOYER_NAME@$PROJECT.iam.gserviceaccount.com"
POOL=github
PROVIDER=github
WIF_PROVIDER="projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/providers/$PROVIDER"
echo "Project $PROJECT ($PROJECT_NUMBER), region $REGION, GitHub repo $REPO"

echo "== APIs"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com storage.googleapis.com iam.googleapis.com \
	iamcredentials.googleapis.com sts.googleapis.com --project "$PROJECT"

echo "== Data bucket gs://$BUCKET (private)"
gcloud storage buckets describe "gs://$BUCKET" --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud storage buckets create "gs://$BUCKET" --project "$PROJECT" --location "$REGION" \
		--uniform-bucket-level-access --public-access-prevention
GCP_DATA_BUCKET="$BUCKET" deploy/cloudrun/upload-data.sh

echo "== Artifact Registry: keep the 3 newest builds of each image"
gcloud artifacts repositories describe "$AR_REPO" --location "$REGION" --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud artifacts repositories create "$AR_REPO" --repository-format docker --location "$REGION" --project "$PROJECT"
POLICY="$(mktemp)"
trap 'rm -f "$POLICY"' EXIT
# Keep wins over Delete: anything older than a day goes, except each image's 3 newest versions
cat >"$POLICY" <<'JSON'
[
  {"name": "delete-old", "action": {"type": "Delete"}, "condition": {"tagState": "any", "olderThan": "1d"}},
  {"name": "keep-newest-3", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 3}}
]
JSON
gcloud artifacts repositories set-cleanup-policies "$AR_REPO" --location "$REGION" --project "$PROJECT" \
	--policy "$POLICY" --no-dry-run >/dev/null

echo "== Service accounts"
# The service itself runs with no roles (see service.yaml)
gcloud iam service-accounts describe "$RUNTIME_SA" --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud iam service-accounts create "$SERVICE-run" --display-name "$SERVICE (no roles)" --project "$PROJECT"
gcloud iam service-accounts describe "$DEPLOYER" --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud iam service-accounts create "$DEPLOYER_NAME" --display-name "GitHub workflow: deploy $SERVICE" --project "$PROJECT"
member="serviceAccount:$DEPLOYER"
gcloud projects add-iam-policy-binding "$PROJECT" --member "$member" --role roles/run.admin \
	--condition None --quiet >/dev/null
gcloud artifacts repositories add-iam-policy-binding "$AR_REPO" --location "$REGION" --project "$PROJECT" \
	--member "$member" --role roles/artifactregistry.writer >/dev/null
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" --project "$PROJECT" \
	--member "$member" --role roles/iam.serviceAccountUser >/dev/null # deploy a service that runs as RUNTIME_SA
gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" --project "$PROJECT" \
	--member "$member" --role roles/storage.objectViewer >/dev/null

echo "== Workload Identity: only $REPO's workflows may act as the deployer"
gcloud iam workload-identity-pools describe "$POOL" --location global --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud iam workload-identity-pools create "$POOL" --location global --project "$PROJECT" \
		--display-name "GitHub Actions"
gcloud iam workload-identity-pools providers describe "$PROVIDER" --workload-identity-pool "$POOL" \
	--location global --project "$PROJECT" >/dev/null 2>&1 ||
	gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" --workload-identity-pool "$POOL" \
		--location global --project "$PROJECT" --display-name "GitHub" \
		--issuer-uri https://token.actions.githubusercontent.com \
		--attribute-mapping google.subject=assertion.sub,attribute.repository=assertion.repository \
		--attribute-condition "assertion.repository == '$REPO'"
gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER" --project "$PROJECT" \
	--role roles/iam.workloadIdentityUser \
	--member "principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository/$REPO" \
	>/dev/null

echo "== GitHub variables and secrets on $REPO (names only; empty values are skipped)"
set_var() {
	if [ -n "$2" ]; then gh variable set "$1" --repo "$REPO" --body "$2" && echo "  variable $1"; fi
}
set_secret() {
	if [ -n "$2" ]; then printf '%s' "$2" | gh secret set "$1" --repo "$REPO" && echo "  secret   $1"; fi
}
set_var GCP_PROJECT "$PROJECT"
set_var GCP_PROJECT_NUMBER "$PROJECT_NUMBER"
set_var GCP_REGION "$REGION"
set_var CLOUD_RUN_SERVICE "$SERVICE"
set_var GCP_DATA_BUCKET "$BUCKET"
set_var GCP_WIF_PROVIDER "$WIF_PROVIDER"
set_var GCP_DEPLOYER_SA "$DEPLOYER"
set_var APP_TODAY "${APP_TODAY:-}"
set_var LLM_MODEL "${LLM_MODEL:-}"
set_var LLM_API_BASE "${LLM_API_BASE:-}"
for k in BUDDY WRITTEN MEMORY PROFILE BELL; do v="LLM_MAX_TOKENS_$k"; set_var "$v" "${!v:-}"; done
set_var SEED_ADMIN_NAME "${SEED_ADMIN_NAME:-}"
set_var SEED_ADMIN_EMAIL "${SEED_ADMIN_EMAIL:-}"
set_secret SEED_ADMIN_PASSWORD "$SEED_ADMIN_PASSWORD"
set_secret SEED_STUDENT_PASSWORD "$SEED_STUDENT_PASSWORD"
set_secret LLM_API_KEY "${LLM_API_KEY:-}"

echo "== Done. Deploy from GitHub: Actions → Deploy to Cloud Run → Run workflow."
echo "   After changing .env, run this again to update GitHub; after changing data/, run upload-data.sh."
