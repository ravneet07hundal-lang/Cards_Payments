# Shared by the other scripts. Not meant to be run on its own.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

SERVICES="authorizer payments-api frontend"
APP_LABEL="app.kubernetes.io/part-of=cards-payment"

say() { printf '\n%s\n' "$*"; }
fail() { printf '\nStopped: %s\n' "$*" >&2; exit 1; }

require_login() {
  command -v oc >/dev/null || fail "the OpenShift command line tool 'oc' is not installed. In the OpenShift console, open the ? menu, then Command line tools."
  oc whoami >/dev/null 2>&1 || fail "you are not logged in. In the OpenShift console, open your name, then Copy login command, and paste it here."
  PROJECT="$(oc project -q)"
}
