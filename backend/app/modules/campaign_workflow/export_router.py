"""N26 export endpoints (registered in app/api/router.py by the lead)."""

import logging
import uuid

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from sqlmodel import Session

from app.api.deps import CurrentOrganization, SessionDep
from app.core.exceptions import AppError
from app.infrastructure.storage import get_storage_service
from app.infrastructure.storage.protocol import StorageError
from app.infrastructure.workflows.campaign_generation.artifacts import AssetReference
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
)
from app.modules.assets.enums import AssetProcessingStatus
from app.modules.assets.models import Asset
from app.modules.campaign_workflow.export_schemas import (
    ExportManifest,
    ExportResponse,
)
from app.modules.campaign_workflow.export_service import (
    PackageExportService,
    SqlExportDataSource,
    manifest_sha256,
    render_report_html,
)
from app.modules.organization.models import Organization

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/campaign-workflow-runs", tags=["campaign-workflow"])


def _owned_run(
    session: Session, run_id: uuid.UUID, organization: Organization
) -> CampaignWorkflowRun:
    run = session.get(CampaignWorkflowRun, run_id)
    if run is None or run.organization_id != organization.id:
        raise AppError(404, "workflow_run_not_found", "Workflow run not found.")
    return run


def _build_manifest(
    session: Session, run_id: uuid.UUID, organization: Organization
) -> ExportManifest:
    run = _owned_run(session, run_id, organization)
    return PackageExportService(SqlExportDataSource(session)).export_for_run(run)


async def _video_download_url(
    session: Session, manifest: ExportManifest, organization: Organization
) -> str | None:
    ref: AssetReference | None = manifest.video.asset
    if ref is None:
        return None
    asset = session.get(Asset, ref.asset_id)
    if (
        asset is None
        or asset.organization_id != organization.id
        or asset.checksum != ref.checksum
        or asset.processing_status != AssetProcessingStatus.READY
    ):
        logger.warning(
            "export video asset not downloadable", extra={"asset": str(ref.asset_id)}
        )
        return None
    try:
        return await get_storage_service().get_presigned_url(
            key=asset.storage_key,
            download_filename=(
                f"campaign-{manifest.run.country_code.lower()}-{manifest.run.run_id}.mp4"
            ),
        )
    except StorageError:
        logger.warning(
            "export video URL signing failed", extra={"asset": str(ref.asset_id)}
        )
        return None


@router.get("/{run_id}/export", response_model=ExportResponse)
async def get_campaign_workflow_export(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> ExportResponse:
    manifest = _build_manifest(session, run_id, current_organization)
    return ExportResponse(
        manifest=manifest,
        manifest_sha256=manifest_sha256(manifest),
        report_html_available=True,
        video_download_url=await _video_download_url(
            session, manifest, current_organization
        ),
    )


@router.get(
    "/{run_id}/export/report.html",
    response_class=HTMLResponse,
    responses={200: {"content": {"text/html": {}}}},
)
def get_campaign_workflow_export_report(
    run_id: uuid.UUID,
    session: SessionDep,
    current_organization: CurrentOrganization,
) -> HTMLResponse:
    manifest = _build_manifest(session, run_id, current_organization)
    return HTMLResponse(content=render_report_html(manifest))
