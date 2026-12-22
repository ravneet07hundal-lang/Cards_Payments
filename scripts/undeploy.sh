#!/usr/bin/env bash
# Removes everything this demo created, including the stored payments.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_login

printf 'This deletes the demo and its database from project %s. Type yes to go on: ' "$PROJECT"
read -r answer
[ "$answer" = "yes" ] || fail "nothing was deleted."

oc delete networkpolicy,route,service,deployment,buildconfig,imagestream,configmap,secret,persistentvolumeclaim \
  --selector "$APP_LABEL" --ignore-not-found
