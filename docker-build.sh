#!/bin/sh
set -e

# The CI publishes the image of the repository on every push to master. This script
# builds it locally; set MUSHEETFLOW_IMAGE to use another name.
IMAGE="${MUSHEETFLOW_IMAGE:-ghcr.io/karstack-overflow/musheetflow:latest}"
docker build --build-arg APP_BUILD="$(date -u +%d.%m.%Y) ($(git rev-parse --short HEAD))" -t "$IMAGE" .

# Push to github if argument "push" is provided
if [ "$1" = "push" ]; then
	docker push "$IMAGE"
fi
