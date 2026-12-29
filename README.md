# KubePilot AI — Autonomous Kubernetes SRE & GitOps Remediation Agent

[![CI & DevSecOps Scan](https://github.com/KuntimallaJashwanth/Kubepilot_project/actions/workflows/ci.yml/badge.svg)](https://github.com/KuntimallaJashwanth/Kubepilot_project/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Async%20Webhooks-009688?logo=fastapi&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Kind%20%2B%20RBAC-326CE5?logo=kubernetes&logoColor=white)
![Trivy](https://img.shields.io/badge/Trivy-0%20HIGH%2FCRITICAL%20CVEs-1904DA?logo=aquasecurity&logoColor=white)

**KubePilot AI** is an event-driven, production-hardened AIOps SRE agent running inside Kubernetes. When Prometheus detects failing workloads (`OOMKilled`, `CrashLoopBackOff`), KubePilot AI automatically gathers live Kubernetes diagnostics, enriches context with in-cluster PromQL metrics and recent Git history, generates a schema-enforced Root Cause Analysis (RCA) via Google Gemini with multi-model fallback, dispatches incident alerts, and opens an **idempotent, human-in-the-loop GitOps Pull Request**—never mutating the live cluster directly.

---

## Architecture

```mermaid
flowchart LR
    subgraph Cluster["Kubernetes Cluster (Kind — 2 Nodes)"]
        subgraph DemoApps["Namespace: demo-apps"]
            W1["payment-worker<br/>(OOMKilled / Exit 137)"]
            W2["checkout-api<br/>(CrashLoopBackOff / Exit 1)"]
        end

        subgraph Monitoring["Namespace: monitoring"]
            KSM["kube-state-metrics"]
            PROM["Prometheus<br/>(PrometheusRule CRDs)"]
            AM["Alertmanager<br/>(AlertmanagerConfig CRD)"]
            AGENT["KubePilot AI (FastAPI)<br/>Non-Root UID 10001 | Read-Only RootFS<br/>Read-Only ClusterRole RBAC"]
        end
    end

    W1 & W2 -->|Pod state & metrics| KSM --> PROM
    PROM -->|Firing alerts| AM
    AM -->|HTTP POST 202 Accepted| AGENT
    AGENT -->|K8s API: pods, logs, events| DemoApps
    AGENT -->|Live PromQL queries| PROM
    AGENT -->|Structured JSON Schema RCA| GEMINI["Google Gemini API<br/>(3.5-flash-lite → 3.8-flash → 4-hydrogen)"]
    AGENT -->|YAML-validated Fix PR| GH["GitHub Repository<br/>(Human-in-the-Loop GitOps)"]
    AGENT -->|RCA Incident Card| CHAT["Slack / Discord Webhook"]
```

---

## Verified Benchmarks & Outcomes

| Metric / Verification | Observed Result | How It Was Measured |
| :--- | :--- | :--- |
| **Automated Triage Speed (MTTD)** | **2.67s – 11.24s** (typical ~5–6s) | Live end-to-end timing across `OOMKilled` and `CrashLoopBackOff` incidents |
| **GitOps Fix PRs Generated** | **PR #1** (`oom-app.yaml`), **PR #2** (`crashloop-app.yaml`) | Automated branch creation, `yaml.safe_load()` validation, clean manifest diffs |
| **Hallucination Control** | **100% evidence-grounded JSON** | Deterministic K8s collector + `temperature=0.1` + Pydantic `RCAReport` schema |
| **Alert-Storm Resilience** | **Zero duplicate PRs** | 2-layer idempotency: deployment-scoped TTL cache + GitHub open-PR branch check |
| **LLM Availability Resilience** | **Automatic 503/429 failover** | Multi-model fallback chain (`gemini-3.5-flash-lite` → `3.8-flash` → `4-hydrogen`) |
| **Container & IaC Security** | **0 fixable HIGH/CRITICAL CVEs** | Multi-stage runtime stripped of `pip`/`ensurepip` + Trivy image & K8s config CI gates |
| **RBAC Blast Radius** | **Read-only (`pods`, `pods/log`, `events`)** | Verified via `kubectl auth can-i` (`delete pods: no`, `get secrets: no`) |

---

## Production Engineering & DevSecOps Highlights

* **Human-in-the-Loop GitOps Safety:** The agent's ServiceAccount has zero write permissions inside Kubernetes. Every remediation is validated with `yaml.safe_load()` (checking `kind == Deployment` and matching `metadata.name`) before opening a reviewable Pull Request with an SRE approval checklist.
* **Async Webhook Decoupling:** `/webhook/alertmanager` responds immediately with `202 Accepted` and offloads diagnostic collection, LLM inference, and GitHub API calls to FastAPI `BackgroundTasks` so Alertmanager never times out or triggers retry storms.
* **Hardened Runtime Container:** Multi-stage `Dockerfile` on `python:3.13-slim-trixie` runs as non-root `UID 10001`, strips `pip`, `wheel`, and `ensurepip` from the runtime stage (eliminating vendored package CVEs), enforces `readOnlyRootFilesystem: true` with a scoped `/tmp` `emptyDir`, drops `ALL` Linux capabilities, and enables `RuntimeDefault` seccomp.
* **Automated CI/CD Security Gate:** `.github/workflows/ci.yml` enforces **Ruff** linting, **pytest** unit tests, Docker image build, and **Trivy** container + Kubernetes manifest scans on every push and pull request.

---

## Repository Structure

```text
kubepilot-ai/
├── agent/
│   ├── main.py                # FastAPI server, 202 async webhooks, dedup cache, /incidents
│   ├── k8s_collector.py       # In-cluster / kubeconfig K8s API collector (previous crash logs + events)
│   ├── context_enricher.py    # In-cluster PromQL metrics, recent Git commits, manifest matcher
│   ├── ai_engine.py           # Gemini structured-output engine with retry & multi-model fallback
│   ├── github_pr.py           # YAML guardrail + idempotent PyGithub Pull Request engine
│   ├── notifier.py            # Slack Block Kit & Discord Embed incident cards
│   └── schemas.py             # Strict Pydantic RCAReport & AlertmanagerWebhook contracts
├── k8s/
│   ├── agent/                 # Least-privilege RBAC, hardened Deployment, ClusterIP Service
│   ├── monitoring/            # PrometheusRule & AlertmanagerConfig CRDs
│   └── workloads/             # Fault-injection manifests (OOMKilled & CrashLoopBackOff)
├── scripts/
│   ├── inject_faults.sh       # Inject OOMKilled / CrashLoopBackOff workloads on demand
│   ├── verify_e2e.sh          # One-command health, RBAC audit, alerts & live triage demo
│   └── reset_demo.sh          # Clean teardown of demo-apps faults
├── tests/
│   └── test_agent.py          # Deterministic pytest suite (health, YAML guardrail, dedup)
├── .github/workflows/ci.yml   # Ruff + pytest + Docker build + Trivy CVE & config scans
├── Dockerfile                 # Multi-stage, non-root, package-manager-stripped runtime image
├── pyproject.toml             # Pytest pythonpath configuration
├── requirements.txt           # Pinned runtime & transitive security floor dependencies
└── .env.example               # Safe environment variable reference
```

---

## Quickstart (Local Kind Cluster)

### Prerequisites
* Docker, `kind`, `kubectl`, `helm`, `jq`, and `trivy`
* A free [Google AI Studio](https://aistudio.google.com/) API key (`GEMINI_API_KEY`)
* A fine-grained GitHub Personal Access Token (`Contents: R/W`, `Pull requests: R/W`) scoped to your repository

### 1. Configure Secrets Locally
```bash
cp .env.example .env
# Edit .env with your GEMINI_API_KEY and GITHUB_TOKEN (never committed to Git)
```

### 2. Build, Scan & Load Into Kind
```bash
docker build -t kubepilot-ai:0.4.0 .
trivy image --severity CRITICAL,HIGH --ignore-unfixed kubepilot-ai:0.4.0
kind load docker-image kubepilot-ai:0.4.0 --name kubepilot-dev
```

### 3. Deploy KubePilot AI, RBAC & Alerting Rules
```bash
kubectl create secret generic kubepilot-secrets \
  --namespace monitoring \
  --from-env-file=.env \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f k8s/agent/rbac.yaml
kubectl apply -f k8s/agent/deployment.yaml
kubectl apply -f k8s/agent/service.yaml
kubectl apply -f k8s/monitoring/kubepilot-rules.yaml
kubectl apply -f k8s/monitoring/alertmanager-config.yaml
kubectl rollout status deployment/kubepilot-ai -n monitoring
```

### 4. Inject Faults & Run End-to-End Verification
```bash
./scripts/inject_faults.sh all
./scripts/verify_e2e.sh
```

### 5. Clean Up Demo Faults
```bash
./scripts/reset_demo.sh
```

---

## Sample Structured RCA Output (`OOMKilled`)

```json
{
  "triage_time_seconds": 5.61,
  "model_used": "gemini-3.5-flash-lite",
  "prometheus_enrichment": "ok",
  "manifest_matched": "k8s/workloads/oom-app.yaml",
  "github_pr": {
    "created": true,
    "pr_number": 1,
    "pr_url": "https://github.com/KuntimallaJashwanth/Kubepilot_project/pull/1",
    "target_file": "k8s/workloads/oom-app.yaml"
  },
  "rca": {
    "failure_category": "OOMKilled",
    "severity": "high",
    "root_cause": "The worker container exceeded its 64Mi memory limit while allocating large memory buffers, triggering Linux kernel termination (exit code 137).",
    "evidence": [
      "Container status last_terminated reason: OOMKilled",
      "Container exit code: 137",
      "Current memory limit: 64Mi"
    ],
    "confidence_score": 1.0
  }
}
```
