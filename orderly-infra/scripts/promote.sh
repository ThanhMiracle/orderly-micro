#!/usr/bin/env bash
# Run only after Jenkins input, with the stashed patch and a folder-scoped writer.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${APPROVED_BY:?Missing Jenkins approval}" "${PLAN_TREE:?}" "${PLAN_BASE:?}"
: "${SOURCE_SHA:?}" "${TARGET:?}" "${REPO_URL:?}" "${BUILD_NUMBER:?}"
[[ $APPROVED_BY != *$'\n'* && $APPROVED_BY != *$'\r'* ]]
patch="$PWD/dist/changes.patch"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git init -q "$work"
git -C "$work" remote add origin "$REPO_URL"
if [[ $PLAN_BASE != NEW ]]; then
    git -C "$work" fetch -q --depth=1 origin refs/heads/gitops
    git -C "$work" checkout -q --detach FETCH_HEAD
    [[ $(git -C "$work" rev-parse HEAD) == "$PLAN_BASE" ]] || {
        echo "Stale GitOps base. Request a fresh approval." >&2; exit 1
    }
fi
git -C "$work" apply --index --whitespace=nowarn "$patch"
[[ $(git -C "$work" write-tree) == "$PLAN_TREE" ]] || {
    echo "Approved tree mismatch" >&2; exit 1
}
git -C "$work" -c user.name=Jenkins -c user.email=jenkins@orderly.invalid commit -qm \
    "Deploy $TARGET from $SOURCE_SHA" -m "Approved-by: $APPROVED_BY
Jenkins-build: $BUILD_NUMBER
Approved-tree: $PLAN_TREE"
master=$(git -C "$work" ls-remote --exit-code origin refs/heads/master)
[[ ${master%%$'\t'*} == "$SOURCE_SHA" ]] || {
    echo "Master changed. Request a fresh approval." >&2; exit 1
}
# A new orphan commit cannot fast-forward an existing branch. Never retry or force.
git -C "$work" push origin HEAD:refs/heads/gitops
git -C "$work" rev-parse HEAD | tee dist/deployed-revision
