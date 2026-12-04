#!/usr/bin/env bash
# Copy data/ (data/seed, what goes into the database; data/kb, the knowledge base and question bank) to the private
# bucket the GitHub workflow builds from. git doesn't carry data/, so run this again whenever either changes, before
# running the workflow.
# Files deleted locally are deleted from the bucket too, so the bucket always matches your data/.
#
#   deploy/cloudrun/upload-data.sh            settings from .env (GCP_PROJECT)
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ -f .env ]; then eval "$(python3 deploy/cloudrun/read_env.py .env)"; fi
PROJECT="${GCP_PROJECT:?Set GCP_PROJECT (your project id) in .env}"
BUCKET="${GCP_DATA_BUCKET:-$PROJECT-learning-buddy-data}"
[ -d data/seed ] && [ -d data/kb ] || { echo "data/seed and data/kb must exist here first" >&2; exit 1; }

gcloud storage rsync data "gs://$BUCKET/data" --recursive --delete-unmatched-destination-objects \
	--exclude '(^|.*/)\.DS_Store$' --project "$PROJECT"
echo "data/ is in gs://$BUCKET/data"
