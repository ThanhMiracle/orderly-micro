#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
repo=${IMAGE_REPOSITORY:-orderly}
tag=${IMAGE_TAG:-local}
action=${1:?Expected build, test, push or load}
case "$action" in
    build|test|push)
        service=${2:?Specify one service, e.g. auth}
        if [[ $action == build && $service == all ]]; then
            # Explicit local integration setup only.
            contexts=(orderly-*/Dockerfile)
        elif [[ $service =~ ^[a-z]+$ && -f orderly-$service/Dockerfile ]]; then
            contexts=("orderly-$service/Dockerfile")
        else
            echo "Unknown service: $service" >&2
            exit 2
        fi ;;
    load) contexts=(orderly-*/Dockerfile) ;;
    *) echo "Unknown action: $action" >&2; exit 2 ;;
esac
images=()
for file in "${contexts[@]}"; do
    context=${file%/Dockerfile}
    image="$repo/${context#orderly-}:$tag"
    images+=("$image")
    case "$action" in
        build) docker build --tag "$image" "$context" ;;
        test)
            run=(docker run --rm --network none "$image")
            if [[ $service == web ]]; then
                "${run[@]}" sh -ec 'nginx -t && test -s /usr/share/nginx/html/index.html'
            else
                "${run[@]}" python -m pip --no-cache-dir check
                if [[ $service == worker ]]; then
                    "${run[@]}" python -c 'import main; assert callable(main.run)'
                else
                    "${run[@]}" python -c 'import main; assert "/health" in main.build().openapi()["paths"]'
                fi
            fi ;;
        push) docker push "$image" ;;
    esac
done

if [[ $action == load ]]; then
    # Import only the node platform. Multi-platform indexes may reference layers
    # that Docker Desktop did not download, which breaks kind load --all-platforms.
    cluster=${2:?Specify the kind cluster}
    platform=$(docker version --format '{{.Server.Os}}/{{.Server.Arch}}')
    nodes=$(kind get nodes --name "$cluster")
    [[ -n $nodes ]]
    for node in $nodes; do
        docker image save --platform "$platform" "${images[@]}" |
            docker exec -i "$node" ctr -n k8s.io images import --local -
    done
fi
