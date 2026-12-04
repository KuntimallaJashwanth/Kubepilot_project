import logging
import os
import time
from collections import deque
from typing import Any
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from agent.ai_engine import analyze_incident
from agent.context_enricher import (
    fetch_prometheus_metrics,
    fetch_recent_git_commits,
    find_workload_manifest,
)
from agent.github_pr import create_remediation_pr
from agent.k8s_collector import collect_pod_diagnostics
from agent.notifier import send_incident_notification
from agent.schemas import AlertmanagerWebhook

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("kubepilot.main")

app = FastAPI(title="KubePilot AI — Autonomous Kubernetes SRE Agent", version="0.3.0")

# In-memory deduplication cache & recent incident log
DEDUP_CACHE: dict[str, float] = {}
RECENT_INCIDENTS: deque[dict[str, Any]] = deque(maxlen=25)


def _is_duplicate(key: str) -> bool:
    ttl = int(os.getenv("DEDUP_TTL_SECONDS", "900"))
    now = time.time()
    last_seen = DEDUP_CACHE.get(key)
    if last_seen and (now - last_seen) < ttl:
        return True
    DEDUP_CACHE[key] = now
    return False


def run_triage_pipeline(
    namespace: str,
    pod_name: str,
    alert_context: dict[str, Any] | None = None,
    open_pr: bool = True,
    notify: bool = True,
) -> dict[str, Any]:
    start = time.perf_counter()
    diagnostics = collect_pod_diagnostics(namespace, pod_name)
    deployment_name = diagnostics["deployment_name"]

    prom_metrics = fetch_prometheus_metrics(namespace, pod_name)
    recent_commits = fetch_recent_git_commits()
    manifest_path, current_manifest = find_workload_manifest(deployment_name)

    rca, model_used = analyze_incident(
        diagnostics=diagnostics,
        alert_context=alert_context,
        prometheus_metrics=prom_metrics,
        recent_commits=recent_commits,
        current_manifest=current_manifest,
    )
    elapsed = round(time.perf_counter() - start, 2)

    pr_result = (
        create_remediation_pr(
            namespace=namespace,
            pod_name=pod_name,
            deployment_name=deployment_name,
            rca=rca,
            model_used=model_used,
            triage_seconds=elapsed,
            manifest_path=manifest_path,
        )
        if open_pr
        else {"created": False, "reason": "Skipped by request"}
    )

    notify_result = (
        send_incident_notification(
            namespace=namespace,
            pod_name=pod_name,
            deployment_name=deployment_name,
            rca=rca,
            triage_seconds=elapsed,
            model_used=model_used,
            pr_result=pr_result,
        )
        if notify
        else {"sent": False, "reason": "Skipped by request"}
    )

    record = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pod": f"{namespace}/{pod_name}",
        "deployment": deployment_name,
        "triage_time_seconds": elapsed,
        "model_used": model_used,
        "prometheus_enrichment": prom_metrics.get("status"),
        "manifest_matched": manifest_path,
        "github_pr": pr_result,
        "notification": notify_result,
        "rca": rca.model_dump(),
    }
    RECENT_INCIDENTS.appendleft(record)
    logger.info(
        "Triaged %s/%s (%s) in %ss | PR: %s",
        namespace,
        deployment_name,
        rca.failure_category,
        elapsed,
        pr_result.get("pr_url", pr_result.get("reason")),
    )
    return record


@app.get("/health")
def health():
    return {"status": "ok", "version": "0.3.0"}


@app.get("/incidents")
def list_incidents():
    return {"count": len(RECENT_INCIDENTS), "incidents": list(RECENT_INCIDENTS)}


@app.post("/triage/{namespace}/{pod_name}")
def triage_pod(namespace: str, pod_name: str, open_pr: bool = True, notify: bool = True):
    try:
        return run_triage_pipeline(namespace, pod_name, open_pr=open_pr, notify=notify)
    except Exception as exc:
        logger.exception("Triage failed for %s/%s", namespace, pod_name)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/webhook/alertmanager", status_code=202)
def receive_alertmanager(payload: AlertmanagerWebhook, background_tasks: BackgroundTasks):
    queued = []
    skipped = []
    for alert in payload.alerts:
        if alert.status != "firing":
            continue
        namespace = alert.labels.get("namespace")
        pod_name = alert.labels.get("pod")
        alertname = alert.labels.get("alertname", "UnknownAlert")
        if not namespace or not pod_name:
            continue

        # Key deduplication on namespace + deployment prefix + alertname
        deploy_hint = alert.labels.get("pod", pod_name).rsplit("-", 2)[0]
        dedup_key = f"{namespace}:{deploy_hint}:{alertname}"
        if _is_duplicate(dedup_key):
            skipped.append({"alertname": alertname, "pod": pod_name, "reason": "deduplicated"})
            continue

        background_tasks.add_task(
            run_triage_pipeline,
            namespace=namespace,
            pod_name=pod_name,
            alert_context=alert.model_dump(),
        )
        queued.append({"alertname": alertname, "pod": f"{namespace}/{pod_name}"})

    return {"status": "accepted", "queued": queued, "skipped": skipped}
