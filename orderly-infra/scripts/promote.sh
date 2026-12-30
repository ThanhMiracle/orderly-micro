#!/usr/bin/env bash
# Publish one immutable image tag. Only the chart job refreshes shared templates.
set -euo pipefail
cd "$(dirname "$0")/../.."
service=${1:?Specify one service or chart}
chart=orderly-infra/helm/orderly
scope=$chart
if [[ $service != chart ]]; then
    [[ $service =~ ^[a-z]+$ && -f orderly-$service/Dockerfile ]] || exit 2
    scope="orderly-$service"
fi
origin=$(git remote get-url origin)
source_sha=$(git rev-parse HEAD)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

# A concurrent job may advance gitops between fetch and push. Rebuild the
# release from its latest tree so a retry cannot roll back another service.
for attempt in 1 2 3 4 5; do
    work="$tmp/$attempt"
    git init -q "$work"
    git -C "$work" remote add origin "$origin"
    if git ls-remote --exit-code origin refs/heads/gitops >/dev/null; then
        git -C "$work" fetch -q --depth=1 origin refs/heads/gitops
        git -C "$work" checkout -q --detach FETCH_HEAD
        [[ -f $work/values-ci.yaml && -f $work/Chart.yaml ]] || {
            echo "Refusing to replace an unmanaged gitops branch." >&2
            exit 1
        }
    else
        status=$?
        [[ $status == 2 ]] || exit "$status"
    fi
    if [[ ! -f $work/Chart.yaml || $service == chart ]]; then
        # This is an isolated checkout. Keep the pinned tags and remove obsolete templates.
        git -C "$work" rm -qr --ignore-unmatch -- templates Chart.yaml values.yaml values-deploy.yaml
        git archive "$source_sha:$chart" | tar -x -C "$work"
    fi
    python3 orderly-infra/scripts/release.py "$work" "$service"
    git -C "$work" add -A
    if git -C "$work" diff --cached --quiet; then exit 0; fi
    git -C "$work" -c user.name=Jenkins -c user.email=jenkins@orderly.invalid \
        commit -qm "Deploy $service from $source_sha (${IMAGE_TAG:-chart})"

    # A newer commit to another service does not invalidate this build.
    git fetch -q --no-tags origin refs/heads/master
    if ! git diff --quiet "$source_sha" FETCH_HEAD -- "$scope"; then
        echo "$scope changed on master. Skipping this outdated build."
        exit 0
    fi
    if git -C "$work" push origin HEAD:refs/heads/gitops; then exit 0; fi
    sleep "$attempt"
done
echo "Could not update gitops after 5 attempts." >&2
exit 1
