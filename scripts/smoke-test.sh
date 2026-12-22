#!/usr/bin/env bash
# Sends real requests through the frontend and checks the answers.
#
#   bash scripts/smoke-test.sh                      tests http://localhost:8080
#   bash scripts/smoke-test.sh https://<your-route> tests the app on OpenShift
set -euo pipefail

BASE="${1:-http://localhost:8080}"
BASE="${BASE%/}"
passed=0

check() { # name, expected text, actual text
  case "$3" in
    *"$2"*) passed=$((passed + 1)); echo "ok    $1" ;;
    *) echo "FAIL  $1"; echo "      expected: $2"; echo "      got:      $3"; exit 1 ;;
  esac
}

pay() { # card token, amount, idempotency key
  curl -sS -X POST "$BASE/api/payments" -H 'Content-Type: application/json' \
    -H "Idempotency-Key: $3" \
    -d "{\"card_token\":\"$1\",\"amount\":\"$2\",\"currency\":\"USD\"}"
}

payment_id() { sed 's/.*"id":"\([^"]*\)".*/\1/'; }

run="smoke-$(date +%s)-$$"

check "web page loads"              "Asterion Pay"          "$(curl -sS "$BASE/")"
check "all tiers answer"            '"database":{"ok":true' "$(curl -sS "$BASE/api/status")"
check "good card is approved"       '"response_code":"00"'  "$(pay tok_visa 49.99 "$run-1")"
check "low funds is declined"       '"response_code":"51"'  "$(pay tok_low_funds 20 "$run-2")"
check "blocked card is declined"    '"response_code":"05"'  "$(pay tok_blocked 20 "$run-3")"
check "expired card is declined"    '"response_code":"54"'  "$(pay tok_expired 20 "$run-4")"
check "over the limit is declined"  '"response_code":"61"'  "$(pay tok_visa 999999 "$run-5")"
check "unknown card is refused"     "Unknown card token"    "$(pay 4111111111111111 20 "$run-6")"

first=$(pay tok_mastercard 10 "$run-7" | payment_id)
check "a retry is not charged twice" "$first"               "$(pay tok_mastercard 10 "$run-7")"
check "approved payment is captured" '"status":"CAPTURED"'  "$(curl -sS -X POST "$BASE/api/payments/$first/capture")"
check "second capture is refused"    "is captured, not approved" "$(curl -sS -X POST "$BASE/api/payments/$first/capture")"
check "captured payment is refunded" '"status":"REFUNDED"'  "$(curl -sS -X POST "$BASE/api/payments/$first/refund")"

list=$(curl -sS "$BASE/api/payments?limit=25")
case "$list" in
  *4111111111111111*|*5555555555554444*) echo "FAIL  a full card number came back"; exit 1 ;;
esac
check "only the last four digits are kept" '"card_last4":"1111"' "$list"

echo "All $passed checks passed on $BASE"
