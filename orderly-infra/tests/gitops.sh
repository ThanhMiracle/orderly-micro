#!/usr/bin/env bash
# All refs, pins and approvals below are fixtures in a disposable Git repository.
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export REPO_URL="$tmp/remote"
git init -q --bare --initial-branch=master "$REPO_URL"
git init -q --initial-branch=master "$tmp/source"
mkdir -p "$tmp/source/orderly-infra"
cp -R orderly-infra/{helm,scripts} "$tmp/source/orderly-infra/"
cd "$tmp/source"
git config user.name CI
git config user.email ci@orderly.invalid
git add .
git commit -qm test
git remote add origin "$REPO_URL"
git push -q origin master
export SOURCE_SHA IMAGE_REPOSITORY PLAN_BASE PLAN_TREE TARGET BUILD_NUMBER
SOURCE_SHA=$(git rev-parse HEAD)
IMAGE_REPOSITORY=$(python3 -c 'import yaml; print(yaml.safe_load(open("orderly-infra/helm/orderly/values-deploy.yaml"))["image"]["repository"])')
mkdir dist
pin() {
    printf '%s-%s@sha256:%064d\n' "$SOURCE_SHA" "$BUILD_NUMBER" "$BUILD_NUMBER" > "dist/$1.pin"
}
prepare() {
    TARGET=$1
    BUILD_NUMBER=$2
    if [[ $1 == all ]]; then
        for app in auth cart inventory notifications orders payments products shipping web worker; do
            pin "$app"
        done
    elif [[ $1 != rollback && $1 != chart ]]; then
        pin "$1"
    fi
    python3 orderly-infra/scripts/release.py "$TARGET"
    PLAN_BASE=$(cat dist/base)
    PLAN_TREE=$(cat dist/tree)
}
approve() {
    APPROVED_BY=test-admin bash orderly-infra/scripts/promote.sh
    [[ $(git --git-dir="$REPO_URL" rev-parse 'gitops^{tree}') == "$PLAN_TREE" ]]
    git --git-dir="$REPO_URL" log -1 --format=%B gitops | grep -qx 'Approved-by: test-admin'
}
reject() {
    local previous
    previous=$(git --git-dir="$REPO_URL" show-ref --heads)
    if "$@" > "$tmp/negative.log" 2>&1; then
        echo "Unexpected success: $*" >&2
        exit 1
    fi
    [[ $(git --git-dir="$REPO_URL" show-ref --heads) == "$previous" ]]
}
# No branch creation before approval. A supplied identity here only simulates Jenkins.
prepare all 1
reject env -u APPROVED_BY bash orderly-infra/scripts/promote.sh
reject env APPROVED_BY=test-admin PLAN_TREE=invalid bash orderly-infra/scripts/promote.sh
approve
initial=$PLAN_TREE
prepare orders 2
reject env -u APPROVED_BY bash orderly-infra/scripts/promote.sh
approve
git --git-dir="$REPO_URL" diff --name-only gitops^ gitops | grep -qx values-ci.yaml
reject env APPROVED_BY=test-admin bash orderly-infra/scripts/promote.sh
prepare rollback 3
[[ $PLAN_TREE == "$initial" ]]
approve
# Drift on master invalidates the plan, including when the service itself did not change.
prepare web 4
echo '# chart update' >> orderly-infra/helm/orderly/values.yaml
git commit -qam update
git push -q origin master
reject env APPROVED_BY=test-admin bash orderly-infra/scripts/promote.sh
reject python3 orderly-infra/scripts/release.py web
SOURCE_SHA=$(git rev-parse HEAD)
prepare chart 5
approve
git --git-dir="$REPO_URL" diff --exit-code gitops^ gitops -- values-ci.yaml
prepare orders 6
echo 'broken digest' > dist/orders.pin
reject python3 orderly-infra/scripts/release.py orders
approve
helm template orderly orderly-infra/helm/orderly -n orderly > "$tmp/default.yaml"
python3 - dist/orderly.yaml "$tmp/default.yaml" "$IMAGE_REPOSITORY" "$SOURCE_SHA" <<'PY'
import sys
import yaml

for file in sys.argv[1:3]:
    docs = [d for d in yaml.safe_load_all(open(file)) if d]
    assert not any(d["metadata"]["name"] == "redis" for d in docs)
    assert {d["metadata"]["name"] for d in docs if d["kind"] == "StatefulSet"} == {"rabbitmq"}
    apps = {d["metadata"]["name"]: d["spec"]["template"]["spec"]
            for d in docs if d["kind"] == "Deployment"}
    assert len(apps) == 11
    clients = {"cart", "inventory", "orders", "products", "worker"}
    assert clients <= apps.keys()
    for name, pod in apps.items():
        env = {v["name"]: v for v in pod["containers"][0].get("env", [])}
        if name in clients:
            assert env["REDIS_HOST"]["value"] == "192.168.1.110"
            assert env["REDIS_PASSWORD"]["valueFrom"]["secretKeyRef"] == {
                "name": "orderly-redis", "key": "REDIS_PASSWORD"}
            assert "192.168.1.110:6379" in pod["initContainers"][0]["args"]
        else:
            assert not {"REDIS_HOST", "REDIS_PASSWORD"}.intersection(env)
        if file == sys.argv[1] and name != "localstack":
            assert pod["imagePullSecrets"] == [{"name": "harbor-pull"}]
            for c in pod["containers"] + pod.get("initContainers", []):
                if name == "orders":
                    assert c["image"] == f"{sys.argv[3]}/orders:{sys.argv[4]}-6@sha256:{6:064d}"
                else:
                    assert c["image"].endswith(f"-1@sha256:{1:064d}")
print("PASS approval boundary, drift, digest, rollback, chart, external Redis")
PY
