from typing import Any
from kubernetes import client, config
from kubernetes.client.exceptions import ApiException


def _load_k8s_client() -> client.CoreV1Api:
    """Use in-cluster ServiceAccount when running inside K8s; fall back to local kubeconfig."""
    try:
        config.load_incluster_config()
    except config.ConfigException:
        config.load_kube_config()
    return client.CoreV1Api()


def collect_pod_diagnostics(namespace: str, pod_name: str, tail_lines: int = 50) -> dict[str, Any]:
    v1 = _load_k8s_client()
    pod = v1.read_namespaced_pod(name=pod_name, namespace=namespace)

    containers_info = []
    for c_spec in pod.spec.containers:
        containers_info.append(
            {
                "name": c_spec.name,
                "image": c_spec.image,
                "command": c_spec.command,
                "env_names": [e.name for e in (c_spec.env or [])],
                "resources": {
                    "requests": c_spec.resources.requests if c_spec.resources else None,
                    "limits": c_spec.resources.limits if c_spec.resources else None,
                },
            }
        )

    statuses_info = []
    logs_by_container: dict[str, str] = {}
    for c_status in pod.status.container_statuses or []:
        last_term = None
        if c_status.last_state and c_status.last_state.terminated:
            t = c_status.last_state.terminated
            last_term = {"reason": t.reason, "exit_code": t.exit_code, "message": t.message}

        waiting = None
        if c_status.state and c_status.state.waiting:
            w = c_status.state.waiting
            waiting = {"reason": w.reason, "message": w.message}

        statuses_info.append(
            {
                "name": c_status.name,
                "ready": c_status.ready,
                "restart_count": c_status.restart_count,
                "waiting": waiting,
                "last_terminated": last_term,
            }
        )

        # Prefer previous crashed container logs; fall back to current logs
        for use_previous in (True, False):
            try:
                log_text = v1.read_namespaced_pod_log(
                    name=pod_name,
                    namespace=namespace,
                    container=c_status.name,
                    previous=use_previous,
                    tail_lines=tail_lines,
                )
                if log_text.strip():
                    logs_by_container[c_status.name] = log_text
                    break
            except ApiException:
                continue

    events = v1.list_namespaced_event(
        namespace=namespace,
        field_selector=f"involvedObject.name={pod_name}",
    )
    event_list = [
        {
            "type": ev.type,
            "reason": ev.reason,
            "message": ev.message,
            "count": ev.count,
        }
        for ev in events.items[-10:]
    ]

    owner_refs = [
        {"kind": o.kind, "name": o.name}
        for o in (pod.metadata.owner_references or [])
    ]

    return {
        "namespace": namespace,
        "pod_name": pod_name,
        "phase": pod.status.phase,
        "owners": owner_refs,
        "containers_spec": containers_info,
        "container_statuses": statuses_info,
        "logs": logs_by_container,
        "events": event_list,
    }
