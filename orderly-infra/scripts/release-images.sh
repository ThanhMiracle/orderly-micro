#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${IMAGE_REPOSITORY:?}" "${IMAGE_TAG:?}" "${TARGET:?}"
action=${1:?}
if [[ $TARGET == all ]]; then
    services=$(python3 -c 'import yaml; print(" ".join(yaml.safe_load(open("orderly-infra/helm/orderly/values.yaml"))["apps"]))')
else
    services=$TARGET
fi
if [[ $action == push ]]; then
    export DOCKER_CONFIG
    DOCKER_CONFIG=$(mktemp -d)
    trap 'rm -rf -- "$DOCKER_CONFIG"' EXIT
    printf '%s' "$REGISTRY_TOKEN" | docker login "${IMAGE_REPOSITORY%%/*}" -u "$REGISTRY_USER" --password-stdin
fi
for service in $services; do
    case "$action" in
        build)
            bash orderly-infra/scripts/images.sh build "$service"
            bash orderly-infra/scripts/images.sh test "$service"
            ;;
        push)
            # Pin the registry manifest digest, not the local Docker image ID.
            bash orderly-infra/scripts/images.sh push "$service" | tee "dist/$service.push"
            digest=$(sed -nE 's/^.*digest: (sha256:[0-9a-f]{64}) .*$/\1/p' "dist/$service.push")
            [[ $digest =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "Missing digest for $service" >&2; exit 1; }
            printf '%s@%s\n' "$IMAGE_TAG" "$digest" > "dist/$service.pin"
            ;;
        *) exit 2 ;;
    esac
done
