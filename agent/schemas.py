from pydantic import BaseModel, ConfigDict, Field


class RCAReport(BaseModel):
    incident_summary: str = Field(
        description="One-sentence summary of what failed and where."
    )
    failure_category: str = Field(
        description="Category such as OOMKilled, CrashLoopBackOff, ImagePullBackOff, ConfigDrift, or Unknown."
    )
    severity: str = Field(description="critical, high, medium, or low.")
    root_cause: str = Field(
        description="Concrete technical root cause backed directly by observed logs, exit codes, metrics, and K8s events."
    )
    evidence: list[str] = Field(
        description="Exact log lines, exit codes, resource limits, PromQL values, or K8s event messages proving the root cause."
    )
    remediation_steps: list[str] = Field(
        description="Ordered, production-safe steps an SRE should take to resolve the issue."
    )
    suggested_manifest_patch: str = Field(
        description="Minimal YAML snippet showing the key lines to change."
    )
    patched_manifest_yaml: str = Field(
        default="",
        description="If current_manifest YAML was provided, return the COMPLETE updated valid Kubernetes Deployment YAML with the fix applied (preserve existing labels, selectors, and metadata). Otherwise leave empty.",
    )
    confidence_score: float = Field(
        description="Confidence from 0.0 to 1.0 based on the strength of diagnostic evidence."
    )


class AlertItem(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: str
    labels: dict[str, str]
    annotations: dict[str, str] = Field(default_factory=dict)


class AlertmanagerWebhook(BaseModel):
    model_config = ConfigDict(extra="allow")
    receiver: str | None = None
    status: str
    alerts: list[AlertItem]
    commonLabels: dict[str, str] = Field(default_factory=dict)
