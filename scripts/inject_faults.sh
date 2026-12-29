#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-all}"
NAMESPACE="demo-apps"

kubectl create namespace "${NAMESPACE}" --dry-run=client -o yaml | kubectl apply -f -

case "${MODE}" in
  oom)
    echo "[+] Injecting OOMKilled fault (payment-worker, 64Mi limit)..."
    kubectl apply -f k8s/workloads/oom-app.yaml
    ;;
  crashloop)
    echo "[+] Injecting CrashLoopBackOff config-drift fault (checkout-api, missing DATABASE_URL)..."
    kubectl apply -f k8s/workloads/crashloop-app.yaml
    ;;
  all)
    echo "[+] Injecting both OOMKilled and CrashLoopBackOff faults..."
    kubectl apply -f k8s/workloads/oom-app.yaml
    kubectl apply -f k8s/workloads/crashloop-app.yaml
    ;;
  *)
    echo "Usage: $0 [oom|crashloop|all]"
    exit 1
    ;;
esac

echo "[*] Waiting 20s for workloads to enter failure states..."
sleep 20
kubectl get pods -n "${NAMESPACE}" -o wide
