#!/usr/bin/env bash
set -euo pipefail

SA="system:serviceaccount:monitoring:kubepilot-ai"
AM_POD="alertmanager-kube-prometheus-stack-alertmanager-0"
AGENT_SVC="http://kubepilot-ai.monitoring.svc.cluster.local:8000"

echo "=== 1. KubePilot AI Pod & Rollout Health ==="
kubectl get deploy,pods -n monitoring -l app=kubepilot-ai

echo ""
echo "=== 2. Least-Privilege RBAC Audit (Expected: yes, yes, no, no) ==="
printf "  Read pods:     %s\n" "$(kubectl auth can-i get pods --as=${SA} -n demo-apps)"
printf "  Read logs:     %s\n" "$(kubectl auth can-i get pods/log --as=${SA} -n demo-apps)"
printf "  Delete pods:   %s\n" "$(kubectl auth can-i delete pods --as=${SA} -n demo-apps)"
printf "  Read secrets:  %s\n" "$(kubectl auth can-i get secrets --as=${SA} -n monitoring)"

echo ""
echo "=== 3. Active Firing Alerts in Alertmanager ==="
kubectl exec -n monitoring "${AM_POD}" -c alertmanager -- \
  wget -qO- http://localhost:9093/api/v2/alerts \
  | jq '[.[] | select(.labels.source=="kubepilot") | {alertname: .labels.alertname, pod: .labels.pod, severity: .labels.severity}]'

echo ""
echo "=== 4. Live In-Cluster Triage & PromQL Enrichment Test ==="
OOM_POD=$(kubectl get pods -n demo-apps -l app=payment-worker -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true)
if [[ -n "${OOM_POD}" ]]; then
  kubectl exec -n monitoring "${AM_POD}" -c alertmanager -- \
    wget -qO- --post-data="" "${AGENT_SVC}/triage/demo-apps/${OOM_POD}" \
    | jq '{deployment, triage_time_seconds, model_used, prometheus_enrichment, manifest_matched, github_pr}'
else
  echo "  No payment-worker pod found in demo-apps. Run ./scripts/inject_faults.sh first."
fi
