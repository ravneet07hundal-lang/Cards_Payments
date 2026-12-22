#!/usr/bin/env bash
# Builds the three Docker images and deploys the demo to your OpenShift project.
#
#   bash scripts/deploy.sh            OpenShift builds the images from your GitHub repository
#   bash scripts/deploy.sh --local    OpenShift builds the images from the files in this folder
#   bash scripts/deploy.sh --docker   Docker builds the images here and pushes them to OpenShift
#
# Safe to run again at any time. Payments already in the database are kept.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

MODE="${1:---github}"
case "$MODE" in
  --github | --local | --docker) ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac

require_login
say "Project: $PROJECT"

# 1. Which repository and branch ------------------------------------------------
GIT_URL="${GIT_URL:-$(git remote get-url origin 2>/dev/null || true)}"
GIT_URL="$(printf '%s' "$GIT_URL" | sed -e 's#^git@github.com:#https://github.com/#')"
GIT_REF="${GIT_REF:-$(git symbolic-ref --short HEAD 2>/dev/null || echo main)}"

if [ "$MODE" = "--github" ]; then
  [ -n "$GIT_URL" ] || fail "this folder has no GitHub remote yet. Push it to GitHub first, or run bash scripts/deploy.sh --local"
  GIT_TERMINAL_PROMPT=0 git -c credential.helper= ls-remote --exit-code --heads "$GIT_URL" "$GIT_REF" >/dev/null 2>&1 ||
    fail "OpenShift would not be able to read branch '$GIT_REF' of $GIT_URL. Push the branch and make the repository public, or run bash scripts/deploy.sh --local"
fi
GIT_URL="${GIT_URL:-https://github.com/example/cards-payment-microservices.git}"

# 2. Database password: random, created once, never stored in Git ---------------
if ! oc get secret database-credentials >/dev/null 2>&1; then
  password="$(head -c 96 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c1-24)"
  oc create secret generic database-credentials \
    --from-literal=database=payments \
    --from-literal=username=payments \
    --from-literal=password="$password"
  oc label secret database-credentials "$APP_LABEL"
fi

# 3. Images ---------------------------------------------------------------------
say "Preparing the image builds"
oc kustomize openshift/images |
  sed -e "s#GIT_URL#$GIT_URL#" -e "s#GIT_REF#$GIT_REF#" |
  oc apply -f -

if [ "$MODE" = "--docker" ]; then
  bash scripts/push-images.sh
else
  say "Building the images in OpenShift. The first build takes a few minutes."
  builds=""
  for service in $SERVICES; do
    if [ "$MODE" = "--local" ]; then
      oc start-build "$service" --from-dir=. --wait >/dev/null 2>&1 &
    else
      oc start-build "$service" --wait >/dev/null 2>&1 &
    fi
    builds="$builds $service:$!"
  done
  failed=""
  for build in $builds; do
    if wait "${build##*:}"; then
      echo "  built ${build%%:*}"
    else
      echo "  FAILED ${build%%:*}"
      failed="$failed ${build%%:*}"
    fi
  done
  for service in $failed; do
    say "Last lines of the $service build:"
    oc logs "buildconfig/$service" --tail=25 || true
  done
  [ -z "$failed" ] || fail "these images did not build:$failed"
fi

# 4. The application --------------------------------------------------------------
say "Deploying the application"
oc apply -k openshift/app
for service in $SERVICES; do
  # Adds the GitHub link to each circle in the Topology view.
  oc annotate deployment "$service" --overwrite \
    "app.openshift.io/vcs-uri=$GIT_URL" "app.openshift.io/vcs-ref=$GIT_REF" >/dev/null
done
for deployment in database $SERVICES; do
  oc rollout status "deployment/$deployment" --timeout=300s
done

say "Ready"
echo "  Demo page:  https://$(oc get route frontend -o jsonpath='{.spec.host}')"
echo "  Topology:   $(oc whoami --show-console)/topology/ns/$PROJECT?view=graph"
