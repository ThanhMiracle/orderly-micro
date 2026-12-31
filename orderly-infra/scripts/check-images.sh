#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
# Compare the whole topic to its base. Integration and release builds test the full suite.
base=
case "${CI_BRANCH:?}" in
    feature/*) base=origin/develop ;;
    hotfix/*) base=origin/master ;;
    develop|release/*) ;;
    *) exit 2 ;;
esac
if [[ -n $base ]]; then
    base=$(git merge-base HEAD "$base")
    if ! git diff --quiet "$base" HEAD -- orderly-infra Jenkinsfile; then base=; fi
fi
for file in orderly-*/Dockerfile; do
    path=${file%/Dockerfile}
    if [[ -n $base ]] && git diff --quiet "$base" HEAD -- "$path"; then continue; fi
    bash orderly-infra/scripts/images.sh build "${path#orderly-}"
    bash orderly-infra/scripts/images.sh test "${path#orderly-}"
done
