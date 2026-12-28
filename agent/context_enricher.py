import os
import subprocess
from pathlib import Path
from typing import Any

import httpx
import yaml


def fetch_prometheus_metrics(namespace: str, pod_name: str) -> dict[str, Any]:
    prom_url = os.getenv("PROMETHEUS_URL", "").strip().rstrip("/")
    if not prom_url:
        return {"status": "skipped", "reason": "PROMETHEUS_URL not configured"}

    queries = {
        "memory_working_set_bytes": f'container_memory_working_set_bytes{{namespace="{namespace}", pod="{pod_name}", container!=""}}',
        "restart_count_total": f'kube_pod_container_status_restarts_total{{namespace="{namespace}", pod="{pod_name}"}}',
    }
    metrics: dict[str, Any] = {}
    try:
        with httpx.Client(timeout=3.0) as client:
            for name, promql in queries.items():
                resp = client.get(f"{prom_url}/api/v1/query", params={"query": promql})
                resp.raise_for_status()
                results = resp.json().get("data", {}).get("result", [])
                metrics[name] = [
                    {
                        "container": r.get("metric", {}).get("container", "unknown"),
                        "value": r.get("value", [None, None])[1],
                    }
                    for r in results
                ]
        return {"status": "ok", "metrics": metrics}
    except (httpx.HTTPError, ValueError) as exc:
        return {"status": "unavailable", "reason": str(exc)}


def fetch_recent_git_commits(path: str = "k8s/workloads", limit: int = 5) -> list[dict[str, str]]:
    try:
        out = subprocess.check_output(
            ["git", "log", f"-n{limit}", "--pretty=format:%h|%an|%ad|%s", "--date=short", "--", path],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        commits = []
        for line in out.strip().splitlines():
            parts = line.split("|", 3)
            if len(parts) == 4:
                commits.append(
                    {"sha": parts[0], "author": parts[1], "date": parts[2], "message": parts[3]}
                )
        return commits
    except (subprocess.SubprocessError, OSError):
        return []


def find_workload_manifest(deployment_name: str, workloads_dir: str = "k8s/workloads") -> tuple[str | None, str | None]:
    base = Path(workloads_dir)
    if not base.exists():
        return None, None
    for yaml_file in sorted(base.glob("*.yaml")):
        raw = yaml_file.read_text(encoding="utf-8")
        try:
            for doc in yaml.safe_load_all(raw):
                if (
                    isinstance(doc, dict)
                    and doc.get("kind") == "Deployment"
                    and doc.get("metadata", {}).get("name") == deployment_name
                ):
                    return str(yaml_file).replace("\\", "/"), raw
        except yaml.YAMLError:
            continue
    return None, None
