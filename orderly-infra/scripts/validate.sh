#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
chart=orderly-infra/helm/orderly
helm lint --strict "$chart"
helm lint --strict "$chart" -f "$chart/values-deploy.yaml"
bash orderly-infra/scripts/render.sh --check
helm template orderly "$chart" -n orderly -f "$chart/values-deploy.yaml" |
    kubeconform -strict -summary -kubernetes-version 1.35.0
bash orderly-infra/tests/gitops.sh
