#!/usr/bin/env bash
# Tries real connections between the pods and shows which ones get through.
# Run it before and after:  oc apply -k openshift/segmentation
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_login

try() { # from, to, port, whether the payment flow needs it
  oc exec "deployment/$1" -- true >/dev/null 2>&1 || fail "the $1 pod is not running. Run bash scripts/wake.sh"
  if oc exec "deployment/$1" -- timeout 4 bash -c "</dev/tcp/$2/$3" >/dev/null 2>&1; then
    result="open"
  else
    result="blocked"
  fi
  printf '%-14s to %-14s %-9s %s\n' "$1" "$2" "$result" "$4"
}

try frontend     payments-api 8080 "needed"
try payments-api authorizer   8080 "needed"
try payments-api database     5432 "needed"
try frontend     database     5432 "not needed"
try frontend     authorizer   8080 "not needed"
try authorizer   database     5432 "not needed"
