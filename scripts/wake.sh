#!/usr/bin/env bash
# The Developer Sandbox scales everything to zero after 12 hours.
# This starts the demo again. Payments in the database are kept.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_login

oc scale deployment --selector "$APP_LABEL" --replicas=1
for deployment in database $SERVICES; do
  oc rollout status "deployment/$deployment" --timeout=300s
done
say "Awake: https://$(oc get route frontend -o jsonpath='{.spec.host}')"
