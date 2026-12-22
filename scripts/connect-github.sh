#!/usr/bin/env bash
# Lets GitHub Actions deploy to your OpenShift project on every push to main.
#
# Creates a service account that can only edit this one project, and stores its
# token as a GitHub secret. The token is never printed. It lasts 30 days at most,
# the same as a sandbox trial. Run this again to renew it.
#
# Needs: oc (logged in) and gh (logged in), run inside your clone of the repository.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
require_login
command -v gh >/dev/null || fail "install the GitHub command line tool from https://cli.github.com"
gh repo view >/dev/null 2>&1 || fail "run 'gh auth login', and push this folder to GitHub first."

oc create serviceaccount github-deployer --dry-run=client -o yaml | oc apply -f -
oc create rolebinding github-deployer-edit --clusterrole=edit \
  --serviceaccount="$PROJECT:github-deployer" --dry-run=client -o yaml | oc apply -f -

oc create token github-deployer --duration=720h | gh secret set OPENSHIFT_TOKEN
gh variable set OPENSHIFT_SERVER --body "$(oc whoami --show-server)"
gh variable set OPENSHIFT_PROJECT --body "$PROJECT"

say "Done. The next push to main builds the images on GitHub and deploys them to $PROJECT."
