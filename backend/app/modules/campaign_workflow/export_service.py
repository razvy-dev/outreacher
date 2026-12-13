"""N26 package/export: deterministic manifest + HTML report from stored workflow rows.

Everything is derived from persisted run/artifact/attempt rows plus optional
historical approvals. No provider calls or signed URLs: repeated exports of the
same stored output are byte-identical.
"""

import html
import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import ValidationError
from sqlmodel import Session, col, select

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import (
    AssetReference,
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.modules.campaign_workflow.export_schemas import (
    EXPORT_SCHEMA_VERSION,
    ExportApproval,
    ExportArtifactRef,
    ExportAttemptSummary,
    ExportEvidenceRef,
    ExportFinalOutput,
    ExportManifest,
    ExportRunInfo,
    ExportSection,
    ExportVideo,
)

EXPORT_NODE_ID = "N26"
FINAL_GATE = "final_output"
# The optional creator-analogs bonus (nodes CA01-CA03, gate creator_role) is not part
# of the localized-campaign export and must not change its manifest.
BONUS_NODE_PREFIX = "CA"
BONUS_GATE = "creator_role"
# Gated final render: N24 (resolved render) when present, otherwise N21 (compiled).
FINAL_OUTPUT_NODES: tuple[str, ...] = ("N24", "N21")
# Roadmap N26 report sections -> producing node. Missing ones render as unavailable.
REPORT_SECTIONS: dict[str, str] = {
    "profile_snapshot": "N01",
    "source_brief": "N04",
    "adapted_brief": "N12",
    "localized_copy": "N14",
    "scene_plan": "N15",
    "rubric": "N17",
    "revision_history": "N18",
    "technical_qa": "N22",
    "semantic_qa": "N23",
    "render_resolution": "N24",
}
_MAX_TEXT_ITEMS = 500


class ExportDataSource(Protocol):
    """Read-only access to one run's stored workflow rows."""

    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun: ...

    def list_artifacts(self, run_id: uuid.UUID) -> list[CampaignWorkflowArtifact]: ...

    def list_attempts(self, run_id: uuid.UUID) -> list[CampaignWorkflowAttempt]: ...

    def list_approvals(self, run_id: uuid.UUID) -> list[CampaignWorkflowApproval]: ...


class SqlExportDataSource:
    """PostgreSQL-backed reader reusing the shared workflow persistence queries."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.persistence = WorkflowPersistence(session)

    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun:
        return self.persistence.get_run(run_id)

    def list_artifacts(self, run_id: uuid.UUID) -> list[CampaignWorkflowArtifact]:
        return self.persistence.list_artifacts(run_id)

    def list_attempts(self, run_id: uuid.UUID) -> list[CampaignWorkflowAttempt]:
        return self.persistence.list_attempts(run_id)

    def list_approvals(self, run_id: uuid.UUID) -> list[CampaignWorkflowApproval]:
        return list(
            self.session.exec(
                select(CampaignWorkflowApproval)
                .where(col(CampaignWorkflowApproval.run_id) == run_id)
                .order_by(
                    col(CampaignWorkflowApproval.created_at),
                    col(CampaignWorkflowApproval.id),
                )
            ).all()
        )


@dataclass(frozen=True)
class ExportInputs:
    """Pinned rows an export is computed from."""

    run: CampaignWorkflowRun
    artifacts: list[CampaignWorkflowArtifact]
    attempts: list[CampaignWorkflowAttempt]
    approvals: list[CampaignWorkflowApproval]
    final_artifact: CampaignWorkflowArtifact | None
    final_approval: CampaignWorkflowApproval | None

    @property
    def input_artifact_ids(self) -> list[uuid.UUID]:
        return [artifact.id for artifact in self.artifacts]

    def input_hash(self) -> str:
        """Hash of pinned artifact versions and any linked historical approval."""
        return canonical_hash(
            {
                "schema_version": EXPORT_SCHEMA_VERSION,
                "artifacts": sorted([str(a.id), a.output_hash] for a in self.artifacts),
                "final_artifact_id": (
                    str(self.final_artifact.id) if self.final_artifact else None
                ),
                "final_approval_id": (
                    str(self.final_approval.id) if self.final_approval else None
                ),
            }
        )


def format_timestamp(value: datetime) -> str:
    """Stable UTC rendering; naive DB values are stored UTC."""
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _latest[T: CampaignWorkflowArtifact | CampaignWorkflowApproval](
    rows: Iterable[T],
) -> T | None:
    ordered = sorted(rows, key=lambda row: (_utc(row.created_at), str(row.id)))
    return ordered[-1] if ordered else None


def manifest_json(manifest: ExportManifest) -> dict[str, Any]:
    return manifest.model_dump(mode="json")


def manifest_bytes(manifest: ExportManifest) -> bytes:
    """Canonical serialization; sha256 of these bytes == canonical_hash(payload)."""
    return json.dumps(
        manifest_json(manifest),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def manifest_sha256(manifest: ExportManifest) -> str:
    return canonical_hash(manifest_json(manifest))


class PackageExportService:
    def __init__(self, source: ExportDataSource) -> None:
        self.source = source

    # -- collection (no gating) -------------------------------------------------

    def collect_inputs(self, run: CampaignWorkflowRun) -> ExportInputs:
        artifacts = [
            a
            for a in self.source.list_artifacts(run.id)
            if a.node_id != EXPORT_NODE_ID
            and not a.node_id.startswith(BONUS_NODE_PREFIX)
        ]
        attempts = [
            a
            for a in self.source.list_attempts(run.id)
            if a.node_id != EXPORT_NODE_ID
            and not a.node_id.startswith(BONUS_NODE_PREFIX)
        ]
        approvals = [
            ap for ap in self.source.list_approvals(run.id) if ap.gate != BONUS_GATE
        ]

        final_artifact: CampaignWorkflowArtifact | None = None
        for node_id in FINAL_OUTPUT_NODES:
            final_artifact = _latest(a for a in artifacts if a.node_id == node_id)
            if final_artifact is not None:
                break

        final_approval: CampaignWorkflowApproval | None = None
        if final_artifact is not None:
            final_approval = _latest(
                ap
                for ap in approvals
                if ap.gate == FINAL_GATE and ap.artifact_id == final_artifact.id
            )

        # Preserve the snapshot of historical human-reviewed exports. Automated
        # prototype exports use the current final artifact directly.
        if final_approval is not None:
            cutoff = _utc(final_approval.created_at)
            artifacts = [a for a in artifacts if _utc(a.created_at) <= cutoff]
            attempts = [a for a in attempts if _utc(a.started_at) <= cutoff]
            approvals = [ap for ap in approvals if _utc(ap.created_at) <= cutoff]

        return ExportInputs(
            run=run,
            artifacts=artifacts,
            attempts=attempts,
            approvals=approvals,
            final_artifact=final_artifact,
            final_approval=final_approval,
        )

    # -- manifest ---------------------------------------------------------------

    @staticmethod
    def require_final_output(inputs: ExportInputs) -> CampaignWorkflowArtifact:
        artifact = inputs.final_artifact
        if artifact is None:
            raise AppError(
                409, "final_output_missing", "No final output artifact is available."
            )
        return artifact

    def build_manifest(self, inputs: ExportInputs) -> ExportManifest:
        final_artifact = self.require_final_output(inputs)
        final_approval = inputs.final_approval
        run = inputs.run
        warnings: set[str] = set()

        video_asset = _select_video(final_artifact.asset_refs)
        if video_asset is None:
            warnings.add(f"{EXPORT_NODE_ID}: final MP4 asset reference unavailable")

        ordered_artifacts = sorted(
            inputs.artifacts, key=lambda a: (a.node_id, _utc(a.created_at), str(a.id))
        )
        unknowns: set[str] = set()
        evidence: dict[str, ExportEvidenceRef] = {}
        for artifact in ordered_artifacts:
            for warning in artifact.warnings or []:
                if isinstance(warning, str) and warning:
                    warnings.add(f"{artifact.node_id}: {warning}")
            raw_unknowns = (artifact.payload or {}).get("unknowns")
            if isinstance(raw_unknowns, list):
                for item in raw_unknowns:
                    if isinstance(item, str) and item:
                        unknowns.add(f"{artifact.node_id}: {item}")
            for ref in artifact.evidence_refs or []:
                parsed = _evidence(artifact.id, ref)
                if parsed is not None:
                    evidence[canonical_hash(parsed.model_dump(mode="json"))] = parsed

        sections: dict[str, ExportSection] = {}
        for name, node_id in REPORT_SECTIONS.items():
            latest = _latest(a for a in inputs.artifacts if a.node_id == node_id)
            sections[name] = (
                ExportSection(
                    status="available",
                    node_id=node_id,
                    artifact_id=str(latest.id),
                    output_hash=latest.output_hash,
                )
                if latest is not None
                else ExportSection(status="unavailable", node_id=node_id)
            )

        return ExportManifest(
            run=ExportRunInfo(
                run_id=str(run.id),
                organization_id=str(run.organization_id),
                campaign_id=str(run.campaign_id),
                generation_id=str(run.generation_id),
                country_code=run.country_code,
                snapshot_input_hash=run.input_hash,
                config_version=run.config_version,
            ),
            generated_at=format_timestamp(final_artifact.created_at),
            final_output=ExportFinalOutput(
                artifact_id=str(final_artifact.id),
                node_id=final_artifact.node_id,
                output_hash=final_artifact.output_hash,
                approval_id=str(final_approval.id) if final_approval else None,
            ),
            video=(
                ExportVideo(status="available", asset=video_asset)
                if video_asset is not None
                else ExportVideo(status="unavailable")
            ),
            artifacts=[
                ExportArtifactRef(
                    artifact_id=str(a.id),
                    node_id=a.node_id,
                    schema_version=a.schema_version,
                    input_hash=a.input_hash,
                    output_hash=a.output_hash,
                    created_at=format_timestamp(a.created_at),
                )
                for a in ordered_artifacts
            ],
            approvals=[
                ExportApproval(
                    approval_id=str(ap.id),
                    artifact_id=str(ap.artifact_id),
                    gate=ap.gate,
                    decision=ap.decision,
                    artifact_hash=ap.artifact_hash,
                    decided_by_user_id=str(ap.decided_by_user_id),
                    decided_at=format_timestamp(ap.created_at),
                )
                for ap in sorted(
                    inputs.approvals, key=lambda ap: (_utc(ap.created_at), str(ap.id))
                )
            ],
            attempts=_summarize_attempts(
                inputs.attempts,
                final_approval.created_at
                if final_approval
                else final_artifact.created_at,
            ),
            evidence=sorted(
                evidence.values(), key=lambda e: (e.kind, e.reference_id, e.artifact_id)
            ),
            unknowns=sorted(unknowns)[:_MAX_TEXT_ITEMS],
            warnings=sorted(warnings)[:_MAX_TEXT_ITEMS],
            sections=sections,
        )

    def export_for_run(self, run: CampaignWorkflowRun) -> ExportManifest:
        return self.build_manifest(self.collect_inputs(run))


def _select_video(asset_refs: list[dict[str, Any]] | None) -> AssetReference | None:
    candidates: list[AssetReference] = []
    for ref in asset_refs or []:
        if not isinstance(ref, dict):
            continue
        try:
            asset = AssetReference.model_validate(
                {key: ref.get(key) for key in ("asset_id", "checksum", "mime")}
            )
        except ValidationError:
            continue
        candidates.append(asset)
    for wanted in ("video/mp4", "video/"):
        matches = [a for a in candidates if a.mime.startswith(wanted)]
        if matches:
            return sorted(matches, key=lambda a: str(a.asset_id))[0]
    return None


def _evidence(artifact_id: uuid.UUID, ref: Any) -> ExportEvidenceRef | None:
    if not isinstance(ref, dict):
        return None
    reference_id = str(ref.get("reference_id") or ref.get("id") or "")[:128]
    if not reference_id:
        return None
    kind = str(ref.get("kind") or ref.get("reference_kind") or "unknown")[:32]
    content_hash = ref.get("content_hash")
    return ExportEvidenceRef(
        artifact_id=str(artifact_id),
        kind=kind,
        reference_id=reference_id,
        content_hash=str(content_hash)[:128] if content_hash else None,
    )


def _summarize_attempts(
    attempts: list[CampaignWorkflowAttempt],
    cutoff: datetime,
) -> list[ExportAttemptSummary]:
    """Attempt state as of `cutoff`; rows mutate in place, so later finishes read as running."""
    pinned = _utc(cutoff)
    by_node: dict[str, list[CampaignWorkflowAttempt]] = {}
    for attempt in attempts:
        by_node.setdefault(attempt.node_id, []).append(attempt)
    summaries: list[ExportAttemptSummary] = []
    for node_id in sorted(by_node):
        rows = sorted(by_node[node_id], key=lambda a: (a.attempt, _utc(a.started_at)))
        last = rows[-1]
        finished_by_cutoff = (
            last.finished_at is not None and _utc(last.finished_at) <= pinned
        )
        code = (last.error or {}).get("code") if finished_by_cutoff else None
        summaries.append(
            ExportAttemptSummary(
                node_id=node_id,
                status=str(last.status) if finished_by_cutoff else "running",
                attempts=len(rows),
                error_code=str(code)[:64] if code else None,
            )
        )
    return summaries


# -- HTML report ---------------------------------------------------------------


def _e(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _table(headers: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return '<p class="empty">None recorded.</p>'
    head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{_e(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _list(items: list[str]) -> str:
    if not items:
        return '<p class="empty">None recorded.</p>'
    return "<ul>" + "".join(f"<li>{_e(item)}</li>" for item in items) + "</ul>"


def render_report_html(manifest: ExportManifest) -> str:
    """Self-contained, deterministic HTML (inline CSS, no external resources)."""
    run = manifest.run
    video = manifest.video
    sha = manifest_sha256(manifest)
    video_block = (
        _table(
            ["Asset ID", "Checksum", "MIME"],
            [[video.asset.asset_id, video.asset.checksum, video.asset.mime]],
        )
        if video.asset is not None
        else '<p class="empty">Final MP4 unavailable.</p>'
    )
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>Campaign export {_e(run.run_id)}</title>",
        "<style>body{font-family:system-ui,sans-serif;margin:2rem;color:#111}"
        "table{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}"
        "th,td{border:1px solid #ccc;padding:.3rem .5rem;text-align:left;"
        "font-size:.85rem;word-break:break-all}th{background:#f3f3f3}"
        "code{font-size:.85rem}.empty{color:#777;font-style:italic}</style>",
        "</head><body>",
        f"<h1>Campaign export &mdash; {_e(run.country_code)}</h1>",
        _table(
            ["Field", "Value"],
            [
                ["Schema", manifest.schema_version],
                ["Generated at", manifest.generated_at],
                ["Run", run.run_id],
                ["Organization", run.organization_id],
                ["Campaign", run.campaign_id],
                ["Generation", run.generation_id],
                ["Snapshot input hash", run.snapshot_input_hash],
                ["Config version", run.config_version],
                ["Manifest SHA-256", sha],
            ],
        ),
        "<h2>Final output</h2>",
        _table(
            ["Artifact", "Node", "Output hash", "Approval record"],
            [
                [
                    manifest.final_output.artifact_id,
                    manifest.final_output.node_id,
                    manifest.final_output.output_hash,
                    manifest.final_output.approval_id,
                ]
            ],
        ),
        "<h3>Video</h3>",
        video_block,
        "<h2>Report sections</h2>",
        _table(
            ["Section", "Status", "Node", "Artifact", "Output hash"],
            [
                [name, s.status, s.node_id, s.artifact_id, s.output_hash]
                for name, s in sorted(manifest.sections.items())
            ],
        ),
        "<h2>Pinned artifacts</h2>",
        _table(
            ["Node", "Artifact", "Schema", "Output hash", "Created"],
            [
                [
                    a.node_id,
                    a.artifact_id,
                    a.schema_version,
                    a.output_hash,
                    a.created_at,
                ]
                for a in manifest.artifacts
            ],
        ),
        "<h2>Approvals</h2>",
        _table(
            ["Gate", "Decision", "Artifact", "Artifact hash", "Decided by", "At"],
            [
                [
                    a.gate,
                    a.decision,
                    a.artifact_id,
                    a.artifact_hash,
                    a.decided_by_user_id,
                    a.decided_at,
                ]
                for a in manifest.approvals
            ],
        ),
        "<h2>Stage history</h2>",
        _table(
            ["Node", "Status", "Attempts", "Error code"],
            [
                [a.node_id, a.status, a.attempts, a.error_code]
                for a in manifest.attempts
            ],
        ),
        "<h2>Evidence</h2>",
        _table(
            ["Kind", "Reference", "Content hash", "Artifact"],
            [
                [e.kind, e.reference_id, e.content_hash, e.artifact_id]
                for e in manifest.evidence
            ],
        ),
        "<h2>Unknowns</h2>",
        _list(manifest.unknowns),
        "<h2>Warnings</h2>",
        _list(manifest.warnings),
        "</body></html>",
    ]
    return "\n".join(parts) + "\n"
