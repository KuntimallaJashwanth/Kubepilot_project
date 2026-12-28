import logging
import os
from typing import Any

import httpx

from agent.schemas import RCAReport

logger = logging.getLogger("kubepilot.notifier")


def send_incident_notification(
    namespace: str,
    pod_name: str,
    deployment_name: str,
    rca: RCAReport,
    triage_seconds: float,
    model_used: str,
    pr_result: dict[str, Any],
) -> dict[str, Any]:
    slack_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    discord_url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    pr_url = pr_result.get("pr_url", "Not created (configure GITHUB_TOKEN)")
    outcomes: dict[str, Any] = {}

    if slack_url:
        payload = {
            "text": f"KubePilot AI RCA: {rca.failure_category} in {namespace}/{deployment_name}",
            "blocks": [
                {
                    "type": "header",
                    "text": {"type": "plain_text", "text": f"KubePilot AI Incident: {rca.failure_category}"},
                },
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*Workload:*\n`{namespace}/{deployment_name}`"},
                        {"type": "mrkdwn", "text": f"*Severity:*\n`{rca.severity.upper()}`"},
                        {"type": "mrkdwn", "text": f"*MTTD:*\n`{triage_seconds}s` ({model_used})"},
                        {"type": "mrkdwn", "text": f"*Confidence:*\n`{int(rca.confidence_score * 100)}%`"},
                    ],
                },
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"*Root Cause:*\n{rca.root_cause}"},
                },
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"*GitOps Fix PR:*\n{pr_url}"},
                },
            ],
        }
        try:
            resp = httpx.post(slack_url, json=payload, timeout=5.0)
            outcomes["slack"] = {"sent": resp.is_success, "status_code": resp.status_code}
        except httpx.HTTPError as exc:
            outcomes["slack"] = {"sent": False, "error": str(exc)}

    if discord_url:
        color = 0xE74C3C if rca.severity.lower() in ("critical", "high") else 0xF39C12
        payload = {
            "username": "KubePilot AI SRE",
            "embeds": [
                {
                    "title": f"[{rca.severity.upper()}] {rca.failure_category} — {namespace}/{deployment_name}",
                    "description": rca.root_cause,
                    "color": color,
                    "fields": [
                        {"name": "Pod", "value": f"`{pod_name}`", "inline": True},
                        {"name": "MTTD", "value": f"`{triage_seconds}s` (`{model_used}`)", "inline": True},
                        {"name": "Confidence", "value": f"`{int(rca.confidence_score * 100)}%`", "inline": True},
                        {"name": "GitOps Fix PR", "value": str(pr_url), "inline": False},
                    ],
                }
            ],
        }
        try:
            resp = httpx.post(discord_url, json=payload, timeout=5.0)
            outcomes["discord"] = {"sent": resp.is_success, "status_code": resp.status_code}
        except httpx.HTTPError as exc:
            outcomes["discord"] = {"sent": False, "error": str(exc)}

    if not outcomes:
        logger.info("Notification skipped (no SLACK_WEBHOOK_URL or DISCORD_WEBHOOK_URL configured).")
        return {"sent": False, "reason": "No Slack/Discord webhook configured"}

    return outcomes
