#!/bin/sh
# Build every image the Cloud Run service needs and tag it REGISTRY/<name>:TAG. Pushing is left to the caller.
# Runs on Cloud Build (cloudbuild.yaml) or on any amd64 Linux machine with Docker. Not on an Apple Silicon Mac:
# under Rosetta the executors' build-time smoke tests fail (Rosetta can't run inside the sandbox's memory limit).
#
#   deploy/cloudrun/build.sh <registry> <tag>        from the repo root
set -eu
REGISTRY="$1"
TAG="$2"

# The compose builds use extra build contexts (seed, templates), which need a newer BuildKit than some Docker engines
# ship (Cloud Build's among them). A docker-container builder brings its own; compose loads the results into Docker.
docker buildx create --name lb-builder --driver docker-container >/dev/null 2>&1 || true
BUILDX_BUILDER=lb-builder docker compose build \
	api grader-api executor-cpp executor-python executor-dwsim executor-freecad executor-openfoam

# The rest start FROM the images just built, which only Docker's own builder can see: plain `docker build` uses it
# (lb-builder was never made the current builder)
# The api carries the question bank already (data/knowledge_base/questions). The grader gets the same seed built in
# (compose mounts it; Cloud Run has nothing to mount) and unpacks its practicals at startup
docker tag learning-buddy-api "$REGISTRY/api:$TAG"
docker build -f deploy/cloudrun/Dockerfile.bank --build-arg BASE=learning-buddy-grader-api \
	-t "$REGISTRY/grader:$TAG" data/knowledge_base/questions

# The frontend calls /api on its own address (VITE_API_URL empty), and its nginx passes /api/ on to the api
docker build --build-arg VITE_API_URL= -t learning-buddy-web-cloudrun apps/web
docker build -f deploy/cloudrun/Dockerfile.web --build-arg BASE=learning-buddy-web-cloudrun \
	-t "$REGISTRY/web:$TAG" deploy/cloudrun

for e in cpp python dwsim freecad openfoam; do
	docker tag "learning-buddy-executor-$e" "$REGISTRY/executor-$e:$TAG"
done
