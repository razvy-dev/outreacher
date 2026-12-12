# ruff: noqa: T201
"""Run node N26 package_and_export in isolation.

Run from backend/ (inside the backend container):
    uv run python -m scripts.run_node_package_and_export --dry-run
    uv run python -m scripts.run_node_package_and_export --live \
        --run-id <uuid> --organization-id <uuid>

--dry-run uses in-memory fixture rows (no DB, no storage) and demonstrates:
  * the 409 / FINAL_APPROVAL_REQUIRED path without an approved final_output;
  * two node runs after approval producing the same manifest sha256 and the
    same reused artifact id (save_artifact dedupes on input/output hash);
  * a newer rejection re-blocking export.
--live runs against PostgreSQL for one existing run in the given organization.
"""

import argparse
import asyncio
import hashlib
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.models import (
    AttemptStatus,
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.nodes.package_and_export import (
    NODE_ID,
    SERVICE_VERSION,
    build_package_and_export_node,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_workflow.export_service import (
    PackageExportService,
    manifest_bytes,
    manifest_sha256,
    render_report_html,
)

FIXTURE_NAME = "n26-fixture-v1"
_NS = uuid.UUID("5e0b1a26-0000-4000-8000-000000000026")
T0 = datetime(2026, 12, 12, 9, 0, 0, tzinfo=UTC)


def fid(name: str) -> uuid.UUID:
    return uuid.uuid5(_NS, name)


class InMemoryWorkflowStore:
    """Fake persistence + export reader with the shared dedupe semantics."""

    def __init__(self) -> None:
        self.runs: dict[uuid.UUID, CampaignWorkflowRun] = {}
        self.artifacts: list[CampaignWorkflowArtifact] = []
        self.attempts: list[CampaignWorkflowAttempt] = []
        self.approvals: list[CampaignWorkflowApproval] = []
        self._clock = T0 + timedelta(hours=6)

    def _tick(self) -> datetime:
        self._clock += timedelta(seconds=1)
        return self._clock

    # ExportDataSource
    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun:
        if run_id not in self.runs:
            raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
        return self.runs[run_id]

    def list_artifacts(self, run_id: uuid.UUID) -> list[CampaignWorkflowArtifact]:
        rows = [a for a in self.artifacts if a.run_id == run_id]
        return sorted(rows, key=lambda a: (a.created_at, a.node_id))

    def list_attempts(self, run_id: uuid.UUID) -> list[CampaignWorkflowAttempt]:
        rows = [a for a in self.attempts if a.run_id == run_id]
        return sorted(rows, key=lambda a: (a.started_at, a.node_id, a.attempt))

    def list_approvals(self, run_id: uuid.UUID) -> list[CampaignWorkflowApproval]:
        rows = [a for a in self.approvals if a.run_id == run_id]
        return sorted(rows, key=lambda a: (a.created_at, str(a.id)))

    # Persistence used by the node
    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt:
        number = len(
            [a for a in self.attempts if a.run_id == run.id and a.node_id == node_id]
        )
        attempt = CampaignWorkflowAttempt(
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=node_id,
            attempt=number + 1,
            status=AttemptStatus.RUNNING,
            input_hash=input_hash,
            input_artifact_ids=[str(v) for v in input_artifact_ids or []],
            service_version=service_version,
            started_at=self._tick(),
        )
        self.attempts.append(attempt)
        return attempt

    def save_artifact(
        self,
        *,
        run: CampaignWorkflowRun,
        attempt: CampaignWorkflowAttempt,
        payload: dict[str, Any],
        schema_version: str,
        assets: list[dict[str, Any]] | None = None,
        claims: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        warnings: list[str] | None = None,
        provider: str | None = None,
        model_version: str | None = None,
        prompt_id: str | None = None,
        prompt_hash: str | None = None,
        usage: dict[str, Any] | None = None,
    ) -> CampaignWorkflowArtifact:
        output_hash = canonical_hash(payload)
        existing = next(
            (
                a
                for a in self.artifacts
                if a.run_id == run.id
                and a.node_id == attempt.node_id
                and a.input_hash == attempt.input_hash
                and a.output_hash == output_hash
            ),
            None,
        )
        artifact = existing or self._artifact(
            run,
            attempt.node_id,
            payload,
            schema_version,
            input_hash=attempt.input_hash,
            assets=assets,
            warnings=warnings,
        )
        attempt.status = AttemptStatus.SUCCEEDED
        attempt.output_hash = output_hash
        attempt.output_artifact_ids = [str(artifact.id)]
        attempt.finished_at = self._tick()
        return artifact

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None:
        attempt.status = AttemptStatus.FAILED
        attempt.error = {"code": code[:64], "message": message[:500]}
        attempt.finished_at = self._tick()

    # Fixture helpers
    def _artifact(
        self,
        run: CampaignWorkflowRun,
        node_id: str,
        payload: dict[str, Any],
        schema_version: str,
        *,
        input_hash: str | None = None,
        created_at: datetime | None = None,
        assets: list[dict[str, Any]] | None = None,
        evidence: list[dict[str, Any]] | None = None,
        warnings: list[str] | None = None,
    ) -> CampaignWorkflowArtifact:
        artifact = CampaignWorkflowArtifact(
            id=fid(f"artifact:{node_id}:{canonical_hash(payload)}"),
            run_id=run.id,
            organization_id=run.organization_id,
            campaign_id=run.campaign_id,
            generation_id=run.generation_id,
            country_code=run.country_code,
            node_id=node_id,
            schema_version=schema_version,
            input_hash=input_hash or canonical_hash({"node": node_id}),
            output_hash=canonical_hash(payload),
            payload=payload,
            asset_refs=assets or [],
            evidence_refs=evidence or [],
            warnings=warnings or [],
            created_at=created_at or self._tick(),
        )
        self.artifacts.append(artifact)
        return artifact


def build_fixture() -> tuple[InMemoryWorkflowStore, CampaignWorkflowRun]:
    store = InMemoryWorkflowStore()
    run = CampaignWorkflowRun(
        id=fid("run"),
        organization_id=fid("org"),
        campaign_id=fid("campaign"),
        generation_id=fid("generation"),
        country_code="DE",
        input_hash=canonical_hash({"fixture": FIXTURE_NAME}),
        snapshot={"fixture": FIXTURE_NAME},
        status=WorkflowStatus.PAUSED,
        started_at=T0,
        created_at=T0,
    )
    store.runs[run.id] = run
    minute = timedelta(minutes=1)
    store._artifact(
        run, "N01", {"profile_version": 3}, "n01.v1", created_at=T0 + minute
    )
    store._artifact(
        run,
        "N04",
        {"hook": "fixture hook", "unknowns": ["price sensitivity in DE"]},
        "n04.v1",
        created_at=T0 + 2 * minute,
        evidence=[
            {"kind": "source", "reference_id": "src-1", "content_hash": "abc"},
            {"kind": "knowledge_passage", "reference_id": "kp-7"},
        ],
    )
    store._artifact(run, "N15", {"scenes": 4}, "n15.v1", created_at=T0 + 3 * minute)
    store._artifact(
        run,
        "N21",
        {"render": "v1"},
        "n21.v1",
        created_at=T0 + 4 * minute,
        assets=[
            {
                "asset_id": str(fid("mp4-v1")),
                "checksum": "sha256:v1",
                "mime": "video/mp4",
            }
        ],
    )
    store._artifact(
        run,
        "N22",
        {"passed": True},
        "n22.v1",
        created_at=T0 + 5 * minute,
        warnings=["A/V drift 60ms (tolerance 100ms)"],
    )
    store._artifact(
        run,
        "N24",
        {"render": "v2", "unknowns": ["caption contrast on bright frames"]},
        "n24.v1",
        created_at=T0 + 6 * minute,
        assets=[
            {
                "asset_id": str(fid("mp4-v2")),
                "checksum": "sha256:v2",
                "mime": "video/mp4",
            },
            {
                "asset_id": str(fid("srt-v2")),
                "checksum": "sha256:s2",
                "mime": "text/srt",
            },
        ],
    )
    for index, (node_id, status, error) in enumerate(
        [
            ("N01", AttemptStatus.SUCCEEDED, None),
            ("N04", AttemptStatus.SUCCEEDED, None),
            ("N15", AttemptStatus.SUCCEEDED, None),
            ("N21", AttemptStatus.SUCCEEDED, None),
            ("N22", AttemptStatus.SUCCEEDED, None),
            ("N23", AttemptStatus.FAILED, {"code": "PROVIDER_TIMEOUT", "message": "x"}),
            ("N24", AttemptStatus.SUCCEEDED, None),
            # Final-review gate attempt still open when the approval is recorded.
            ("N25", AttemptStatus.RUNNING, None),
        ]
    ):
        started_at = T0 + timedelta(seconds=30 + 60 * index)
        store.attempts.append(
            CampaignWorkflowAttempt(
                id=fid(f"attempt:{node_id}"),
                run_id=run.id,
                organization_id=run.organization_id,
                campaign_id=run.campaign_id,
                generation_id=run.generation_id,
                country_code=run.country_code,
                node_id=node_id,
                attempt=1,
                status=status,
                input_hash=canonical_hash({"node": node_id}),
                error=error,
                started_at=started_at,
                finished_at=(
                    None
                    if status == AttemptStatus.RUNNING
                    else started_at + timedelta(seconds=20)
                ),
            )
        )
    return store, run


def add_decision(
    store: InMemoryWorkflowStore, run: CampaignWorkflowRun, decision: str, at: datetime
) -> CampaignWorkflowApproval:
    final = next(a for a in reversed(store.artifacts) if a.node_id == "N24")
    approval = CampaignWorkflowApproval(
        id=fid(f"approval:{decision}:{at.isoformat()}"),
        run_id=run.id,
        artifact_id=final.id,
        organization_id=run.organization_id,
        campaign_id=run.campaign_id,
        generation_id=run.generation_id,
        country_code=run.country_code,
        artifact_hash=final.output_hash,
        gate="final_output",
        decision=decision,
        decided_by_user_id=fid("reviewer"),
        created_at=at,
    )
    store.approvals.append(approval)
    return approval


async def run_node_once(
    store: InMemoryWorkflowStore, run: CampaignWorkflowRun, label: str
) -> dict[str, Any]:
    node = build_package_and_export_node(store, PackageExportService(store))
    state: CampaignGenerationState = {"workflow_run_id": run.id}
    started = time.perf_counter()
    update = await node(state)
    elapsed = (time.perf_counter() - started) * 1000
    attempt = [a for a in store.attempts if a.node_id == NODE_ID][-1]
    error_code = (attempt.error or {}).get("code")
    print(
        f"[{label}] node={NODE_ID} attempt={attempt.attempt} status={attempt.status} "
        f"service={SERVICE_VERSION} elapsed_ms={elapsed:.1f} error={error_code}"
    )
    return update


async def dry_run() -> None:
    store, run = build_fixture()
    service = PackageExportService(store)
    print(f"fixture={FIXTURE_NAME} run_id={run.id} org={run.organization_id}")

    print("\n== 1. export without final approval ==")
    try:
        service.export_for_run(run)
    except AppError as error:
        print(f"service -> AppError {error.status_code} {error.code}")
    update = await run_node_once(store, run, "no-approval")
    print(f"state update: {update}")

    print("\n== 2. approve exact N24 hash, run node twice ==")
    add_decision(store, run, "approved", T0 + timedelta(minutes=30))
    first = await run_node_once(store, run, "run-1")
    manifest_1 = service.export_for_run(run)
    sha_1 = manifest_sha256(manifest_1)
    # The open N25 attempt finishes after the approval; the pinned export must not move.
    gate_attempt = next(a for a in store.attempts if a.node_id == "N25")
    gate_attempt.status = AttemptStatus.SUCCEEDED
    gate_attempt.finished_at = T0 + timedelta(minutes=31)
    print("N25 gate attempt finished after approval (between run-1 and run-2)")
    second = await run_node_once(store, run, "run-2")
    manifest_2 = service.export_for_run(run)
    sha_2 = manifest_sha256(manifest_2)
    html_1 = hashlib.sha256(render_report_html(manifest_1).encode()).hexdigest()
    html_2 = hashlib.sha256(render_report_html(manifest_2).encode()).hexdigest()
    artifact_id_1 = first["workflow_artifact_ids"][NODE_ID]
    artifact_id_2 = second["workflow_artifact_ids"][NODE_ID]
    stored = next(a for a in store.artifacts if a.id == artifact_id_1)
    n26_rows = [a for a in store.artifacts if a.node_id == NODE_ID]
    print(json.dumps(json.loads(manifest_bytes(manifest_1)), indent=2, sort_keys=True))
    print(f"manifest_sha256 run-1 = {sha_1}")
    print(f"manifest_sha256 run-2 = {sha_2}")
    print(
        f"sha256(bytes) == canonical_hash: {hashlib.sha256(manifest_bytes(manifest_1)).hexdigest() == sha_1}"
    )
    print(f"report.html sha256 run-1 = {html_1}")
    print(f"report.html sha256 run-2 = {html_2}")
    print(f"artifact id run-1 = {artifact_id_1}")
    print(f"artifact id run-2 = {artifact_id_2}")
    print(f"stored N26 output_hash == manifest_sha256: {stored.output_hash == sha_1}")
    print(f"N26 artifact rows: {len(n26_rows)}  asset_refs: {stored.asset_refs}")
    reproducible = (
        sha_1 == sha_2 and html_1 == html_2 and artifact_id_1 == artifact_id_2
    )
    # DB drivers may hand back naive UTC datetimes; the manifest must not change.
    for row in [*store.artifacts, *store.attempts, *store.approvals]:
        for name in ("created_at", "started_at", "finished_at"):
            value = getattr(row, name, None)
            if isinstance(value, datetime):
                setattr(row, name, value.replace(tzinfo=None))
    sha_naive = manifest_sha256(service.export_for_run(run))
    print(f"manifest_sha256 naive-datetimes = {sha_naive}")
    reproducible = reproducible and sha_naive == sha_1
    print(f"REPRODUCIBLE: {reproducible}")

    print("\n== 3. newer rejection re-blocks export ==")
    add_decision(
        store, run, "rejected", (T0 + timedelta(minutes=45)).replace(tzinfo=None)
    )
    try:
        service.export_for_run(run)
        print("unexpected: export allowed")
    except AppError as error:
        print(f"service -> AppError {error.status_code} {error.code}")
    if not reproducible:
        raise SystemExit(1)


async def live(run_id: uuid.UUID, organization_id: uuid.UUID) -> None:
    from sqlmodel import Session

    from app.core.database import engine
    from app.infrastructure.workflows.campaign_generation.persistence import (
        WorkflowPersistence,
    )
    from app.modules.campaign_workflow.export_service import SqlExportDataSource

    with Session(engine) as session:
        persistence = WorkflowPersistence(session)
        run = persistence.get_run(run_id)
        if run.organization_id != organization_id:
            raise SystemExit("run does not belong to the given organization")
        service = PackageExportService(SqlExportDataSource(session))
        node = build_package_and_export_node(persistence, service)
        started = time.perf_counter()
        update = await node({"workflow_run_id": run.id})
        elapsed = (time.perf_counter() - started) * 1000
        print(
            f"run_id={run.id} node={NODE_ID} elapsed_ms={elapsed:.1f} update={update}"
        )
        if NODE_ID in update.get("workflow_artifact_ids", {}):
            manifest = service.export_for_run(run)
            print(f"manifest_sha256={manifest_sha256(manifest)}")
            print(f"generated_at={manifest.generated_at} video={manifest.video.status}")
            print(f"sections={ {k: v.status for k, v in manifest.sections.items()} }")
            print(f"warnings={manifest.warnings}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--live", action="store_true")
    parser.add_argument("--run-id", type=uuid.UUID)
    parser.add_argument("--organization-id", type=uuid.UUID)
    args = parser.parse_args()
    if args.dry_run:
        asyncio.run(dry_run())
        return
    if args.run_id is None or args.organization_id is None:
        parser.error("--live requires --run-id and --organization-id")
    asyncio.run(live(args.run_id, args.organization_id))


if __name__ == "__main__":
    main()
