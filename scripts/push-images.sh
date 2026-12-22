#!/usr/bin/env bash
# Builds the three images with Docker (or Podman) on this machine and pushes them to
# the registry inside your OpenShift cluster. Each push rolls out new pods.
# Run bash scripts/deploy.sh --docker the first time: it also creates the rest.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_login

if command -v docker >/dev/null; then TOOL=docker
elif command -v podman >/dev/null; then TOOL=podman
else fail "install Docker or Podman, or run bash scripts/deploy.sh --local to build inside OpenShift."
fi

# OpenShift tells us the public address of its registry on the ImageStream.
address="$(oc get imagestream frontend -o jsonpath='{.status.publicDockerImageRepository}')"
[ -n "$address" ] || fail "this cluster does not expose its image registry. Run bash scripts/deploy.sh --local instead."
REGISTRY="${address%%/*}"

say "Logging in to $REGISTRY"
# The registry checks the token only, so any user name works.
oc whoami --show-token | $TOOL login "$REGISTRY" --username openshift --password-stdin

for service in $SERVICES; do
  image="$REGISTRY/$PROJECT/$service:latest"
  say "Building and pushing $service"
  # The sandbox runs on Intel/AMD servers. Without --platform, a Mac with Apple
  # silicon builds an image that fails there with "exec format error".
  $TOOL build --platform linux/amd64 --tag "$image" "services/$service"
  $TOOL push "$image"
done
