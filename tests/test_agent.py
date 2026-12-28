from fastapi.testclient import TestClient

from agent.github_pr import _is_valid_deployment_yaml
from agent.main import DEDUP_CACHE, _is_duplicate, app

client = TestClient(app)


def test_health_endpoint():
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_yaml_guardrail_accepts_valid_deployment():
    valid_yaml = """
apiVersion: apps/v1
kind: Deployment
metadata:
  name: payment-worker
  namespace: demo-apps
spec:
  replicas: 1
"""
    assert _is_valid_deployment_yaml(valid_yaml, "payment-worker") is True


def test_yaml_guardrail_rejects_mismatched_or_invalid_yaml():
    assert _is_valid_deployment_yaml("kind: Service\nmetadata:\n  name: payment-worker", "payment-worker") is False
    assert _is_valid_deployment_yaml("apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: wrong-app\nspec: {}", "payment-worker") is False
    assert _is_valid_deployment_yaml(":::not-valid-yaml:::", "payment-worker") is False


def test_dedup_cache_suppresses_repeat_alerts():
    DEDUP_CACHE.clear()
    assert _is_duplicate("demo-apps:payment-worker") is False
    assert _is_duplicate("demo-apps:payment-worker") is True
