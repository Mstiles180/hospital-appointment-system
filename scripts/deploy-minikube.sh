#!/usr/bin/env bash

set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
NAMESPACE="hospital-system"

if [[ "$(kubectl config current-context)" != "minikube" ]]; then
    printf 'Refusing deployment: current kubectl context is not minikube.\n' >&2
    exit 1
fi

minikube status
kubectl wait --for=condition=Ready nodes --all --timeout=120s
kubectl apply -f "$PROJECT_DIR/kubernetes/namespace.yaml"

if ! kubectl get secret hospital-app-secret --namespace "$NAMESPACE" >/dev/null 2>&1; then
    secret_key="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
    kubectl create secret generic hospital-app-secret \
        --namespace "$NAMESPACE" \
        --from-literal="SECRET_KEY=$secret_key"
    unset secret_key
fi

minikube image build -t hospital-appointment:local "$PROJECT_DIR"
kubectl apply -k "$PROJECT_DIR/kubernetes"
kubectl rollout status deployment/hospital-appointment \
    --namespace "$NAMESPACE" \
    --timeout=180s

printf '\nDeployment is ready. Access it with:\n'
printf '  minikube service hospital-appointment --namespace %s\n' "$NAMESPACE"
