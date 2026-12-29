#!/usr/bin/env bash
set -euo pipefail

echo "[*] Removing faulty workloads from demo-apps..."
kubectl delete -f k8s/workloads/oom-app.yaml --ignore-not-found
kubectl delete -f k8s/workloads/crashloop-app.yaml --ignore-not-found

echo "[+] Demo workloads removed. Monitoring stack and KubePilot AI remain healthy:"
kubectl get pods -n monitoring -l app=kubepilot-ai
