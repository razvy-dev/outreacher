"""N26 package_and_export: thin node around the deterministic export service."""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowAttempt,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.modules.campaign_workflow.export_schemas import (
    EXPORT_SCHEMA_VERSION,
    ExportManifest,
)
from app.modules.campaign_workflow.export_service import ExportInputs, manifest_json

NODE_ID = "N26"
SERVICE_VERSION = "n26-export-1"
FINAL_APPROVAL_REQUIRED = "FINAL_APPROVAL_REQUIRED"


class PackageExportPersistence(Protocol):
    def get_run(self, run_id: uuid.UUID) -> CampaignWorkflowRun: ...

    def begin_attempt(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_hash: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        service_version: str = "1",
    ) -> CampaignWorkflowAttempt: ...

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
    ) -> CampaignWorkflowArtifact: ...

    def fail_attempt(
        self, attempt: CampaignWorkflowAttempt, *, code: str, message: str
    ) -> None: ...


class PackageExportServicePort(Protocol):
    def collect_inputs(self, run: CampaignWorkflowRun) -> ExportInputs: ...

    def build_manifest(self, inputs: ExportInputs) -> ExportManifest: ...


def build_package_and_export_node(
    persistence: PackageExportPersistence,
    export_service: PackageExportServicePort,
) -> Callable[[CampaignGenerationState], Awaitable[dict[str, Any]]]:
    async def package_and_export(state: CampaignGenerationState) -> dict[str, Any]:
        run = persistence.get_run(state["workflow_run_id"])
        inputs = export_service.collect_inputs(run)
        attempt = persistence.begin_attempt(
            run=run,
            node_id=NODE_ID,
            input_hash=inputs.input_hash(),
            input_artifact_ids=inputs.input_artifact_ids,
            service_version=SERVICE_VERSION,
        )
        try:
            manifest = export_service.build_manifest(inputs)
        except AppError as error:
            code = (
                FINAL_APPROVAL_REQUIRED
                if error.code == "final_approval_required"
                else "EXPORT_FAILED"
            )
            persistence.fail_attempt(attempt, code=code, message=error.message)
            return {
                "current_stage": NODE_ID,
                "stage_errors": {**state.get("stage_errors", {}), NODE_ID: code},
            }

        assets = (
            [manifest.video.asset.model_dump(mode="json")]
            if manifest.video.asset is not None
            else []
        )
        artifact = persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload=manifest_json(manifest),
            schema_version=EXPORT_SCHEMA_VERSION,
            assets=assets,
            warnings=list(manifest.warnings),
        )
        return {
            "workflow_artifact_ids": {
                **state.get("workflow_artifact_ids", {}),
                NODE_ID: artifact.id,
            },
            "current_stage": NODE_ID,
        }

    return package_and_export
