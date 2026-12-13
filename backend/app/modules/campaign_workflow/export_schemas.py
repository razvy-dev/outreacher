"""N26 export manifest contracts (reproducible, built from stored rows only)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.infrastructure.workflows.campaign_generation.artifacts import AssetReference

EXPORT_SCHEMA_VERSION: Literal["n26.export.v2"] = "n26.export.v2"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ExportRunInfo(_Frozen):
    run_id: str
    organization_id: str
    campaign_id: str
    generation_id: str
    country_code: str
    snapshot_input_hash: str
    config_version: str


class ExportArtifactRef(_Frozen):
    artifact_id: str
    node_id: str
    schema_version: str
    input_hash: str
    output_hash: str
    created_at: str


class ExportFinalOutput(_Frozen):
    artifact_id: str
    node_id: str
    output_hash: str
    approval_id: str | None = None


class ExportApproval(_Frozen):
    approval_id: str
    artifact_id: str
    gate: str
    decision: str
    artifact_hash: str
    decided_by_user_id: str
    decided_at: str


class ExportAttemptSummary(_Frozen):
    node_id: str
    status: str
    attempts: int
    error_code: str | None = None


class ExportEvidenceRef(_Frozen):
    artifact_id: str
    kind: str
    reference_id: str
    content_hash: str | None = None


class ExportSection(_Frozen):
    """A roadmap report section; `unavailable` when no stored artifact backs it."""

    status: Literal["available", "unavailable"]
    node_id: str | None = None
    artifact_id: str | None = None
    output_hash: str | None = None


class ExportVideo(_Frozen):
    status: Literal["available", "unavailable"]
    asset: AssetReference | None = None


class ExportManifest(_Frozen):
    schema_version: Literal["n26.export.v2"] = EXPORT_SCHEMA_VERSION
    run: ExportRunInfo
    generated_at: str = Field(description="Final output artifact creation time (UTC).")
    final_output: ExportFinalOutput
    video: ExportVideo
    artifacts: list[ExportArtifactRef]
    approvals: list[ExportApproval]
    attempts: list[ExportAttemptSummary]
    evidence: list[ExportEvidenceRef]
    unknowns: list[str]
    warnings: list[str]
    sections: dict[str, ExportSection]


class ExportResponse(BaseModel):
    """HTTP wrapper; the signed URL is volatile and deliberately outside the manifest."""

    manifest: ExportManifest
    manifest_sha256: str
    report_html_available: bool = True
    video_download_url: str | None = None
