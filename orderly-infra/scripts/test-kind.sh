#!/usr/bin/env bash
# Test against disposable resources only. Never connect to the deployment database.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
cluster="orderly-ci-$(basename "$tmp" | tr -dc '[:alnum:]' | tr '[:upper:]' '[:lower:]')"
export KUBECONFIG="$tmp/config"
cleanup() {
    status=$?
    set +e
    if [[ $status != 0 && -s $KUBECONFIG ]]; then
        kubectl -n orderly get pods,pvc
        kubectl -n orderly get events --field-selector type=Warning | tail -25
    fi
    if [[ -n ${forward_pid:-} ]]; then kill "$forward_pid" 2>/dev/null; fi
    if [[ -n ${redis_id:-} ]]; then docker rm -f -v "$redis_id" >/dev/null; fi
    if [[ -n ${database_id:-} ]]; then docker rm -f -v "$database_id" >/dev/null; fi
    kind delete cluster --name "$cluster"
    rm -rf -- "$tmp"
}
trap cleanup EXIT
kind create cluster --name "$cluster" --kubeconfig "$KUBECONFIG" --wait 180s
bash scripts/images.sh load "$cluster"
kubectl create namespace orderly
export TEST_ADMIN_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
ADMIN_PASSWORD="$TEST_ADMIN_PASSWORD" python3 scripts/create-secret.py orderly

# One temporary PostgreSQL container outside Kubernetes, with no published ports.
export POSTGRES_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
database_id=$(docker run -d --network kind --name "$cluster-db" \
    -e POSTGRES_DB=orderly -e POSTGRES_PASSWORD postgres:17-alpine -p 5544)
unset POSTGRES_PASSWORD
db_host=$(docker inspect -f '{{.NetworkSettings.Networks.kind.IPAddress}}' "$database_id")
[[ -n $db_host ]]
for i in {1..60}; do
    if docker exec "$database_id" pg_isready -q -h 127.0.0.1 -p 5544 -U postgres -d orderly; then break; fi
    sleep 1
done
PGPORT=5544 python3 scripts/init-db.py --test-container "$database_id"

# Use an authenticated Redis outside the cluster, never the Proxmox VM.
REDISCLI_AUTH=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
export REDISCLI_AUTH
redis_id=$(docker run -d --network kind --name "$cluster-redis" --user redis \
    -e REDISCLI_AUTH redis:7-alpine sh -ec 'printf "requirepass %s\n" "$REDISCLI_AUTH" | redis-server -')
redis_host=$(docker inspect -f '{{.NetworkSettings.Networks.kind.IPAddress}}' "$redis_id")
[[ -n $redis_host ]]
printf '%s' "$REDISCLI_AUTH" | kubectl -n orderly create secret generic orderly-redis \
    --from-file=REDIS_PASSWORD=/dev/stdin
unset REDISCLI_AUTH
for i in {1..30}; do
    if [[ $(docker exec "$redis_id" redis-cli ping) == PONG ]]; then break; fi
    if [[ $i == 30 ]]; then echo "Test Redis did not respond to PING" >&2; exit 1; fi
    sleep 1
done

helm install orderly helm/orderly -n orderly --wait --timeout 8m \
    --set-string "redis.externalHost=$redis_host" \
    --set-string "externalDatabase.host=$db_host" \
    --set externalDatabase.port=5544,externalDatabase.sslMode=disable \
    --set-string externalDatabase.name=orderly,externalDatabase.caSecret=,adminUsername=admin \
    --set-string "image.repository=${IMAGE_REPOSITORY:-orderly}" \
    --set-string "image.tag=${IMAGE_TAG:-local}" --set image.pullPolicy=Never
kubectl -n orderly wait --for=condition=Ready pod --all --timeout=120s

kubectl -n orderly port-forward --address 127.0.0.1 service/web :80 >"$tmp/port" 2>&1 &
forward_pid=$!
for i in {1..30}; do
    port=$(sed -nE 's/^Forwarding from 127\.0\.0\.1:([0-9]+) .*/\1/p' "$tmp/port")
    [[ -n $port ]] && break
    sleep 1
done
[[ -n $port ]] || { cat "$tmp/port"; exit 1; }
export BASE_URL="http://127.0.0.1:$port"
export TEST_ADMIN_USERNAME=admin
for test in smoke roles realtime branches menu stock_events delete_product; do
    python3 "tests/$test.py"
done
