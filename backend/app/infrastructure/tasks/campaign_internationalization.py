"""Country-scoped campaign generation jobs running the composed N01-N26 graph.

One Taskiq job per (campaign, country) claims its outbox row, resolves the
target language, then for each source Short creates or reuses one workflow run
(``generation_input.focus_short_id``), leases it and invokes the graph. Runs
that stop at a human gate are PAUSED and resumed by
``resume_campaign_workflow_run`` after an approval (outbox key
``resume:{run_id}:{approval_id}``).

Status mapping (no new enum values, so the results UI keeps working):

- run SUCCEEDED -> short generation READY with N14/N18 copy + final video
  (N24 ``video`` else N21 ``video``); country copy from the first finished run.
- run PAUSED at a gate -> short generation RUNNING, no error (pending review).
- run FAILED / blocked -> short generation FAILED with a safe code.
- country: READY when every short is READY, FAILED when none is running and
  at least one failed, RUNNING otherwise.
"""

import logging
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.database import engine
from app.core.exceptions import AppError
from app.infrastructure.ai.messages import AIClient, build_client
from app.infrastructure.ai.messages.fallback import (
    FallbackAIClient,
    configured_fallback_models,
)
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.storage import get_storage_service
from app.infrastructure.tasks.broker import broker
from app.infrastructure.tasks.campaign_outbox import (
    RESUME_TASK_NAME,
    cancel_country_job,
    claim_country_job,
    claim_dispatch_batch,
    fail_country_job,
    finish_country_job,
    mark_dispatch_failed,
    mark_queued,
    queue_country_generation,
)
from app.infrastructure.workflows.campaign_generation.artifacts import canonical_hash
from app.infrastructure.workflows.campaign_generation.creative.guardrail_inputs import (
    CAMPAIGN_GUARDRAIL_NODE,
    short_guardrail_node,
)
from app.infrastructure.workflows.campaign_generation.graph import (
    RECURSION_LIMIT,
    build_campaign_generation_graph,
)
from app.infrastructure.workflows.campaign_generation.media_validation import (
    render_asset_id,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowRun,
    WorkflowStatus,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.infrastructure.workflows.campaign_generation.resume import (
    hydrate_state,
    plan_resume,
)
from app.infrastructure.workflows.campaign_generation.runtime import (
    CampaignGraphDeps,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)
from app.infrastructure.workflows.campaign_generation.topology import (
    AWAITING_STAGES,
    has_video,
)
from app.modules.assets.enums import AssetKind, AssetProcessingStatus
from app.modules.assets.models import Asset
from app.modules.brand.models import Brand
from app.modules.campaign.models import (
    Campaign,
    CampaignInputVersion,
    CampaignProduct,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
    CountryShortInput,
    LocalizedCampaignDraft,
    LocalizedShortDraft,
)
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
    CampaignCountryGenerationStatus,
    CampaignShortGeneration,
    CampaignTargetCountry,
)
from app.modules.campaign_internationalization.repository import (
    CampaignInternationalizationRepository,
)
from app.modules.campaign_workflow.service import WorkflowGateStore
from app.modules.country.iso639 import to_iso639_1
from app.modules.country.models import Country
from app.modules.country.service import CountryService
from app.modules.cultural_guardrails.calendar_service import CalendarFitService
from app.modules.cultural_guardrails.cultural_service import (
    CulturalRiskService,
    LlmCulturalCandidateDetector,
)
from app.modules.cultural_guardrails.schemas import (
    AudienceSnapshot,
    CulturalRiskAssessment,
    GuardrailBundle,
)
from app.modules.icp.models import ICP
from app.modules.language.models import Language
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization
from app.modules.product.models import Product
from app.modules.short.models import Short

logger = logging.getLogger(__name__)

GATE_REJECTION_CODES = frozenset({"STRATEGY_REJECTED", "FINAL_OUTPUT_REJECTED"})
RUN_WORK_ROOT = Path(tempfile.gettempdir()) / "outreacher-campaign-runs"


def _default_target_language(
    session: Session, country_code: str
) -> tuple[str, str] | None:
    """Country default language as (ISO 639-1 code or 639-3 fallback, name)."""
    try:
        language = CountryService(session).get_default_language(country_code)
    except AppError:
        return None
    if language is None:
        return None
    code = to_iso639_1(language.iso639_3)
    if code is None or not 2 <= len(code) <= 3 or not code.isalpha():
        return None
    return code, language.name[:100]


def _chat_api_key() -> str:
    setting = {
        "openai": settings.OPENAI_API_KEY,
        "anthropic": settings.ANTHROPIC_API_KEY,
        "gemini": settings.GEMINI_API_KEY,
    }.get(settings.AI_PROVIDER)
    if setting is None or not setting.get_secret_value():
        raise AppError(
            503,
            "campaign_ai_provider_not_configured",
            "The configured campaign AI provider is unavailable.",
        )
    return setting.get_secret_value()


def _load_generation_input(
    session: Session, campaign_id: UUID, country_code: str
) -> CountryGenerationInput | None:
    campaign = session.get(Campaign, campaign_id)
    if campaign is None or campaign.source_campaign_id is None:
        return None
    organization = session.get(Organization, campaign.organization_id)
    if organization is None or organization.deletion_state != DeletionState.ACTIVE:
        return None

    target = session.exec(
        select(CampaignTargetCountry).where(
            col(CampaignTargetCountry.campaign_id) == campaign_id,
            col(CampaignTargetCountry.country_code) == country_code,
        )
    ).first()
    result = session.exec(
        select(CampaignCountryGeneration).where(
            col(CampaignCountryGeneration.campaign_id) == campaign_id,
            col(CampaignCountryGeneration.country_code) == country_code,
        )
    ).first()
    if target is None or result is None:
        return None
    if result.status == CampaignCountryGenerationStatus.READY:
        return None

    source = session.get(Campaign, campaign.source_campaign_id)
    if source is None:
        raise AppError(404, "source_campaign_not_found", "Source campaign not found.")
    input_version = session.exec(
        select(CampaignInputVersion)
        .where(col(CampaignInputVersion.campaign_id) == source.id)
        .order_by(col(CampaignInputVersion.version).desc())
    ).first()
    if input_version is None:
        raise AppError(
            409,
            "source_campaign_input_missing",
            "The source campaign has no saved campaign input.",
        )

    source_short_rows = session.exec(
        select(Short, Asset)
        .join(Asset, col(Asset.id) == col(Short.asset_id))
        .where(
            col(Short.campaign_id) == source.id,
            col(Asset.organization_id) == campaign.organization_id,
        )
        .order_by(col(Short.date), col(Short.id))
    ).all()
    if not source_short_rows:
        raise AppError(
            422,
            "source_campaign_shorts_missing",
            "The source campaign needs at least one short to generate country versions.",
        )
    if any(
        asset.processing_status != AssetProcessingStatus.READY
        for _, asset in source_short_rows
    ):
        raise AppError(
            409,
            "source_short_not_ready",
            "One or more campaign shorts are still uploading or processing.",
        )

    source_country = session.get(Country, input_version.source_country_code)
    source_language = session.get(Language, input_version.source_language_code)
    target_country = session.get(Country, country_code)
    if target_country is None:
        raise AppError(404, "target_country_not_found", "Target country not found.")
    products = session.exec(
        select(Product.name, Product.description)
        .join(CampaignProduct, col(CampaignProduct.product_id) == col(Product.id))
        .where(col(CampaignProduct.campaign_id) == source.id)
        .order_by(col(Product.name))
    ).all()

    saved_draft = None
    if all(
        value
        for value in (
            result.target_language_name,
            result.target_language_code,
            result.headline,
            result.body,
            result.call_to_action,
            result.rationale,
        )
    ):
        saved_draft = LocalizedCampaignDraft(
            language_name=result.target_language_name or "",
            language_code=result.target_language_code or "",
            headline=result.headline or "",
            body=result.body or "",
            call_to_action=result.call_to_action or "",
            rationale=result.rationale or "",
        )

    if not result.target_language_code or not result.target_language_name:
        language = _default_target_language(session, country_code)
        if language is not None:
            result.target_language_code = result.target_language_code or language[0]
            result.target_language_name = result.target_language_name or language[1]

    result.status = CampaignCountryGenerationStatus.RUNNING
    result.error_message = None
    result.updated_at = datetime.now(UTC)
    session.add(result)
    session.commit()
    short_generations = CampaignInternationalizationRepository(
        session
    ).ensure_short_generations(
        campaign.id,
        country_code,
        [short for short, _ in source_short_rows],
    )
    short_generation_by_source = {
        item.source_short_id: item for item in short_generations
    }
    country_shorts: list[CountryShortInput] = []
    for short, asset in source_short_rows:
        generation = short_generation_by_source[short.id]
        saved_short_draft = None
        if all(
            (generation.localized_name, generation.voiceover_text, generation.rationale)
        ):
            saved_short_draft = LocalizedShortDraft(
                localized_name=generation.localized_name or "",
                voiceover_text=generation.voiceover_text or "",
                rationale=generation.rationale or "",
            )
        country_shorts.append(
            CountryShortInput(
                source_short_id=short.id,
                name=short.name,
                date=short.date,
                transcript=short.transcript,
                storage_key=asset.storage_key,
                generation_id=generation.id,
                status=generation.status,
                saved_draft=saved_short_draft,
            )
        )
    icp = session.exec(
        select(ICP).where(col(ICP.organization_id) == campaign.organization_id)
    ).first()
    audience_snapshot = (
        AudienceSnapshot(
            icp_name=icp.name,
            age_min=icp.age_min,
            age_max=icp.age_max,
            minors_share=icp.minors_share,
            group_types=[str(item) for item in (icp.group_types or [])],
            payer=str(icp.payer.value if hasattr(icp.payer, "value") else icp.payer),
        )
        if icp is not None
        else None
    )
    brand = session.exec(
        select(Brand).where(col(Brand.organization_id) == campaign.organization_id)
    ).first()
    org_prohibited_terms: list[str] = []
    if brand is not None and isinstance(brand.voice, dict):
        raw_terms = brand.voice.get("prohibitions") or brand.voice.get(
            "forbidden_terms"
        )
        if isinstance(raw_terms, list):
            org_prohibited_terms = [
                str(item) for item in raw_terms if str(item).strip()
            ]

    return CountryGenerationInput(
        campaign_id=campaign.id,
        organization_id=campaign.organization_id,
        organization_owner_id=organization.user_id,
        original_text=input_version.original_text,
        source_country_name=source_country.name if source_country else "unknown",
        source_country_code=input_version.source_country_code,
        source_language_name=source_language.name if source_language else "unknown",
        source_language_code=input_version.source_language_code,
        objective=input_version.objective.value,
        product_context=[f"{name}: {description}" for name, description in products],
        target_country_code=target_country.alpha2_code,
        target_country_name=target_country.name,
        target_language_code=result.target_language_code,
        target_language_name=result.target_language_name,
        shorts=country_shorts,
        generation_id=result.id,
        saved_draft=saved_draft,
        campaign_start_date=campaign.start_date or source.start_date,
        campaign_end_date=campaign.end_date or source.end_date,
        audience=audience_snapshot,
        org_prohibited_terms=org_prohibited_terms,
    )


# --------------------------------------------------------------------------- #
# Pipeline execution (shared by the country job, resume job and operator script)
# --------------------------------------------------------------------------- #


@dataclass
class RunOutcome:
    run_id: UUID | None
    short_id: UUID | None
    status: str
    stage: str | None = None
    error_code: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


def _ai_client() -> AIClient:
    inner = build_client(settings.AI_PROVIDER, _chat_api_key())
    return FallbackAIClient(inner, configured_fallback_models(settings.AI_MODEL))


def run_input_for_short(
    base: CountryGenerationInput, short: CountryShortInput | None
) -> CountryGenerationInput:
    """Stable per-run input: one focus Short, volatile job fields normalized.

    ``create_or_get_run`` hashes this input, so per-job values (short statuses,
    legacy saved drafts) are fixed here; retries and re-queues then reuse the
    same run instead of repeating N01-N12.
    """
    shorts = (
        [
            short.model_copy(
                update={
                    "status": CampaignCountryGenerationStatus.PENDING,
                    "saved_draft": None,
                }
            )
        ]
        if short is not None
        else []
    )
    return base.model_copy(
        update={
            "shorts": shorts,
            "focus_short_id": short.source_short_id if short is not None else None,
            "saved_draft": None,
        }
    )


def _verdict(payload: dict[str, Any] | None) -> str | None:
    """A node's verdict: N17 keeps it in ``overall_status``, others in ``status``."""
    value = (payload or {}).get("overall_status", (payload or {}).get("status"))
    return value if isinstance(value, str) else None


def _classify(state: CampaignGenerationState) -> tuple[WorkflowStatus, str | None]:
    """Map the final graph state to a run status and safe error code."""
    errors = state.get("stage_errors") or {}
    stage = state.get("current_stage")
    if errors:
        node_id, code = next(iter(sorted(errors.items())))
        if code in GATE_REJECTION_CODES:
            return WorkflowStatus.PAUSED, code
        return WorkflowStatus.FAILED, f"{node_id}:{code}"[:64]
    if stage in AWAITING_STAGES:
        return WorkflowStatus.PAUSED, stage
    outputs = state.get("node_outputs") or {}
    if has_video(state):
        if stage == "N26":
            return WorkflowStatus.SUCCEEDED, None
    elif stage in {"N17", "N18"} and all(
        _verdict(outputs.get(node_id)) not in {"blocked", "strategy_change_required"}
        for node_id in ("N17", "N18")
    ):
        return WorkflowStatus.SUCCEEDED, None
    last_status = _verdict(outputs.get(stage or ""))
    suffix = last_status if isinstance(last_status, str) and last_status else "blocked"
    return WorkflowStatus.FAILED, f"{stage or 'pipeline'}_{suffix}"[:64]


async def _execute_run(
    run_id: UUID, initial_state: CampaignGenerationState, ai: AIClient
) -> RunOutcome:
    """Lease the run, invoke the graph from ``initial_state`` and record status."""
    lease_owner = f"campaign-run:{uuid.uuid4()}"
    with Session(engine) as session:
        persistence = WorkflowPersistence(session)
        run = persistence.get_run(run_id)
        focus = (run.snapshot or {}).get("focus_short_id")
        short_id = UUID(focus) if focus else None
        if not persistence.acquire_lease(
            run,
            owner=lease_owner,
            lease_seconds=settings.CAMPAIGN_WORKFLOW_LEASE_SECONDS,
        ):
            return RunOutcome(run.id, short_id, "skipped", error_code="run_leased")
        RUN_WORK_ROOT.mkdir(parents=True, exist_ok=True)
        work_dir = Path(tempfile.mkdtemp(prefix=f"{run.id}-", dir=RUN_WORK_ROOT))
        try:
            gemini_key = settings.GEMINI_API_KEY
            deps = CampaignGraphDeps(
                session=session,
                persistence=persistence,
                run=run,
                ai=ai,
                ai_provider=settings.AI_PROVIDER,
                ai_model=settings.AI_MODEL,
                gemini_api_key=(
                    gemini_key.get_secret_value() if gemini_key is not None else None
                )
                or None,
                storage=get_storage_service(),
                prompts=FileCampaignGenerationPromptService(),
                work_dir=work_dir,
            )
            graph = build_campaign_generation_graph(deps)
            final_state: CampaignGenerationState = await graph.ainvoke(
                initial_state, {"recursion_limit": RECURSION_LIMIT}
            )
            status, code = _classify(final_state)
        except Exception as exc:
            session.rollback()
            code = exc.code if isinstance(exc, AppError) else "pipeline_exception"
            logger.error(
                "Campaign workflow run failed run=%s code=%s",
                run_id,
                code,
                exc_info=True,
            )
            status, final_state = WorkflowStatus.FAILED, CampaignGenerationState()
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)
        # A node's DB error is caught by the graph guard, which can leave the
        # shared session in a failed-flush state; reset before recording status
        # so the lease is always released.
        session.rollback()
        try:
            run = persistence.get_run(run_id)
            persistence.set_run_status(
                run,
                status,
                finished=status in (WorkflowStatus.SUCCEEDED, WorkflowStatus.FAILED),
            )
        finally:
            persistence.release_lease(persistence.get_run(run_id))
        return RunOutcome(
            run_id,
            short_id,
            status.value,
            stage=final_state.get("current_stage"),
            error_code=code,
            details={"stage_errors": dict(final_state.get("stage_errors") or {})},
        )


def _latest_copy_payload(outputs: dict[str, dict[str, Any]]) -> dict[str, Any]:
    revised = (outputs.get("N18") or {}).get("revised_copy")
    if isinstance(revised, dict) and revised:
        return revised
    return outputs.get("N14") or {}


def _validated[T: (LocalizedCampaignDraft, LocalizedShortDraft)](
    model: type[T], value: object
) -> T | None:
    if not isinstance(value, dict):
        return None
    try:
        return model.model_validate(value)
    except ValidationError:
        return None


def _apply_run_results(run_id: UUID) -> None:
    """Write a finished/paused/failed run back to the country + Short rows."""
    with Session(engine) as session:
        store = WorkflowPersistence(session)
        run = store.get_run(run_id)
        generation = session.get(CampaignCountryGeneration, run.generation_id)
        if generation is None or not _campaign_is_live(session, generation.campaign_id):
            return
        snapshot = CountryGenerationInput.model_validate(run.snapshot)
        short_input = snapshot.shorts[0] if snapshot.shorts else None
        short_row = (
            session.get(CampaignShortGeneration, short_input.generation_id)
            if short_input is not None
            else None
        )
        now = datetime.now(UTC)
        if run.status == WorkflowStatus.SUCCEEDED:
            outputs = {
                node_id: dict(artifact.payload or {})
                for node_id, artifact in store.latest_artifacts_by_node(run.id).items()
            }
            copy = _latest_copy_payload(outputs)
            campaign_draft = _validated(
                LocalizedCampaignDraft, copy.get("legacy_campaign_draft")
            )
            if campaign_draft is not None and not generation.headline:
                generation.target_language_name = campaign_draft.language_name
                generation.target_language_code = campaign_draft.language_code
                generation.headline = campaign_draft.headline
                generation.body = campaign_draft.body
                generation.call_to_action = campaign_draft.call_to_action
                generation.rationale = campaign_draft.rationale
                generation.updated_at = now
                session.add(generation)
            if short_row is not None:
                short_draft = _validated(
                    LocalizedShortDraft, copy.get("legacy_short_draft")
                )
                if short_draft is not None:
                    short_row.localized_name = short_draft.localized_name
                    short_row.voiceover_text = short_draft.voiceover_text
                    short_row.rationale = short_draft.rationale
                else:
                    # Minimal-change runs (music reels) carry no voiceover, so
                    # no legacy Short draft: keep the localized title anyway.
                    title = str(copy.get("short_title") or "").strip()
                    if title:
                        short_row.localized_name = title[:255]
                    rationale = str(copy.get("rationale") or "").strip()
                    if rationale:
                        short_row.rationale = rationale[:2000]
                video_id = render_asset_id(outputs.get("N24")) or render_asset_id(
                    outputs.get("N21")
                )
                asset = (
                    session.exec(
                        select(Asset).where(
                            col(Asset.id) == UUID(str(video_id)),
                            col(Asset.organization_id) == run.organization_id,
                            col(Asset.kind) == AssetKind.VIDEO,
                        )
                    ).first()
                    if video_id is not None
                    else None
                )
                if asset is None:
                    short_row.status = CampaignCountryGenerationStatus.FAILED
                    short_row.error_message = "final_video_missing"
                else:
                    short_row.video_asset_id = asset.id
                    short_row.status = CampaignCountryGenerationStatus.READY
                    short_row.error_message = None
        elif short_row is not None and run.status == WorkflowStatus.PAUSED:
            short_row.status = CampaignCountryGenerationStatus.RUNNING
            short_row.error_message = None
        elif short_row is not None and run.status == WorkflowStatus.FAILED:
            short_row.status = CampaignCountryGenerationStatus.FAILED
            short_row.error_message = _last_run_error(store, run) or "generation_failed"
        if short_row is not None:
            short_row.updated_at = now
            session.add(short_row)
        session.commit()


def _last_run_error(store: WorkflowPersistence, run: CampaignWorkflowRun) -> str | None:
    for attempt in reversed(store.list_attempts(run.id)):
        if attempt.error and attempt.error.get("code"):
            return f"{attempt.node_id}:{attempt.error['code']}"[:64]
    return None


def _refresh_country_status(generation_id: UUID) -> CampaignCountryGenerationStatus:
    """Derive the country status from its Short rows (or its text-only run)."""
    with Session(engine) as session:
        generation = session.get(CampaignCountryGeneration, generation_id)
        if generation is None:
            return CampaignCountryGenerationStatus.FAILED
        shorts = session.exec(
            select(CampaignShortGeneration).where(
                col(CampaignShortGeneration.campaign_id) == generation.campaign_id,
                col(CampaignShortGeneration.country_code) == generation.country_code,
            )
        ).all()
        statuses = [row.status for row in shorts]
        if not statuses:
            run = WorkflowPersistence(session).find_run_for_short(generation.id, None)
            run_status = run.status if run is not None else WorkflowStatus.FAILED
            statuses = [
                {
                    WorkflowStatus.SUCCEEDED: CampaignCountryGenerationStatus.READY,
                    WorkflowStatus.FAILED: CampaignCountryGenerationStatus.FAILED,
                }.get(run_status, CampaignCountryGenerationStatus.RUNNING)
            ]
        if all(item == CampaignCountryGenerationStatus.READY for item in statuses):
            status = CampaignCountryGenerationStatus.READY
            error = None
        elif any(
            item
            in (
                CampaignCountryGenerationStatus.RUNNING,
                CampaignCountryGenerationStatus.PENDING,
            )
            for item in statuses
        ):
            status = CampaignCountryGenerationStatus.RUNNING
            error = None
        else:
            status = CampaignCountryGenerationStatus.FAILED
            error = "campaign_short_generation_failed"
        if _campaign_is_live(session, generation.campaign_id):
            generation.status = status
            generation.error_message = error
            generation.updated_at = datetime.now(UTC)
            session.add(generation)
            session.commit()
        return status


def _set_short_generation_status(
    generation_id: UUID,
    status: CampaignCountryGenerationStatus,
    error_message: str | None = None,
) -> None:
    with Session(engine) as session:
        generation = session.get(CampaignShortGeneration, generation_id)
        if generation is None or not _campaign_is_live(session, generation.campaign_id):
            return
        generation.status = status
        generation.error_message = error_message
        generation.updated_at = datetime.now(UTC)
        session.add(generation)
        session.commit()


# --------------------------------------------------------------------------- #
# Cultural risk + calendar fit guardrails
# --------------------------------------------------------------------------- #


def _cultural_service() -> CulturalRiskService:
    detector: LlmCulturalCandidateDetector | None = None
    try:
        detector = LlmCulturalCandidateDetector(
            provider=settings.AI_PROVIDER,
            api_key=_chat_api_key(),
            model=settings.AI_MODEL,
        )
    except AppError:
        detector = None
    return CulturalRiskService(detector=detector)


async def _assess_campaign_guardrails(
    generation_input: CountryGenerationInput,
    *,
    draft: LocalizedCampaignDraft | None = None,
) -> GuardrailBundle:
    segments: list[dict[str, object]] = [
        {"scope": "campaign_copy", "text": generation_input.original_text}
    ]
    if draft is not None:
        segments.extend(
            {"scope": "campaign_copy", "text": text}
            for text in (draft.headline, draft.body, draft.call_to_action)
        )
    language_code = (
        draft.language_code if draft else generation_input.target_language_code
    )
    cultural_risk = await _cultural_service().assess(
        country_code=generation_input.target_country_code,
        country_name=generation_input.target_country_name,
        language_code=language_code,
        event_format=generation_input.event_format,
        segments=segments,
        org_prohibited_terms=generation_input.org_prohibited_terms,
    )
    calendar_fit = await CalendarFitService().assess(
        country_code=generation_input.target_country_code,
        start_date=generation_input.campaign_start_date,
        end_date=generation_input.campaign_end_date,
        event_format=generation_input.event_format,
        audience=generation_input.audience,
        language_code=language_code,
    )
    overall_status = (
        "blocked"
        if cultural_risk.status == "blocked"
        else "review_required"
        if cultural_risk.status == "review_required"
        or calendar_fit.status in {"review_required", "conflict_detected", "unknown"}
        else "clear"
    )
    return GuardrailBundle(
        country_code=generation_input.target_country_code,
        overall_status=overall_status,  # type: ignore[arg-type]
        cultural_risk=cultural_risk,
        calendar_fit=calendar_fit,
        input_hash=canonical_hash(
            {
                "generation_input": generation_input.model_dump(mode="json"),
                "draft": draft.model_dump(mode="json") if draft else None,
            }
        ),
        evaluated_at=datetime.now(UTC),
    )


async def _assess_short_cultural_risk(
    generation_input: CountryGenerationInput,
    source_short: CountryShortInput,
    *,
    draft: LocalizedShortDraft | None = None,
) -> CulturalRiskAssessment:
    segments: list[dict[str, object]] = []
    if source_short.transcript:
        segments.append(
            {
                "scope": "short_transcript",
                "short_id": str(source_short.source_short_id),
                "text": source_short.transcript,
            }
        )
    if draft is not None:
        segments.append(
            {
                "scope": "short_voiceover",
                "short_id": str(source_short.source_short_id),
                "text": f"{draft.localized_name}\n{draft.voiceover_text}",
            }
        )
    return await _cultural_service().assess(
        country_code=generation_input.target_country_code,
        country_name=generation_input.target_country_name,
        language_code=generation_input.target_language_code,
        event_format=generation_input.event_format,
        segments=segments,
        org_prohibited_terms=generation_input.org_prohibited_terms,
    )


def _persist_guardrails(
    run_id: UUID,
    bundle: GuardrailBundle,
    short_id: UUID | None,
    short_risk: CulturalRiskAssessment | None,
) -> tuple[dict[str, UUID], dict[str, dict[str, Any]]]:
    """Save the guardrail artifacts on the run; return state seeds for them."""
    artifact_ids: dict[str, UUID] = {}
    payloads: dict[str, dict[str, Any]] = {}
    with Session(engine) as session:
        persistence = WorkflowPersistence(session)
        run = persistence.get_run(run_id)
        evidence = [
            {"kind": "source", "reference_id": eid, "content_hash": None}
            for finding in bundle.cultural_risk.findings
            for eid in finding.evidence_ids
        ] + [
            {"kind": "source", "reference_id": eid, "content_hash": None}
            for sig in bundle.calendar_fit.signals
            for eid in sig.evidence_ids
        ]
        attempt = persistence.begin_attempt(
            run=run, node_id=CAMPAIGN_GUARDRAIL_NODE, input_hash=bundle.input_hash
        )
        payload = bundle.model_dump(mode="json")
        artifact = persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload=payload,
            schema_version=bundle.schema_version,
            evidence=evidence,
            warnings=bundle.cultural_risk.warnings + bundle.calendar_fit.warnings,
            prompt_id=bundle.cultural_risk.prompt_id,
            prompt_hash=bundle.cultural_risk.prompt_hash,
        )
        artifact_ids[CAMPAIGN_GUARDRAIL_NODE] = artifact.id
        payloads[CAMPAIGN_GUARDRAIL_NODE] = payload
        if short_id is not None and short_risk is not None:
            node_id = short_guardrail_node(short_id)
            short_payload = short_risk.model_dump(mode="json")
            s_attempt = persistence.begin_attempt(
                run=run, node_id=node_id, input_hash=canonical_hash(short_payload)
            )
            s_artifact = persistence.save_artifact(
                run=run,
                attempt=s_attempt,
                payload=short_payload,
                schema_version=short_risk.schema_version,
                warnings=short_risk.warnings,
                prompt_id=short_risk.prompt_id,
                prompt_hash=short_risk.prompt_hash,
            )
            artifact_ids[node_id] = s_artifact.id
            payloads[node_id] = short_payload
    return artifact_ids, payloads


async def _pre_run_guardrails(
    run_id: UUID, run_input: CountryGenerationInput, short: CountryShortInput | None
) -> tuple[dict[str, UUID], dict[str, dict[str, Any]]]:
    """Assess the source copy, calendar and focus Short before the run.

    The results reach N14 (prohibitions to avoid) and N17/N18 (status
    escalation) through ``node_outputs``; a block surfaces as an N17 blocked
    evaluation, so the run's normal gates and error codes apply.
    """
    bundle = await _assess_campaign_guardrails(run_input)
    short_risk = (
        await _assess_short_cultural_risk(run_input, short)
        if short is not None
        else None
    )
    return _persist_guardrails(
        run_id,
        bundle,
        short.source_short_id if short is not None else None,
        short_risk,
    )


async def _post_run_guardrails(run_id: UUID) -> bool:
    """Re-assess the localized copy once it exists; True when it is blocked.

    Runs once per copy artifact (skipped when the newest guardrail artifact is
    newer than the newest N14/N18 copy), so resumes do not repeat it.
    """
    with Session(engine) as session:
        store = WorkflowPersistence(session)
        run = store.get_run(run_id)
        latest = store.latest_artifacts_by_node(run.id)
        copy_rows = [latest[node] for node in ("N18", "N14") if node in latest]
        if not copy_rows:
            return False
        newest_copy = max(row.created_at for row in copy_rows)
        guard = latest.get(CAMPAIGN_GUARDRAIL_NODE)
        if guard is not None and guard.created_at >= newest_copy:
            return (guard.payload or {}).get("overall_status") == "blocked" or any(
                (row.payload or {}).get("status") == "blocked"
                for node, row in latest.items()
                if node.startswith("localize_short_guardrails:")
                and row.created_at >= newest_copy
            )
        outputs = {node: dict(row.payload or {}) for node, row in latest.items()}
        snapshot = CountryGenerationInput.model_validate(run.snapshot)
    copy = _latest_copy_payload(outputs)
    campaign_draft = _validated(
        LocalizedCampaignDraft, copy.get("legacy_campaign_draft")
    )
    short_draft = _validated(LocalizedShortDraft, copy.get("legacy_short_draft"))
    if campaign_draft is None and short_draft is None:
        return False
    bundle = await _assess_campaign_guardrails(snapshot, draft=campaign_draft)
    short = snapshot.shorts[0] if snapshot.shorts else None
    short_risk = (
        await _assess_short_cultural_risk(snapshot, short, draft=short_draft)
        if short is not None
        else None
    )
    _persist_guardrails(
        run_id,
        bundle,
        short.source_short_id if short is not None else None,
        short_risk,
    )
    return bundle.overall_status == "blocked" or (
        short_risk is not None and short_risk.status == "blocked"
    )


def _block_short_for_cultural_risk(run_id: UUID) -> None:
    with Session(engine) as session:
        run = WorkflowPersistence(session).get_run(run_id)
        snapshot = CountryGenerationInput.model_validate(run.snapshot)
    if snapshot.shorts:
        _set_short_generation_status(
            snapshot.shorts[0].generation_id,
            CampaignCountryGenerationStatus.FAILED,
            "cultural_risk_blocked",
        )


async def _apply_post_run_guardrails(run_id: UUID) -> None:
    """Post-run check after results are applied; failures only log."""
    try:
        blocked = await _post_run_guardrails(run_id)
    except Exception:
        logger.warning(
            "Cultural/calendar post-run guardrails failed run=%s",
            run_id,
            exc_info=True,
        )
        return
    if blocked:
        _block_short_for_cultural_risk(run_id)


def _campaign_is_live(session: Session, campaign_id: UUID) -> bool:
    campaign = session.get(Campaign, campaign_id)
    if campaign is None or campaign.source_campaign_id is None:
        return False
    organization = session.get(Organization, campaign.organization_id)
    return (
        organization is not None and organization.deletion_state == DeletionState.ACTIVE
    )


async def _run_short(
    base: CountryGenerationInput, short: CountryShortInput | None, ai: AIClient
) -> RunOutcome:
    run_input = run_input_for_short(base, short)
    short_id = short.source_short_id if short is not None else None
    with Session(engine) as session:
        persistence = WorkflowPersistence(session)
        existing = persistence.find_run_for_short(base.generation_id, short_id)
        if existing is not None and existing.status == WorkflowStatus.PAUSED:
            # A human gate owns this run; the resume job continues it.
            return RunOutcome(
                existing.id, short_id, "paused", error_code="awaiting_gate"
            )
        run = persistence.create_or_get_run(run_input)
        run_id = run.id
        if run.status == WorkflowStatus.SUCCEEDED:
            outcome = RunOutcome(run_id, short_id, "succeeded", stage="reused")
        else:
            outcome = None
    if outcome is None:
        if short is not None:
            _set_short_generation_status(
                short.generation_id, CampaignCountryGenerationStatus.RUNNING
            )
        try:
            guard_ids, guard_outputs = await _pre_run_guardrails(
                run_id, run_input, short
            )
        except Exception:
            logger.warning(
                "Cultural/calendar pre-run guardrails failed run=%s",
                run_id,
                exc_info=True,
            )
            guard_ids, guard_outputs = {}, {}
        outcome = await _execute_run(
            run_id,
            {
                "generation_input": run_input,
                "workflow_run_id": run_id,
                "workflow_artifact_ids": guard_ids,
                "node_outputs": guard_outputs,
                "stage_errors": {},
                "revision_count": 0,
                "rerender_count": 0,
            },
            ai,
        )
    if outcome.status != "skipped":
        _apply_run_results(run_id)
        await _apply_post_run_guardrails(run_id)
    return outcome


async def run_country_pipeline(
    campaign_id: str,
    country_code: str,
    *,
    short_ids: set[UUID] | None = None,
) -> list[RunOutcome]:
    """Run every source Short of a country through the composed graph."""
    campaign_uuid = UUID(campaign_id)
    generation_input: CountryGenerationInput | None = None
    try:
        with Session(engine) as session:
            generation_input = _load_generation_input(
                session, campaign_uuid, country_code.upper()
            )
        if generation_input is None:
            return []
        ai = _ai_client()
        targets: list[CountryShortInput | None] = [
            short
            for short in generation_input.shorts
            if short.status != CampaignCountryGenerationStatus.READY
            and (short_ids is None or short.source_short_id in short_ids)
        ]
        if not generation_input.shorts:
            targets = [None]
        outcomes = [await _run_short(generation_input, short, ai) for short in targets]
        status = _refresh_country_status(generation_input.generation_id)
        logger.info(
            "Campaign country pipeline campaign=%s country=%s status=%s runs=%s",
            campaign_id,
            country_code,
            status.value,
            [(str(item.run_id), item.status, item.error_code) for item in outcomes],
        )
        return outcomes
    except Exception as exc:
        code = exc.code if isinstance(exc, AppError) else "generation_failed"
        with Session(engine) as session:
            generation = (
                session.get(CampaignCountryGeneration, generation_input.generation_id)
                if generation_input is not None
                else session.exec(
                    select(CampaignCountryGeneration).where(
                        col(CampaignCountryGeneration.campaign_id) == campaign_uuid,
                        col(CampaignCountryGeneration.country_code)
                        == country_code.upper(),
                    )
                ).first()
            )
            if generation is not None:
                generation.status = CampaignCountryGenerationStatus.FAILED
                generation.error_message = code
                generation.updated_at = datetime.now(UTC)
                session.add(generation)
                session.commit()
        logger.error(
            "Campaign country generation failed campaign=%s country=%s code=%s",
            campaign_id,
            country_code,
            code,
            exc_info=True,
        )
        raise


async def resume_workflow_run(run_id: UUID) -> RunOutcome:
    """Continue a paused run from its approved gate (N13 or N25)."""
    with Session(engine) as session:
        store = WorkflowGateStore(session)
        run = store.get_run(run_id)
        generation = session.get(CampaignCountryGeneration, run.generation_id)
        focus = (run.snapshot or {}).get("focus_short_id")
        short_id = UUID(focus) if focus else None
        if generation is None or not _campaign_is_live(session, generation.campaign_id):
            return RunOutcome(
                run.id, short_id, "skipped", error_code="campaign_inactive"
            )
        if run.status not in (WorkflowStatus.PAUSED, WorkflowStatus.RUNNING):
            return RunOutcome(
                run.id, short_id, "skipped", error_code=f"run_{run.status}"
            )
        plan = plan_resume(store, run)
        if plan.entry is None:
            return RunOutcome(run.id, short_id, "skipped", error_code=plan.reason)
        state = hydrate_state(store, run, plan.entry)
        generation_id = run.generation_id
    outcome = await _execute_run(run_id, state, _ai_client())
    if outcome.status != "skipped":
        _apply_run_results(run_id)
        await _apply_post_run_guardrails(run_id)
        _refresh_country_status(generation_id)
    return outcome


# --------------------------------------------------------------------------- #
# Taskiq entry points
# --------------------------------------------------------------------------- #


@broker.task(
    task_name="campaign_internationalization.generate_country",
    retry_on_error=False,
)
async def generate_internationalized_country(outbox_id: str) -> None:
    parsed_id = UUID(outbox_id)
    with Session(engine) as session:
        job = claim_country_job(session, outbox_id=parsed_id)
    if job is None:
        return

    campaign_id = str(job.payload.get("campaign_id", ""))
    country_code = str(job.payload.get("country_code", "")).upper()
    try:
        parsed_campaign_id = UUID(campaign_id)
    except ValueError:
        parsed_campaign_id = None
    if parsed_campaign_id is None or len(country_code) != 2:
        with Session(engine) as session:
            fail_country_job(session, parsed_id, error_code="outbox_payload_invalid")
        return

    try:
        with Session(engine) as session:
            generation = session.get(CampaignCountryGeneration, job.generation_id)
            campaign = session.get(Campaign, job.campaign_id)
            organization = (
                session.get(Organization, campaign.organization_id)
                if campaign is not None
                else None
            )
            if (
                parsed_campaign_id != job.campaign_id
                or generation is None
                or generation.campaign_id != job.campaign_id
                or generation.country_code != country_code
                or campaign is None
                or organization is None
                or organization.id != job.organization_id
            ):
                cancel_country_job(session, parsed_id, reason="campaign_deleted")
                return
            if organization.deletion_state != DeletionState.ACTIVE:
                cancel_country_job(session, parsed_id, reason="organization_inactive")
                return
        await run_country_pipeline(campaign_id, country_code)
    except Exception as exc:
        code = exc.code if isinstance(exc, AppError) else "generation_failed"
        with Session(engine) as session:
            retrying = fail_country_job(session, parsed_id, error_code=code)
        logger.error(
            "Campaign country outbox job failed campaign=%s country=%s code=%s retrying=%s",
            campaign_id,
            country_code,
            code,
            retrying,
            exc_info=True,
        )
    else:
        with Session(engine) as session:
            finish_country_job(session, parsed_id)


@broker.task(
    task_name=RESUME_TASK_NAME,
    retry_on_error=False,
)
async def resume_campaign_workflow_run(outbox_id: str) -> None:
    """Resume one paused run after a human approval (claimed via the outbox)."""
    parsed_id = UUID(outbox_id)
    with Session(engine) as session:
        job = claim_country_job(session, outbox_id=parsed_id)
    if job is None:
        return
    try:
        run_id = UUID(str(job.payload.get("run_id", "")))
    except ValueError:
        with Session(engine) as session:
            fail_country_job(session, parsed_id, error_code="outbox_payload_invalid")
        return
    try:
        outcome = await resume_workflow_run(run_id)
    except Exception as exc:
        code = exc.code if isinstance(exc, AppError) else "resume_failed"
        with Session(engine) as session:
            retrying = fail_country_job(session, parsed_id, error_code=code)
        logger.error(
            "Campaign workflow resume failed run=%s code=%s retrying=%s",
            run_id,
            code,
            retrying,
            exc_info=True,
        )
        return
    if outcome.status == "skipped" and outcome.error_code == "run_leased":
        with Session(engine) as session:
            fail_country_job(session, parsed_id, error_code="run_leased")
        return
    logger.info(
        "Campaign workflow resumed run=%s status=%s stage=%s code=%s",
        run_id,
        outcome.status,
        outcome.stage,
        outcome.error_code,
    )
    with Session(engine) as session:
        finish_country_job(session, parsed_id)


@broker.task(
    task_name="campaign_internationalization.dispatch_outbox",
    schedule=[{"cron": "*/1 * * * *"}],
    retry_on_error=True,
)
async def dispatch_campaign_country_outbox() -> None:
    with Session(engine) as session:
        # Read plain values while bound: rows expire on commit and would be
        # detached once this session closes.
        jobs = [(job.id, job.task_name) for job in claim_dispatch_batch(session)]
    for job_id, task_name in jobs:
        try:
            if task_name == RESUME_TASK_NAME:
                await resume_campaign_workflow_run.kiq(str(job_id))
            else:
                await generate_internationalized_country.kiq(str(job_id))
        except Exception:
            with Session(engine) as session:
                mark_dispatch_failed(
                    session, job_id, error_code="taskiq_enqueue_failed"
                )
            logger.warning(
                "Campaign outbox dispatch failed outbox_id=%s", job_id, exc_info=True
            )
        else:
            with Session(engine) as session:
                mark_queued(session, job_id)


async def enqueue_country_generation(*, campaign_id: str, country_code: str) -> None:
    with Session(engine) as session:
        queue_country_generation(
            session,
            campaign_id=UUID(campaign_id),
            country_code=country_code,
        )
    # Best-effort immediate wakeup; the scheduled outbox dispatcher recovers
    # if Redis is unavailable after the database commit.
    try:
        await dispatch_campaign_country_outbox.kiq()
    except Exception:
        logger.warning(
            "Campaign outbox wakeup failed campaign=%s country=%s; scheduler will retry",
            campaign_id,
            country_code,
            exc_info=False,
        )
