#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
helm template orderly helm/orderly --namespace orderly --output-dir "$tmp" >/dev/null
if [[ ${1:-} == --check ]]; then
    diff -ru k8s "$tmp/orderly/templates"
else
    mkdir -p k8s
    cp "$tmp"/orderly/templates/*.yaml k8s/
fi
