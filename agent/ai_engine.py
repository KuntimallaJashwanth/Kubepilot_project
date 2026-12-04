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
Analyze the provided Kubernetes pod diagnostics (container specs, termination exit codes,
logs, events, and optional Prometheus alert context).

Rules:
1. Base your root cause strictly on the observed diagnostics. Never fabricate log lines or metrics.
2. When a container exits with code 137 and reason OOMKilled, cite the current memory limit and recommend a safe new limit.
3. Provide a concise, GitOps-ready YAML patch targeting the Deployment spec.
4. Keep remediation steps crisp and production-safe (never suggest deleting namespaces or disabling probes).
"""

DEFAULT_MODEL_CHAIN = [
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]


def _get_model_chain() -> list[str]:
    primary = os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip()
    fallbacks = [
        m.strip()
        for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-3.8-flash,gemini-3.5-flash-lite").split(",")
        if m.strip()
    ]
    chain = [primary] + [m for m in fallbacks if m != primary]
    return chain or DEFAULT_MODEL_CHAIN


def analyze_incident(
    diagnostics: dict[str, Any],
    alert_context: dict[str, Any] | None = None,
) -> tuple[RCAReport, str]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "PASTE_YOUR_KEY_HERE":
        raise RuntimeError("GEMINI_API_KEY is not set in .env")

    client = genai.Client(api_key=api_key)
    payload = {
        "alert_context": alert_context or {},
        "kubernetes_diagnostics": diagnostics,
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
                    logger.warning(
                        "Model %s returned %s (attempt %d); retrying/falling back...",
                        model_name,
                        exc.code,
                        attempt + 1,
                    )
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise  # Fail fast on non-transient errors (400/401/403)

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")
