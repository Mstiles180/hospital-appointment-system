#!/usr/bin/env bash

set -Eeuo pipefail

NAMESPACE="hospital-system"
LOCAL_PORT="${LOCAL_PORT:-18080}"
LOG_FILE="$(mktemp)"

cleanup() {
    if [[ -n "${PORT_FORWARD_PID:-}" ]]; then
        kill "$PORT_FORWARD_PID" 2>/dev/null || true
        wait "$PORT_FORWARD_PID" 2>/dev/null || true
    fi
    rm -f "$LOG_FILE"
}
trap cleanup EXIT

kubectl rollout status deployment/hospital-appointment \
    --namespace "$NAMESPACE" \
    --timeout=180s
kubectl port-forward \
    --namespace "$NAMESPACE" \
    service/hospital-appointment "$LOCAL_PORT:80" >"$LOG_FILE" 2>&1 &
PORT_FORWARD_PID=$!

for attempt in $(seq 1 30); do
    if ! kill -0 "$PORT_FORWARD_PID" 2>/dev/null; then
        cat "$LOG_FILE" >&2
        printf 'Port-forward exited before the health check completed.\n' >&2
        exit 1
    fi
    if response="$(curl --fail --silent --show-error \
        "http://127.0.0.1:$LOCAL_PORT/health" 2>/dev/null)"; then
        printf 'Health endpoint response: %s\n' "$response"
        exit 0
    fi
    sleep 1
done

cat "$LOG_FILE" >&2
printf 'Health endpoint did not respond within 30 seconds.\n' >&2
exit 1
