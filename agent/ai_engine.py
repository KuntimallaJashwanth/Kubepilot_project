import json
import logging
import os
import time
from typing import Any

from google import genai
from google.genai import errors, types

from agent.schemas import RCAReport

logger = logging.getLogger("kubepilot.ai_engine")

SYSTEM_PROMPT = """You are KubePilot AI, a Principal Site Reliability Engineer (SRE).
Analyze the provided Kubernetes pod diagnostics, PromQL metrics, recent Git commits,
current Deployment manifest YAML, and Prometheus alert context.

Rules:
1. Base your root cause strictly on observed diagnostics. Never fabricate logs or metrics.
2. When a container exits with code 137 and reason OOMKilled, cite the current memory limit and recommend a safe new limit (e.g., 256Mi or 512Mi).
3. If `current_manifest` is provided, populate `patched_manifest_yaml` with the COMPLETE, valid Kubernetes Deployment YAML containing the safe fix (never use hardcoded plaintext secrets—use secretKeyRef or placeholder comments where appropriate).
4. Keep remediation steps crisp and production-safe.
"""

DEFAULT_MODEL_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]


def _get_model_chain() -> list[str]:
    primary = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    fallbacks = [
        m.strip()
        for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.8-flash,gemini-4-hydrogen").split(",")
        if m.strip()
    ]
    chain = [primary] + [m for m in fallbacks if m != primary]
    return chain or DEFAULT_MODEL_CHAIN


def analyze_incident(
    diagnostics: dict[str, Any],
    alert_context: dict[str, Any] | None = None,
    prometheus_metrics: dict[str, Any] | None = None,
    recent_commits: list[dict[str, str]] | None = None,
    current_manifest: str | None = None,
) -> tuple[RCAReport, str]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "PASTE_YOUR_KEY_HERE":
        raise RuntimeError("GEMINI_API_KEY is not set in .env")

    client = genai.Client(api_key=api_key)
    payload = {
        "alert_context": alert_context or {},
        "kubernetes_diagnostics": diagnostics,
        "prometheus_metrics": prometheus_metrics or {},
        "recent_git_commits": recent_commits or [],
        "current_manifest": current_manifest or "",
    }
    prompt = f"Diagnose this Kubernetes incident and return a structured RCA:\n\n{json.dumps(payload, indent=2)}"

    last_error: Exception | None = None
    for model_name in _get_model_chain():
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        response_schema=RCAReport,
                        temperature=0.1,
                    ),
                )
                return RCAReport.model_validate_json(response.text), model_name
            except errors.APIError as exc:
                last_error = exc
                if exc.code in (429, 500, 503, 504):
                    logger.warning("Model %s returned %s; retrying/falling back...", model_name, exc.code)
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")
