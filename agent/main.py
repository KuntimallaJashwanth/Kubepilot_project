import time
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from agent.ai_engine import analyze_incident
from agent.k8s_collector import collect_pod_diagnostics
from agent.schemas import AlertmanagerWebhook

load_dotenv()

app = FastAPI(title="KubePilot AI — Autonomous Kubernetes SRE Agent", version="0.2.0")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/triage/{namespace}/{pod_name}")
def triage_pod(namespace: str, pod_name: str):
    start = time.perf_counter()
    try:
        diagnostics = collect_pod_diagnostics(namespace, pod_name)
        rca, model_used = analyze_incident(diagnostics)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    elapsed = round(time.perf_counter() - start, 2)
    return {
        "triage_time_seconds": elapsed,
        "model_used": model_used,
        "pod": f"{namespace}/{pod_name}",
        "rca": rca.model_dump(),
    }


@app.post("/webhook/alertmanager")
def receive_alertmanager(payload: AlertmanagerWebhook):
    results = []
    for alert in payload.alerts:
        if alert.status != "firing":
            continue
        namespace = alert.labels.get("namespace")
        pod_name = alert.labels.get("pod")
        if not namespace or not pod_name:
            continue

        start = time.perf_counter()
        diagnostics = collect_pod_diagnostics(namespace, pod_name)
        rca, model_used = analyze_incident(diagnostics, alert_context=alert.model_dump())
        results.append(
            {
                "alertname": alert.labels.get("alertname"),
                "pod": f"{namespace}/{pod_name}",
                "model_used": model_used,
                "triage_time_seconds": round(time.perf_counter() - start, 2),
                "rca": rca.model_dump(),
            }
        )
    return {"processed_alerts": len(results), "reports": results}
