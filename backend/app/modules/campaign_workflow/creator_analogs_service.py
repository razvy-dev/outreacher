"""Service for M6 source-creator role confirmation, analog discovery, fit scoring, and outreach drafts."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.ai.messages import ChatConfig, Message, build_client
from app.infrastructure.ai.prompts.loader import FileCampaignGenerationPromptService
from app.infrastructure.research.openai_web_search import (
    OpenAIWebSearchClient,
    WebSearchRequest,
)
from app.infrastructure.tasks.campaign_internationalization import (
    _load_generation_input,
    run_input_for_short,
)
from app.infrastructure.workflows.campaign_generation.artifacts import (
    canonical_hash,
)
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowArtifact,
    CampaignWorkflowRun,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
)
from app.modules.campaign_workflow.creator_analogs_schemas import (
    ANALOGY_DISCLAIMER,
    CREATOR_ANALOG_CATEGORIES,
    OUTREACH_REVIEW_NOTE,
    CandidateEvidenceItem,
    CreatorAnalogCategory,
    CreatorAnalogsOverview,
    CreatorCandidateItem,
    CreatorCandidatesPayload,
    CreatorCategoryGroup,
    CreatorDiscoverRequest,
    CreatorScoreCategoryGroup,
    CreatorScoreComponent,
    CreatorScoreEntry,
    CreatorScoresPayload,
    GenerateOutreachDraftsRequest,
    LinkCreatorLibraryResponse,
    ManualCreatorCandidateRequest,
    OutreachDraftItem,
    OutreachDraftsPayload,
    OutreachDraftUpdateRequest,
    SourceCreatorRoleConfirmRequest,
    SourceCreatorRolePayload,
    SourceRoleCategory,
    SourceRoleEvidenceItem,
    TargetCountryPopularity,
)
from app.modules.creators.models import Creator
from app.modules.creators.repository import CreatorRepository
from app.modules.icp.enums import Platform
from app.modules.organization.models import Organization
from app.modules.research.models import SourceRecord
from app.modules.research.service import ResearchService
from app.modules.users.models import User

logger = logging.getLogger(__name__)

NODE_SOURCE_ROLE = "CREATOR_SOURCE_ROLE"
NODE_CANDIDATES = "CREATOR_CANDIDATES"
NODE_SCORES = "CREATOR_SCORES"
NODE_OUTREACH_DRAFTS = "CREATOR_OUTREACH_DRAFTS"

CATEGORY_LABELS: dict[CreatorAnalogCategory, str] = {
    "singer_musician": "Singers & Musicians",
    "youtuber": "YouTubers",
    "other_public_figure": "Other Locally Well-Known People",
}

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_HANDLE_RE = re.compile(r"@([A-Za-z0-9._]{2,30})")
_FOLLOWER_RE = re.compile(
    r"\b(\d+(?:[.,]\d+)?)\s*(M|K|million|thousand)?\s*(?:followers|subscribers)\b",
    re.IGNORECASE,
)


def _now_utc() -> datetime:
    return datetime.now(UTC)


def _valid_http_url(url: str | None) -> str | None:
    if not url:
        return None
    cleaned = url.strip()
    try:
        parts = urlsplit(cleaned)
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    return cleaned[:2048]


def _normalize_handle(handle: str) -> str:
    cleaned = handle.strip().lstrip("@").lower()
    cleaned = re.sub(r"[^a-z0-9._-]", "", cleaned)
    return cleaned or "unknown"


def _configured_api_key() -> str | None:
    value = {
        "openai": settings.OPENAI_API_KEY,
        "anthropic": settings.ANTHROPIC_API_KEY,
        "gemini": settings.GEMINI_API_KEY,
    }.get(settings.AI_PROVIDER)
    if value is None:
        return None
    secret = value.get_secret_value().strip()
    return secret or None


def _parse_follower_count(text: str) -> int | None:
    match = _FOLLOWER_RE.search(text)
    if not match:
        return None
    raw_num = match.group(1).replace(",", ".")
    try:
        number = float(raw_num)
    except ValueError:
        return None
    unit = (match.group(2) or "").lower()
    if unit in {"m", "million"}:
        return int(number * 1_000_000)
    if unit in {"k", "thousand"}:
        return int(number * 1_000)
    return int(number)


def _infer_platform(url: str) -> Platform:
    host = (urlsplit(url).hostname or "").lower()
    if "youtube.com" in host or "youtu.be" in host:
        return Platform.YOUTUBE
    if "instagram.com" in host:
        return Platform.INSTAGRAM
    if "tiktok.com" in host:
        return Platform.TIKTOK
    if "facebook.com" in host or "fb.com" in host:
        return Platform.FACEBOOK
    return Platform.OTHER


class _SourceRoleLLMOutput(BaseModel):
    creator_name: str | None = None
    creator_handle: str | None = None
    proposed_role: str | None = None
    role_category: SourceRoleCategory = "unknown"
    role_summary: str
    evidence: list[SourceRoleEvidenceItem] = Field(default_factory=list)
    unknown_reason: str | None = None


class _ExtractedCandidateLLM(BaseModel):
    display_name: str
    handle: str
    platform: Platform = Platform.OTHER
    profile_url: str
    work_email: str | None = None
    email_source_url: str | None = None
    email_source_excerpt: str | None = None
    followers_count: int | None = None
    followers_source_url: str | None = None
    target_country_popularity_evidenced: bool = False
    target_country_popularity_summary: str | None = None
    target_country_popularity_urls: list[str] = Field(default_factory=list)
    source_role_fit_notes: str
    source_record_ids: list[str] = Field(default_factory=list)


class _CategoryExtractionLLM(BaseModel):
    candidates: list[_ExtractedCandidateLLM] = Field(default_factory=list)


class _FitAssessmentLLM(BaseModel):
    source_role_fit: CreatorScoreComponent
    content_style: CreatorScoreComponent
    brand_safety: CreatorScoreComponent
    paid_ugc_suitability: Literal["suitable", "unsuitable", "unknown"] = "unknown"
    paid_ugc_basis: str | None = None


class _OutreachDraftLLM(BaseModel):
    subject: str
    body: str
    requested_deliverables: list[str] = Field(default_factory=list)
    paid_usage_rights_terms: str
    personalization_evidence_ids: list[str] = Field(default_factory=list)


class CreatorAnalogsService:
    """Orchestrates M6 source-role confirmation, analog discovery, scoring, and outreach."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.persistence = WorkflowPersistence(session)
        self.prompts = FileCampaignGenerationPromptService()
        self.research = ResearchService(session)
        self.creators = CreatorRepository(session)

    # ------------------------------------------------------------------
    # Synchronous run initialization (when worker queue is unavailable)
    # ------------------------------------------------------------------
    def initialize_runs_for_campaign(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> list[uuid.UUID]:
        campaign = self.session.get(Campaign, campaign_id)
        if campaign is None or campaign.organization_id != organization.id:
            raise AppError(404, "campaign_not_found", "Campaign not found.")
        gens = list(
            self.session.exec(
                select(CampaignCountryGeneration).where(
                    col(CampaignCountryGeneration.campaign_id) == campaign_id,
                )
            ).all()
        )
        run_ids: list[uuid.UUID] = []
        for gen in gens:
            base = _load_generation_input(self.session, campaign_id, gen.country_code)
            if base is None:
                continue
            run_input = run_input_for_short(
                base, base.shorts[0] if base.shorts else None
            )
            run = self.persistence.create_or_get_run(run_input)
            run_ids.append(run.id)
        return run_ids

    # ------------------------------------------------------------------
    # Public read / overview
    # ------------------------------------------------------------------
    def get_overview(
        self, run_id: uuid.UUID, organization: Organization
    ) -> CreatorAnalogsOverview:
        run = self._require_run(run_id, organization)
        snapshot = run.snapshot if isinstance(run.snapshot, dict) else {}

        role_art = self._latest_artifact(run.id, NODE_SOURCE_ROLE)
        cand_art = self._latest_artifact(run.id, NODE_CANDIDATES)
        score_art = self._latest_artifact(run.id, NODE_SCORES)
        draft_art = self._latest_artifact(run.id, NODE_OUTREACH_DRAFTS)

        return CreatorAnalogsOverview(
            run_id=run.id,
            campaign_id=run.campaign_id,
            country_code=run.country_code,
            target_language_code=snapshot.get("target_language_code"),
            source_role=(
                SourceCreatorRolePayload.model_validate(role_art.payload)
                if role_art is not None
                else None
            ),
            source_role_artifact_id=role_art.id if role_art is not None else None,
            candidates=(
                CreatorCandidatesPayload.model_validate(cand_art.payload)
                if cand_art is not None
                else None
            ),
            candidates_artifact_id=cand_art.id if cand_art is not None else None,
            scores=(
                CreatorScoresPayload.model_validate(score_art.payload)
                if score_art is not None
                else None
            ),
            scores_artifact_id=score_art.id if score_art is not None else None,
            outreach_drafts=(
                OutreachDraftsPayload.model_validate(draft_art.payload)
                if draft_art is not None
                else None
            ),
            outreach_drafts_artifact_id=(
                draft_art.id if draft_art is not None else None
            ),
        )

    # ------------------------------------------------------------------
    # Step 1: Extract & confirm source creator role
    # ------------------------------------------------------------------
    async def extract_source_creator_role(
        self,
        run_id: uuid.UUID,
        organization: Organization,
    ) -> SourceCreatorRolePayload:
        run = self._require_run(run_id, organization)
        snapshot = run.snapshot if isinstance(run.snapshot, dict) else {}

        materials_context = self._collect_source_materials(run)
        request_payload = {
            "campaign_id": str(run.campaign_id),
            "source_country_name": snapshot.get("source_country_name"),
            "target_country_name": snapshot.get("target_country_name"),
            "objective": snapshot.get("objective"),
            "materials": materials_context,
        }

        llm_result = await self._run_source_role_llm(request_payload)
        if llm_result is not None:
            status_val: Literal["proposed", "confirmed", "unknown"] = (
                "proposed" if llm_result.proposed_role else "unknown"
            )
            payload = SourceCreatorRolePayload(
                creator_name=llm_result.creator_name,
                creator_handle=llm_result.creator_handle,
                proposed_role=llm_result.proposed_role,
                role_category=llm_result.role_category,
                role_summary=llm_result.role_summary,
                evidence=llm_result.evidence,
                unknown_reason=llm_result.unknown_reason,
                status=status_val,
            )
        else:
            payload = self._fallback_extract_source_role(snapshot, materials_context)

        self._persist_artifact(
            run=run,
            node_id=NODE_SOURCE_ROLE,
            input_obj=request_payload,
            payload=payload.model_dump(mode="json"),
            service_version="creator-source-role-v1",
            prompt_id="campaign_generation.extract_source_creator_role",
        )
        return payload

    def confirm_source_creator_role(
        self,
        run_id: uuid.UUID,
        body: SourceCreatorRoleConfirmRequest,
        organization: Organization,
        current_user: User,
    ) -> SourceCreatorRolePayload:
        run = self._require_run(run_id, organization)
        existing_art = self._latest_artifact(run.id, NODE_SOURCE_ROLE)
        evidence: list[SourceRoleEvidenceItem] = []
        if existing_art is not None:
            existing = SourceCreatorRolePayload.model_validate(existing_art.payload)
            evidence = list(existing.evidence)

        evidence.append(
            SourceRoleEvidenceItem(
                source_label="Human confirmation",
                excerpt=body.confirmation_note
                or f"Confirmed role: {body.proposed_role}",
            )
        )
        payload = SourceCreatorRolePayload(
            creator_name=body.creator_name.strip() if body.creator_name else None,
            creator_handle=(
                _normalize_handle(body.creator_handle) if body.creator_handle else None
            ),
            proposed_role=body.proposed_role.strip(),
            role_category=body.role_category,
            role_summary=body.role_summary.strip(),
            evidence=evidence,
            unknown_reason=None,
            status="confirmed",
            confirmed_by_user_id=current_user.id,
            confirmed_at=_now_utc(),
            confirmation_note=body.confirmation_note,
        )
        self._persist_artifact(
            run=run,
            node_id=NODE_SOURCE_ROLE,
            input_obj=body.model_dump(mode="json"),
            payload=payload.model_dump(mode="json"),
            service_version="creator-source-role-confirm-v1",
            input_artifact_ids=[existing_art.id] if existing_art else None,
        )
        return payload

    # ------------------------------------------------------------------
    # Step 2 & 3: Discover & score target-country analogs
    # ------------------------------------------------------------------
    async def discover_and_score_analogs(
        self,
        run_id: uuid.UUID,
        body: CreatorDiscoverRequest,
        organization: Organization,
        current_user: User,
    ) -> CreatorAnalogsOverview:
        run = self._require_run(run_id, organization)
        role_art, confirmed_role = self._require_confirmed_role(run.id)
        snapshot = run.snapshot if isinstance(run.snapshot, dict) else {}

        # Preserve any manually added candidates from a prior version
        existing_manual: list[CreatorCandidateItem] = []
        prev_cand_art = self._latest_artifact(run.id, NODE_CANDIDATES)
        if prev_cand_art is not None:
            prev_payload = CreatorCandidatesPayload.model_validate(
                prev_cand_art.payload
            )
            for group in prev_payload.categories:
                for cand in group.candidates:
                    if cand.source_origin == "manual":
                        existing_manual.append(cand)

        access_limitations: list[str] = [
            "Direct Instagram/TikTok profile scraping via TLS impersonation is disabled; discovery uses public web search citations and accessible public pages only."
        ]
        discovered_by_cat: dict[CreatorAnalogCategory, list[CreatorCandidateItem]] = {
            cat: [] for cat in CREATOR_ANALOG_CATEGORIES
        }
        for manual in existing_manual:
            discovered_by_cat[manual.category].append(manual)

        filtered_missing_email = 0
        search_unavailable_reason: str | None = None

        target_country_name = str(
            snapshot.get("target_country_name") or run.country_code
        )
        target_language_code = snapshot.get("target_language_code")

        try:
            web_client = OpenAIWebSearchClient(max_calls=3)
            requests = self._build_category_search_requests(
                confirmed_role=confirmed_role,
                country_code=run.country_code,
                country_name=target_country_name,
                language_code=target_language_code,
            )
            results = await web_client.search_many(requests)
            for cat, search_result in zip(
                CREATOR_ANALOG_CATEGORIES, results, strict=True
            ):
                if isinstance(search_result, AppError):
                    access_limitations.append(
                        f"{CATEGORY_LABELS[cat]}: {search_result.message}"
                    )
                    continue
                records = self.research.record_web_citations(
                    current_user=current_user,
                    organization_id=organization.id,
                    result=search_result,
                )
                (
                    extracted,
                    dropped_no_email,
                ) = await self._extract_candidates_for_category(
                    category=cat,
                    records=records,
                    max_items=body.max_candidates_per_category,
                    organization_id=organization.id,
                )
                filtered_missing_email += dropped_no_email
                discovered_by_cat[cat].extend(extracted)
        except AppError as exc:
            search_unavailable_reason = exc.message
            access_limitations.append(f"Public web search unavailable: {exc.message}")
        except Exception as exc:
            logger.warning("Creator analog search failed: %s", exc)
            search_unavailable_reason = (
                "Public web search provider failed to return results."
            )
            access_limitations.append(search_unavailable_reason)

        # Deduplicate within each category by (handle, work_email)
        for cat in CREATOR_ANALOG_CATEGORIES:
            seen: set[tuple[str, str]] = set()
            deduped: list[CreatorCandidateItem] = []
            for item in discovered_by_cat[cat]:
                key = (item.handle.lower(), item.work_email.lower())
                if key in seen:
                    continue
                seen.add(key)
                item.linked_creator_id = self._find_linked_creator_id(
                    organization.id, item
                )
                deduped.append(item)
            discovered_by_cat[cat] = deduped

        total_eligible = sum(len(v) for v in discovered_by_cat.values())
        if search_unavailable_reason is not None and total_eligible == 0:
            status: Literal["ok", "insufficient_evidence", "unavailable"] = (
                "unavailable"
            )
            status_reason = (
                f"Unavailable: {search_unavailable_reason} "
                "Add candidates manually with public business email evidence to proceed."
            )
        elif total_eligible < 3:
            status = "insufficient_evidence"
            status_reason = (
                f"Insufficient evidence: found {total_eligible} contactable candidate(s) "
                f"with a verified public work email (minimum 3 required); "
                f"{filtered_missing_email} candidate(s) excluded for lacking a public work email."
            )
        else:
            status = "ok"
            status_reason = (
                f"Found {total_eligible} contactable candidate(s) across categories "
                f"({filtered_missing_email} excluded for lacking a public work email)."
            )

        candidates_payload = CreatorCandidatesPayload(
            status=status,
            status_reason=status_reason,
            total_eligible=total_eligible,
            filtered_missing_email_count=filtered_missing_email,
            access_limitations=access_limitations,
            categories=[
                CreatorCategoryGroup(
                    category=cat,
                    label=CATEGORY_LABELS[cat],
                    candidates=discovered_by_cat[cat],
                )
                for cat in CREATOR_ANALOG_CATEGORIES
            ],
        )

        scores_payload = await self._score_all_candidates(
            confirmed_role=confirmed_role,
            candidates_payload=candidates_payload,
            snapshot=snapshot,
        )

        evidence_refs = self._collect_evidence_refs(candidates_payload)
        cand_art = self._persist_artifact(
            run=run,
            node_id=NODE_CANDIDATES,
            input_obj={
                "role_artifact_id": str(role_art.id),
                "max_per_category": body.max_candidates_per_category,
            },
            payload=candidates_payload.model_dump(mode="json"),
            service_version="creator-discovery-v1",
            input_artifact_ids=[role_art.id],
            evidence_refs=evidence_refs,
        )
        self._persist_artifact(
            run=run,
            node_id=NODE_SCORES,
            input_obj={"candidates_artifact_id": str(cand_art.id)},
            payload=scores_payload.model_dump(mode="json"),
            service_version="creator-scoring-v1",
            input_artifact_ids=[role_art.id, cand_art.id],
            evidence_refs=evidence_refs,
            prompt_id="campaign_generation.assess_creator_analog_fit",
        )
        return self.get_overview(run_id, organization)

    async def add_manual_candidate(
        self,
        run_id: uuid.UUID,
        body: ManualCreatorCandidateRequest,
        organization: Organization,
    ) -> CreatorAnalogsOverview:
        run = self._require_run(run_id, organization)
        role_art, confirmed_role = self._require_confirmed_role(run.id)
        snapshot = run.snapshot if isinstance(run.snapshot, dict) else {}

        profile_url = _valid_http_url(body.profile_url)
        email_source_url = _valid_http_url(body.email_source_url)
        if profile_url is None or email_source_url is None:
            raise AppError(
                422,
                "invalid_public_url",
                "Profile URL and email source URL must be valid http(s) URLs.",
            )
        if not _EMAIL_RE.fullmatch(body.work_email.strip()):
            raise AppError(
                422,
                "invalid_work_email",
                "A valid public business email address is required.",
            )

        popularity_url = _valid_http_url(body.local_popularity_source_url)
        if body.local_popularity_summary and popularity_url:
            popularity = TargetCountryPopularity(
                status="evidenced",
                summary=body.local_popularity_summary.strip(),
                evidence_urls=[popularity_url],
                unknown_reason=None,
            )
        else:
            popularity = TargetCountryPopularity(
                status="unknown",
                summary=None,
                evidence_urls=[],
                unknown_reason=(
                    "No target-country popularity evidence URL was supplied."
                ),
            )

        followers_url = _valid_http_url(body.followers_source_url)
        candidate = CreatorCandidateItem(
            candidate_id=str(uuid.uuid4()),
            category=body.category,
            display_name=body.display_name.strip(),
            handle=_normalize_handle(body.handle),
            platform=body.platform,
            profile_url=profile_url,
            work_email=body.work_email.strip(),
            email_source_url=email_source_url,
            email_source_excerpt=body.email_source_excerpt,
            followers_count=body.followers_count if followers_url else None,
            followers_source_url=followers_url,
            target_country_popularity=popularity,
            source_role_fit_notes=body.source_role_fit_notes.strip(),
            paid_ugc_suitability="unknown",
            paid_ugc_basis="Manual entry; paid-UGC suitability not yet verified.",
            evidence_source_record_ids=[],
            evidence_items=[],
            source_origin="manual",
        )
        candidate.linked_creator_id = self._find_linked_creator_id(
            organization.id, candidate
        )

        prev_art = self._latest_artifact(run.id, NODE_CANDIDATES)
        if prev_art is not None:
            payload = CreatorCandidatesPayload.model_validate(prev_art.payload)
        else:
            payload = CreatorCandidatesPayload(
                status="insufficient_evidence",
                status_reason="",
                categories=[
                    CreatorCategoryGroup(category=cat, label=CATEGORY_LABELS[cat])
                    for cat in CREATOR_ANALOG_CATEGORIES
                ],
            )

        for group in payload.categories:
            if group.category == candidate.category:
                group.candidates.append(candidate)
                break

        payload.total_eligible = sum(len(g.candidates) for g in payload.categories)
        if payload.total_eligible >= 3:
            payload.status = "ok"
            payload.status_reason = f"Found {payload.total_eligible} contactable candidate(s) across categories."
        else:
            payload.status = "insufficient_evidence"
            payload.status_reason = (
                f"Insufficient evidence: {payload.total_eligible} contactable candidate(s) "
                "recorded (minimum 3 required)."
            )

        scores_payload = await self._score_all_candidates(
            confirmed_role=confirmed_role,
            candidates_payload=payload,
            snapshot=snapshot,
        )
        evidence_refs = self._collect_evidence_refs(payload)
        cand_art = self._persist_artifact(
            run=run,
            node_id=NODE_CANDIDATES,
            input_obj=body.model_dump(mode="json"),
            payload=payload.model_dump(mode="json"),
            service_version="creator-manual-entry-v1",
            input_artifact_ids=[role_art.id],
            evidence_refs=evidence_refs,
        )
        self._persist_artifact(
            run=run,
            node_id=NODE_SCORES,
            input_obj={"candidates_artifact_id": str(cand_art.id)},
            payload=scores_payload.model_dump(mode="json"),
            service_version="creator-scoring-v1",
            input_artifact_ids=[role_art.id, cand_art.id],
            evidence_refs=evidence_refs,
        )
        return self.get_overview(run_id, organization)

    # ------------------------------------------------------------------
    # Link / save candidate to Creator library (no duplicates)
    # ------------------------------------------------------------------
    def link_candidate_to_library(
        self,
        run_id: uuid.UUID,
        candidate_id: str,
        organization: Organization,
    ) -> LinkCreatorLibraryResponse:
        run = self._require_run(run_id, organization)
        cand_art = self._latest_artifact(run.id, NODE_CANDIDATES)
        if cand_art is None:
            raise AppError(
                404, "creator_candidates_not_found", "No creator candidates found."
            )
        payload = CreatorCandidatesPayload.model_validate(cand_art.payload)
        target: CreatorCandidateItem | None = None
        for group in payload.categories:
            for item in group.candidates:
                if item.candidate_id == candidate_id:
                    target = item
                    break
        if target is None:
            raise AppError(404, "creator_candidate_not_found", "Candidate not found.")

        existing_id = self._find_linked_creator_id(organization.id, target)
        already_existed = existing_id is not None
        if existing_id is None:
            creator = Creator(
                organization_id=organization.id,
                platform=target.platform,
                external_id=target.handle[:128],
                username=target.handle[:128],
                display_name=target.display_name[:255],
                profile_url=target.profile_url[:2048],
                followers_count=target.followers_count,
                contact_email=target.work_email[:320],
                category_name=CATEGORY_LABELS[target.category][:128],
                is_paid_ugc_suitable=(
                    True
                    if target.paid_ugc_suitability == "suitable"
                    else False
                    if target.paid_ugc_suitability == "unsuitable"
                    else None
                ),
            )
            saved = self.creators.save(creator)
            existing_id = saved.id

        if target.linked_creator_id != existing_id:
            target.linked_creator_id = existing_id
            self._persist_artifact(
                run=run,
                node_id=NODE_CANDIDATES,
                input_obj={"link_candidate_id": candidate_id},
                payload=payload.model_dump(mode="json"),
                service_version="creator-library-link-v1",
                input_artifact_ids=[cand_art.id],
            )
        return LinkCreatorLibraryResponse(
            candidate_id=candidate_id,
            creator_id=existing_id,
            already_existed=already_existed,
        )

    # ------------------------------------------------------------------
    # Step 4: Personalized outreach drafts (human review only, no send)
    # ------------------------------------------------------------------
    async def generate_outreach_drafts(
        self,
        run_id: uuid.UUID,
        body: GenerateOutreachDraftsRequest,
        organization: Organization,
    ) -> OutreachDraftsPayload:
        run = self._require_run(run_id, organization)
        _, confirmed_role = self._require_confirmed_role(run.id)
        cand_art = self._latest_artifact(run.id, NODE_CANDIDATES)
        if cand_art is None:
            raise AppError(
                409,
                "creator_candidates_required",
                "Discover or add creator candidates before drafting outreach.",
            )
        candidates_payload = CreatorCandidatesPayload.model_validate(cand_art.payload)
        selected_ids = set(body.candidate_ids or [])
        all_candidates = [
            item
            for group in candidates_payload.categories
            for item in group.candidates
            if not selected_ids or item.candidate_id in selected_ids
        ]
        if not all_candidates:
            raise AppError(
                409,
                "no_eligible_candidates",
                "No contactable creator candidates are available for outreach drafts.",
            )

        snapshot = run.snapshot if isinstance(run.snapshot, dict) else {}
        target_language = str(
            snapshot.get("target_language_name")
            or snapshot.get("target_language_code")
            or "English"
        )
        drafts: list[OutreachDraftItem] = []
        for candidate in all_candidates[:9]:
            draft = await self._draft_for_candidate(
                candidate=candidate,
                confirmed_role=confirmed_role,
                snapshot=snapshot,
                target_language=target_language,
            )
            drafts.append(draft)

        payload = OutreachDraftsPayload(
            send_capability_enabled=False,
            review_note=OUTREACH_REVIEW_NOTE,
            drafts=drafts,
        )
        self._persist_artifact(
            run=run,
            node_id=NODE_OUTREACH_DRAFTS,
            input_obj={
                "candidates_artifact_id": str(cand_art.id),
                "candidate_ids": sorted(selected_ids),
            },
            payload=payload.model_dump(mode="json"),
            service_version="creator-outreach-drafts-v1",
            input_artifact_ids=[cand_art.id],
            prompt_id="campaign_generation.draft_creator_outreach",
        )
        return payload

    def update_outreach_draft(
        self,
        run_id: uuid.UUID,
        draft_id: str,
        body: OutreachDraftUpdateRequest,
        organization: Organization,
        current_user: User,
    ) -> OutreachDraftsPayload:
        run = self._require_run(run_id, organization)
        draft_art = self._latest_artifact(run.id, NODE_OUTREACH_DRAFTS)
        if draft_art is None:
            raise AppError(
                404, "outreach_drafts_not_found", "No outreach drafts found for run."
            )
        payload = OutreachDraftsPayload.model_validate(draft_art.payload)
        target: OutreachDraftItem | None = None
        for item in payload.drafts:
            if item.draft_id == draft_id:
                target = item
                break
        if target is None:
            raise AppError(404, "outreach_draft_not_found", "Outreach draft not found.")

        if body.subject is not None:
            target.subject = body.subject.strip()
        if body.body is not None:
            target.body = body.body.strip()
        if body.requested_deliverables is not None:
            target.requested_deliverables = [
                d.strip() for d in body.requested_deliverables if d.strip()
            ]
        if body.paid_usage_rights_terms is not None:
            target.paid_usage_rights_terms = body.paid_usage_rights_terms.strip()
        if body.status is not None:
            target.status = body.status
            if body.status in {"approved", "rejected"}:
                target.decided_by_user_id = current_user.id
                target.decided_at = _now_utc()
        if body.decision_note is not None:
            target.decision_note = body.decision_note.strip() or None
        target.version += 1

        self._persist_artifact(
            run=run,
            node_id=NODE_OUTREACH_DRAFTS,
            input_obj={"draft_id": draft_id, **body.model_dump(mode="json")},
            payload=payload.model_dump(mode="json"),
            service_version="creator-outreach-draft-edit-v1",
            input_artifact_ids=[draft_art.id],
        )
        return payload

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _require_run(
        self, run_id: uuid.UUID, organization: Organization
    ) -> CampaignWorkflowRun:
        run = self.persistence.get_run(run_id)
        if run.organization_id != organization.id:
            raise AppError(
                404, "campaign_workflow_run_not_found", "Workflow run not found."
            )
        return run

    def _latest_artifact(
        self, run_id: uuid.UUID, node_id: str
    ) -> CampaignWorkflowArtifact | None:
        return self.session.exec(
            select(CampaignWorkflowArtifact)
            .where(
                col(CampaignWorkflowArtifact.run_id) == run_id,
                col(CampaignWorkflowArtifact.node_id) == node_id,
            )
            .order_by(
                col(CampaignWorkflowArtifact.created_at).desc(),
                col(CampaignWorkflowArtifact.id).desc(),
            )
        ).first()

    def _require_confirmed_role(
        self, run_id: uuid.UUID
    ) -> tuple[CampaignWorkflowArtifact, SourceCreatorRolePayload]:
        role_art = self._latest_artifact(run_id, NODE_SOURCE_ROLE)
        if role_art is None:
            raise AppError(
                409,
                "source_creator_role_not_confirmed",
                "Extract and confirm the source creator role before searching for analogs.",
            )
        role = SourceCreatorRolePayload.model_validate(role_art.payload)
        if role.status != "confirmed" or not role.proposed_role:
            raise AppError(
                409,
                "source_creator_role_not_confirmed",
                "Confirm or correct the source creator role before searching for analogs.",
            )
        return role_art, role

    def _persist_artifact(
        self,
        *,
        run: CampaignWorkflowRun,
        node_id: str,
        input_obj: dict[str, Any],
        payload: dict[str, Any],
        service_version: str,
        input_artifact_ids: list[uuid.UUID] | None = None,
        evidence_refs: list[dict[str, Any]] | None = None,
        prompt_id: str | None = None,
    ) -> CampaignWorkflowArtifact:
        attempt = self.persistence.begin_attempt(
            run=run,
            node_id=node_id,
            input_hash=canonical_hash(input_obj),
            input_artifact_ids=input_artifact_ids,
            service_version=service_version,
        )
        return self.persistence.save_artifact(
            run=run,
            attempt=attempt,
            payload=payload,
            schema_version="1",
            evidence=evidence_refs,
            provider=settings.AI_PROVIDER if prompt_id else None,
            model_version=settings.AI_MODEL if prompt_id else None,
            prompt_id=prompt_id,
        )

    def _collect_source_materials(self, run: CampaignWorkflowRun) -> dict[str, Any]:
        snapshot = run.snapshot if isinstance(run.snapshot, dict) else {}
        shorts_summary = [
            {
                "name": s.get("name"),
                "transcript": (s.get("transcript") or "")[:1000],
            }
            for s in (snapshot.get("shorts") or [])
            if isinstance(s, dict)
        ]
        n02 = self._latest_artifact(run.id, "N02")
        n03 = self._latest_artifact(run.id, "N03")
        n04 = self._latest_artifact(run.id, "N04")
        return {
            "original_text": str(snapshot.get("original_text") or "")[:3000],
            "product_context": list(snapshot.get("product_context") or [])[:5],
            "shorts": shorts_summary[:4],
            "n02_media_inspection": n02.payload if n02 is not None else None,
            "n03_transcript_ocr": n03.payload if n03 is not None else None,
            "n04_source_strategy": n04.payload if n04 is not None else None,
        }

    async def _run_source_role_llm(
        self, context: dict[str, Any]
    ) -> _SourceRoleLLMOutput | None:
        api_key = _configured_api_key()
        if api_key is None:
            return None
        prompt = self.prompts.load(
            "campaign_generation.extract_source_creator_role", "1.0"
        )
        client = build_client(settings.AI_PROVIDER, api_key)
        try:
            response = await client.chat(
                [Message(role="user", content=str(context))],
                system=prompt.content,
                config=ChatConfig(
                    model=settings.AI_MODEL,
                    temperature=0.1,
                    max_tokens=2000,
                    timeout_s=60,
                    max_retries=0,
                    max_json_retries=1,
                ),
                response_model=_SourceRoleLLMOutput,
            )
        except Exception as exc:
            logger.warning("Source creator role LLM call failed: %s", exc)
            return None
        finally:
            await client.aclose()
        if response.error is not None or not isinstance(response.parsed, dict):
            return None
        try:
            return _SourceRoleLLMOutput.model_validate(response.parsed)
        except Exception:
            return None

    @staticmethod
    def _fallback_extract_source_role(
        snapshot: dict[str, Any], materials: dict[str, Any]
    ) -> SourceCreatorRolePayload:
        text = str(materials.get("original_text") or "")
        handles = _HANDLE_RE.findall(text)
        if handles:
            handle = handles[0]
            return SourceCreatorRolePayload(
                creator_name=None,
                creator_handle=handle,
                proposed_role="Referenced social creator / public personality",
                role_category="other_public_figure",
                role_summary=(
                    f"Handle @{handle} appears in the source campaign brief; "
                    "confirm or refine their exact campaign role before searching."
                ),
                evidence=[
                    SourceRoleEvidenceItem(
                        source_label="Source campaign brief",
                        excerpt=text[:300],
                    )
                ],
                status="proposed",
            )
        return SourceCreatorRolePayload(
            creator_name=None,
            creator_handle=None,
            proposed_role=None,
            role_category="unknown",
            role_summary=(
                "No creator was automatically verified from the source materials "
                f"for {snapshot.get('source_country_name', 'the source market')}. "
                "Enter and confirm the source creator role below to search for analogs."
            ),
            evidence=[
                SourceRoleEvidenceItem(
                    source_label="Source campaign brief",
                    excerpt=text[:300] or "No source brief text provided.",
                )
            ],
            unknown_reason=(
                "No explicit creator reference found or AI provider unavailable."
            ),
            status="unknown",
        )

    @staticmethod
    def _build_category_search_requests(
        *,
        confirmed_role: SourceCreatorRolePayload,
        country_code: str,
        country_name: str,
        language_code: str | None,
    ) -> list[WebSearchRequest]:
        role_desc = confirmed_role.proposed_role or "campaign creator"
        base_terms = tuple(
            part
            for part in (
                country_name,
                role_desc.split()[0] if role_desc else "",
            )
            if part
        )
        queries: list[tuple[CreatorAnalogCategory, str]] = [
            (
                "singer_musician",
                f"{country_name} singers musicians artists public booking contact email {role_desc}",
            ),
            (
                "youtuber",
                f"{country_name} YouTubers content creators business contact email {role_desc}",
            ),
            (
                "other_public_figure",
                f"{country_name} TV presenters athletes public personalities management contact email {role_desc}",
            ),
        ]
        return [
            WebSearchRequest(
                area=f"creator_analog_{cat}",
                query=query[:450],
                country_code=country_code,
                country_name=country_name,
                language_code=language_code,
                category_terms=base_terms,
                require_current_year=False,
            )
            for cat, query in queries
        ]

    async def _extract_candidates_for_category(
        self,
        *,
        category: CreatorAnalogCategory,
        records: list[SourceRecord],
        max_items: int,
        organization_id: uuid.UUID,
    ) -> tuple[list[CreatorCandidateItem], int]:
        if not records:
            return [], 0

        record_by_id = {str(r.id): r for r in records}
        record_summaries = [
            {
                "source_record_id": str(r.id),
                "url": r.url,
                "title": r.title,
                "publisher": r.publisher,
                "excerpt": (r.description or "") or self._latest_excerpt(r),
            }
            for r in records
        ]

        extracted_raw = await self._extract_candidates_with_llm(
            category=category, record_summaries=record_summaries
        )
        if extracted_raw is None:
            extracted_raw = self._deterministic_extract_from_records(record_summaries)

        eligible: list[CreatorCandidateItem] = []
        dropped_no_email = 0
        for raw in extracted_raw[: max_items * 2]:
            email = (raw.work_email or "").strip()
            email_src = _valid_http_url(raw.email_source_url)
            profile_url = _valid_http_url(raw.profile_url)
            if not email or not _EMAIL_RE.fullmatch(email) or email_src is None:
                dropped_no_email += 1
                continue
            if profile_url is None:
                profile_url = email_src

            ev_ids = [sid for sid in raw.source_record_ids if sid in record_by_id] or [
                str(records[0].id)
            ]
            ev_items = [
                CandidateEvidenceItem(
                    source_record_id=sid,
                    url=record_by_id[sid].url,
                    title=record_by_id[sid].title,
                    publisher=record_by_id[sid].publisher,
                    excerpt=self._latest_excerpt(record_by_id[sid])[:400],
                )
                for sid in ev_ids
            ]
            pop_urls = [
                u
                for u in (
                    _valid_http_url(x) for x in raw.target_country_popularity_urls
                )
                if u
            ]
            popularity = (
                TargetCountryPopularity(
                    status="evidenced",
                    summary=raw.target_country_popularity_summary,
                    evidence_urls=pop_urls or [email_src],
                    unknown_reason=None,
                )
                if raw.target_country_popularity_evidenced
                and raw.target_country_popularity_summary
                else TargetCountryPopularity(
                    status="unknown",
                    summary=None,
                    evidence_urls=[],
                    unknown_reason=(
                        "Total followers or general search mention alone do not "
                        "verify target-country popularity."
                    ),
                )
            )
            followers_src = _valid_http_url(raw.followers_source_url)
            candidate = CreatorCandidateItem(
                candidate_id=str(uuid.uuid4()),
                category=category,
                display_name=raw.display_name[:255],
                handle=_normalize_handle(raw.handle),
                platform=raw.platform,
                profile_url=profile_url,
                work_email=email,
                email_source_url=email_src,
                email_source_excerpt=(raw.email_source_excerpt or "")[:300] or None,
                followers_count=raw.followers_count if followers_src else None,
                followers_source_url=followers_src,
                target_country_popularity=popularity,
                source_role_fit_notes=raw.source_role_fit_notes[:1000],
                evidence_source_record_ids=ev_ids,
                evidence_items=ev_items,
                source_origin="public_search",
            )
            candidate.linked_creator_id = self._find_linked_creator_id(
                organization_id, candidate
            )
            eligible.append(candidate)
            if len(eligible) >= max_items:
                break

        return eligible, dropped_no_email

    def _latest_excerpt(self, record: SourceRecord) -> str:
        if record.latest_payload_id is None:
            return ""
        payload = self.research.repository.get_payload(record.latest_payload_id)
        if payload is None:
            return ""
        return payload.excerpt or ""

    async def _extract_candidates_with_llm(
        self,
        *,
        category: CreatorAnalogCategory,
        record_summaries: list[dict[str, Any]],
    ) -> list[_ExtractedCandidateLLM] | None:
        api_key = _configured_api_key()
        if api_key is None:
            return None
        client = build_client(settings.AI_PROVIDER, api_key)
        system_msg = (
            "Extract creator candidates from the supplied public search citations only. "
            "Include work_email ONLY if an explicit email address appears in the excerpt; "
            "never guess or construct email patterns. Set target_country_popularity_evidenced=true "
            "only if the excerpt explicitly evidences popularity in the target country."
        )
        try:
            response = await client.chat(
                [
                    Message(
                        role="user",
                        content=str(
                            {"category": category, "citations": record_summaries}
                        ),
                    )
                ],
                system=system_msg,
                config=ChatConfig(
                    model=settings.AI_MODEL,
                    temperature=0.0,
                    max_tokens=3000,
                    timeout_s=60,
                    max_retries=0,
                    max_json_retries=1,
                ),
                response_model=_CategoryExtractionLLM,
            )
        except Exception:
            return None
        finally:
            await client.aclose()
        if response.error is not None or not isinstance(response.parsed, dict):
            return None
        try:
            return _CategoryExtractionLLM.model_validate(response.parsed).candidates
        except Exception:
            return None

    @staticmethod
    def _deterministic_extract_from_records(
        record_summaries: list[dict[str, Any]],
    ) -> list[_ExtractedCandidateLLM]:
        results: list[_ExtractedCandidateLLM] = []
        for rec in record_summaries:
            excerpt = str(rec.get("excerpt") or "")
            email_match = _EMAIL_RE.search(excerpt)
            if not email_match:
                continue
            url = str(rec.get("url") or "")
            title = str(rec.get("title") or "Creator")
            handle_match = _HANDLE_RE.search(excerpt)
            handle = handle_match.group(1) if handle_match else title.split()[0]
            followers = _parse_follower_count(excerpt)
            results.append(
                _ExtractedCandidateLLM(
                    display_name=title[:120],
                    handle=_normalize_handle(handle),
                    platform=_infer_platform(url),
                    profile_url=url,
                    work_email=email_match.group(0),
                    email_source_url=url,
                    email_source_excerpt=excerpt[:280],
                    followers_count=followers,
                    followers_source_url=url if followers is not None else None,
                    target_country_popularity_evidenced=False,
                    source_role_fit_notes=excerpt[:300],
                    source_record_ids=[str(rec["source_record_id"])],
                )
            )
        return results

    async def _score_all_candidates(
        self,
        *,
        confirmed_role: SourceCreatorRolePayload,
        candidates_payload: CreatorCandidatesPayload,
        snapshot: dict[str, Any],
    ) -> CreatorScoresPayload:
        groups: list[CreatorScoreCategoryGroup] = []
        for group in candidates_payload.categories:
            entries: list[CreatorScoreEntry] = []
            for cand in group.candidates:
                entry = await self._score_candidate(
                    confirmed_role=confirmed_role,
                    candidate=cand,
                    snapshot=snapshot,
                )
                entries.append(entry)
            entries.sort(
                key=lambda e: (e.total_score, e.known_components_count),
                reverse=True,
            )
            groups.append(
                CreatorScoreCategoryGroup(
                    category=group.category,
                    label=group.label,
                    scores=entries,
                )
            )
        return CreatorScoresPayload(
            analogy_disclaimer=ANALOGY_DISCLAIMER,
            categories=groups,
        )

    async def _score_candidate(
        self,
        *,
        confirmed_role: SourceCreatorRolePayload,
        candidate: CreatorCandidateItem,
        snapshot: dict[str, Any],
    ) -> CreatorScoreEntry:
        semantic = await self._assess_semantic_fit(
            confirmed_role=confirmed_role,
            candidate=candidate,
            snapshot=snapshot,
        )
        if semantic is not None:
            candidate.paid_ugc_suitability = semantic.paid_ugc_suitability
            candidate.paid_ugc_basis = semantic.paid_ugc_basis
            role_fit = semantic.source_role_fit
            style = semantic.content_style
            brand_safety = semantic.brand_safety
        else:
            role_fit = CreatorScoreComponent(
                score=1 if candidate.source_role_fit_notes else None,
                reason=candidate.source_role_fit_notes or "Role fit notes provided.",
                evidence_ids=candidate.evidence_source_record_ids,
                unknown_reason=(
                    None
                    if candidate.source_role_fit_notes
                    else "No semantic role fit evidence available."
                ),
            )
            style = CreatorScoreComponent(
                score=None,
                reason="Content style could not be evaluated without semantic review.",
                evidence_ids=[],
                unknown_reason="No verified content style analysis available.",
            )
            brand_safety = CreatorScoreComponent(
                score=None,
                reason="Brand safety not assessed.",
                evidence_ids=[],
                unknown_reason="No brand safety evidence retrieved.",
            )

        if candidate.followers_count is None:
            follower_comp = CreatorScoreComponent(
                score=None,
                reason="Follower count unknown.",
                evidence_ids=[],
                unknown_reason="No public follower count with a verifiable source URL.",
            )
        else:
            f_score: Literal[0, 1, 2] = (
                2
                if candidate.followers_count >= 100_000
                else 1
                if candidate.followers_count >= 10_000
                else 0
            )
            follower_comp = CreatorScoreComponent(
                score=f_score,
                reason=f"Evidenced public follower count: {candidate.followers_count:,}.",
                evidence_ids=candidate.evidence_source_record_ids,
                unknown_reason=None,
            )

        if candidate.target_country_popularity.status == "evidenced":
            pop_comp = CreatorScoreComponent(
                score=2,
                reason=candidate.target_country_popularity.summary
                or "Target-country popularity evidenced.",
                evidence_ids=candidate.evidence_source_record_ids,
                unknown_reason=None,
            )
        else:
            pop_comp = CreatorScoreComponent(
                score=None,
                reason="Target-country popularity is unknown.",
                evidence_ids=[],
                unknown_reason=candidate.target_country_popularity.unknown_reason
                or "Total followers do not establish local popularity.",
            )

        components = (role_fit, style, follower_comp, pop_comp, brand_safety)
        total = sum(c.score for c in components if c.score is not None)
        known = sum(1 for c in components if c.score is not None)
        return CreatorScoreEntry(
            candidate_id=candidate.candidate_id,
            category=candidate.category,
            display_name=candidate.display_name,
            handle=candidate.handle,
            source_role_fit=role_fit,
            content_style=style,
            follower_count=follower_comp,
            target_country_popularity=pop_comp,
            brand_safety=brand_safety,
            total_score=total,
            known_components_count=known,
        )

    async def _assess_semantic_fit(
        self,
        *,
        confirmed_role: SourceCreatorRolePayload,
        candidate: CreatorCandidateItem,
        snapshot: dict[str, Any],
    ) -> _FitAssessmentLLM | None:
        api_key = _configured_api_key()
        if api_key is None:
            return None
        prompt = self.prompts.load(
            "campaign_generation.assess_creator_analog_fit", "1.0"
        )
        client = build_client(settings.AI_PROVIDER, api_key)
        payload = {
            "confirmed_source_role": confirmed_role.model_dump(mode="json"),
            "target_country": snapshot.get("target_country_name"),
            "objective": snapshot.get("objective"),
            "candidate": {
                "display_name": candidate.display_name,
                "category": candidate.category,
                "platform": candidate.platform.value,
                "source_role_fit_notes": candidate.source_role_fit_notes,
                "evidence_items": [
                    e.model_dump(mode="json") for e in candidate.evidence_items
                ],
            },
        }
        try:
            response = await client.chat(
                [Message(role="user", content=str(payload))],
                system=prompt.content,
                config=ChatConfig(
                    model=settings.AI_MODEL,
                    temperature=0.1,
                    max_tokens=2000,
                    timeout_s=60,
                    max_retries=0,
                    max_json_retries=1,
                ),
                response_model=_FitAssessmentLLM,
            )
        except Exception:
            return None
        finally:
            await client.aclose()
        if response.error is not None or not isinstance(response.parsed, dict):
            return None
        try:
            return _FitAssessmentLLM.model_validate(response.parsed)
        except Exception:
            return None

    async def _draft_for_candidate(
        self,
        *,
        candidate: CreatorCandidateItem,
        confirmed_role: SourceCreatorRolePayload,
        snapshot: dict[str, Any],
        target_language: str,
    ) -> OutreachDraftItem:
        api_key = _configured_api_key()
        if api_key is not None:
            prompt = self.prompts.load(
                "campaign_generation.draft_creator_outreach", "1.0"
            )
            client = build_client(settings.AI_PROVIDER, api_key)
            context = {
                "target_language": target_language,
                "target_country": snapshot.get("target_country_name"),
                "objective": snapshot.get("objective"),
                "campaign_brief": str(snapshot.get("original_text") or "")[:1200],
                "source_role": confirmed_role.proposed_role,
                "candidate": {
                    "display_name": candidate.display_name,
                    "handle": candidate.handle,
                    "category": candidate.category,
                    "source_role_fit_notes": candidate.source_role_fit_notes,
                    "evidence_items": [
                        e.model_dump(mode="json") for e in candidate.evidence_items
                    ],
                },
            }
            try:
                response = await client.chat(
                    [Message(role="user", content=str(context))],
                    system=prompt.content,
                    config=ChatConfig(
                        model=settings.AI_MODEL,
                        temperature=0.2,
                        max_tokens=2000,
                        timeout_s=60,
                        max_retries=0,
                        max_json_retries=1,
                    ),
                    response_model=_OutreachDraftLLM,
                )
                if response.error is None and isinstance(response.parsed, dict):
                    parsed = _OutreachDraftLLM.model_validate(response.parsed)
                    return OutreachDraftItem(
                        draft_id=str(uuid.uuid4()),
                        candidate_id=candidate.candidate_id,
                        candidate_name=candidate.display_name,
                        category=candidate.category,
                        work_email=candidate.work_email,
                        email_source_url=candidate.email_source_url,
                        target_language=target_language,
                        subject=parsed.subject,
                        body=parsed.body,
                        requested_deliverables=parsed.requested_deliverables,
                        paid_usage_rights_terms=parsed.paid_usage_rights_terms,
                        personalization_evidence_ids=(
                            parsed.personalization_evidence_ids
                            or candidate.evidence_source_record_ids
                        ),
                    )
            except Exception as exc:
                logger.warning("Outreach draft LLM call failed: %s", exc)
            finally:
                await client.aclose()

        return OutreachDraftItem(
            draft_id=str(uuid.uuid4()),
            candidate_id=candidate.candidate_id,
            candidate_name=candidate.display_name,
            category=candidate.category,
            work_email=candidate.work_email,
            email_source_url=candidate.email_source_url,
            target_language=target_language,
            subject=f"Paid partnership inquiry — {candidate.display_name}",
            body=(
                f"Hello {candidate.display_name},\n\n"
                f"We are preparing a campaign in {snapshot.get('target_country_name', 'your market')} "
                f"aligned with the role '{confirmed_role.proposed_role}'. "
                f"Based on your public work ({candidate.source_role_fit_notes}), "
                "we would love to discuss a paid collaboration.\n\n"
                "Could you share your availability, rates for the requested deliverables, "
                "and terms for paid usage rights?\n\n"
                "Best regards,"
            ),
            requested_deliverables=[
                "1x short-form vertical video (15-30s) in target language",
                "1x usage-rights authorization option for paid social ads",
            ],
            paid_usage_rights_terms=(
                "To be negotiated: non-exclusive paid ad usage rights for 90 days."
            ),
            personalization_evidence_ids=candidate.evidence_source_record_ids,
        )

    def _find_linked_creator_id(
        self, organization_id: uuid.UUID, candidate: CreatorCandidateItem
    ) -> uuid.UUID | None:
        existing = self.creators.find_by_platform(
            organization_id, candidate.platform.value, candidate.handle
        )
        if existing is not None:
            return existing.id
        for row in self.creators.list_for_organization(organization_id):
            if row.username.lower() == candidate.handle.lower():
                return row.id
            if (
                row.contact_email
                and row.contact_email.lower() == candidate.work_email.lower()
            ):
                return row.id
        return None

    @staticmethod
    def _collect_evidence_refs(
        payload: CreatorCandidatesPayload,
    ) -> list[dict[str, Any]]:
        refs: list[dict[str, Any]] = []
        seen: set[str] = set()
        for group in payload.categories:
            for item in group.candidates:
                for sid in item.evidence_source_record_ids:
                    if sid in seen:
                        continue
                    seen.add(sid)
                    refs.append({"kind": "source", "reference_id": sid})
        return refs


__all__ = [
    "CreatorAnalogCategory",
    "CreatorAnalogsService",
]
