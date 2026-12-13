import logging
import uuid
from datetime import UTC, datetime
from typing import Literal, cast

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.core.exceptions import AppError
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
)
from app.infrastructure.workflows.campaign_generation.persistence import (
    WorkflowPersistence,
)
from app.modules.campaign.enums import CampaignStatus
from app.modules.campaign.models import Campaign
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
    CampaignCountryGenerationStatus,
)
from app.modules.campaign_internationalization.repository import (
    CampaignInternationalizationRepository,
)
from app.modules.campaign_internationalization.schemas import (
    CampaignCountryGenerationPublic,
    CampaignCountryGenerationsPublic,
    CampaignInternationalizationCreate,
    CampaignInternationalizationPublic,
    CampaignShortGenerationPublic,
    GuardrailReviewRequest,
)
from app.modules.cultural_guardrails.schemas import (
    CulturalRiskAssessment,
    GuardrailBundle,
    GuardrailReviewDecision,
)
from app.modules.organization.models import Organization
from app.modules.users.models import User

logger = logging.getLogger(__name__)


class CampaignInternationalizationService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = CampaignInternationalizationRepository(session)

    def create(
        self,
        data: CampaignInternationalizationCreate,
        organization: Organization,
    ) -> CampaignInternationalizationPublic:
        source = self.repository.get_source_campaign(
            data.source_campaign_id, organization.id
        )
        if source is None:
            raise AppError(
                404,
                "source_campaign_not_found",
                "Source campaign not found.",
            )

        country_codes = list(
            dict.fromkeys(code.strip().upper() for code in data.target_country_codes)
        )
        if not country_codes or any(len(code) != 2 for code in country_codes):
            raise AppError(
                422,
                "invalid_target_countries",
                "Select one or more valid two-letter country codes.",
            )
        if self.repository.count_countries(country_codes) != len(country_codes):
            raise AppError(
                422,
                "invalid_target_countries",
                "One or more selected countries do not exist.",
            )

        campaign = Campaign(
            organization_id=organization.id,
            source_campaign_id=source.id,
            name=source.name,
            status=CampaignStatus.WORKING,
            start_date=source.start_date,
            end_date=source.end_date,
        )
        try:
            self.session.add(campaign)
            self.session.flush()
            self.repository.add_target_countries(campaign.id, country_codes)
            self.repository.copy_campaign_products(source.id, campaign.id)
            self.session.commit()
            self.session.refresh(campaign)
        except IntegrityError:
            self.session.rollback()
            raise AppError(
                409,
                "campaign_internationalization_conflict",
                "Could not save campaign internationalization.",
            ) from None

        return CampaignInternationalizationPublic(
            id=campaign.id,
            source_campaign_id=source.id,
            name=campaign.name,
            status=campaign.status,
            target_country_codes=country_codes,
            created_at=campaign.created_at,
            updated_at=campaign.updated_at,
        )

    async def start_generation(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> CampaignCountryGenerationsPublic:
        campaign = self.repository.get_source_campaign(campaign_id, organization.id)
        if campaign is None or campaign.source_campaign_id is None:
            raise AppError(
                404,
                "campaign_internationalization_not_found",
                "Campaign internationalization not found.",
            )
        country_codes = self.repository.get_target_country_codes(campaign.id)
        if not country_codes:
            raise AppError(
                409,
                "campaign_target_countries_missing",
                "This campaign has no target countries.",
            )

        generations = self.repository.ensure_generations(campaign.id, country_codes)
        from app.infrastructure.tasks.campaign_internationalization import (
            enqueue_country_generation,
        )

        for generation in generations:
            if generation.status == CampaignCountryGenerationStatus.READY:
                continue
            try:
                await enqueue_country_generation(
                    campaign_id=str(campaign.id),
                    country_code=generation.country_code,
                )
            except Exception:
                generation.status = CampaignCountryGenerationStatus.FAILED
                generation.error_message = "generation_enqueue_failed"
                generation.updated_at = datetime.now(UTC)
                self.session.add(generation)
                self.session.commit()
                logger.warning(
                    "Campaign country outbox insert failed campaign=%s country=%s",
                    campaign.id,
                    generation.country_code,
                    exc_info=False,
                )

        refreshed = self.repository.list_generations(campaign.id)
        return self._generations_public(campaign.id, refreshed)

    def list_generations(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> CampaignCountryGenerationsPublic:
        campaign = self.repository.get_source_campaign(campaign_id, organization.id)
        if campaign is None or campaign.source_campaign_id is None:
            raise AppError(
                404,
                "campaign_internationalization_not_found",
                "Campaign internationalization not found.",
            )
        generations = self.repository.list_generations(campaign.id)
        return self._generations_public(campaign.id, generations)

    def review_guardrails(
        self,
        *,
        campaign_id: uuid.UUID,
        country_code: str,
        data: GuardrailReviewRequest,
        organization: Organization,
        user: User,
    ) -> GuardrailReviewDecision:
        campaign = self.repository.get_source_campaign(campaign_id, organization.id)
        if campaign is None or campaign.source_campaign_id is None:
            raise AppError(
                404,
                "campaign_internationalization_not_found",
                "Campaign internationalization not found.",
            )
        generation = self.repository.get_generation(campaign.id, country_code.upper())
        if generation is None:
            raise AppError(
                404,
                "campaign_country_generation_not_found",
                "Country generation not found.",
            )
        artifact = self.session.get(CampaignWorkflowArtifact, data.artifact_id)
        if (
            artifact is None
            or artifact.generation_id != generation.id
            or artifact.organization_id != organization.id
        ):
            raise AppError(
                404,
                "workflow_artifact_not_found",
                "Guardrail artifact not found for this country generation.",
            )
        if artifact.output_hash != data.artifact_hash:
            raise AppError(
                409,
                "approval_hash_mismatch",
                "Artifact hash does not match the current guardrail evaluation.",
            )
        if data.decision == "overridden" and not (
            data.rationale and data.rationale.strip()
        ):
            raise AppError(
                422,
                "override_rationale_required",
                "A rationale is required when overriding a guardrail finding.",
            )
        approval = WorkflowPersistence(self.session).record_human_approval(
            run_id=artifact.run_id,
            artifact_id=artifact.id,
            gate=data.gate,
            decision=data.decision,
            user_id=user.id,
            rationale=data.rationale,
        )
        return GuardrailReviewDecision(
            approval_id=approval.id,
            artifact_id=approval.artifact_id,
            artifact_hash=approval.artifact_hash,
            gate=approval.gate,
            decision=cast(
                Literal["approved", "overridden", "rejected"], approval.decision
            ),
            decided_by_user_id=approval.decided_by_user_id,
            rationale=approval.rationale,
            created_at=approval.created_at,
        )

    def _generations_public(
        self,
        campaign_id: uuid.UUID,
        generations: list[CampaignCountryGeneration],
    ) -> CampaignCountryGenerationsPublic:
        data: list[CampaignCountryGenerationPublic] = []
        for item in generations:
            shorts = self.repository.list_short_generations(
                campaign_id, item.country_code
            )
            guardrail_artifact = self.session.exec(
                select(CampaignWorkflowArtifact)
                .where(
                    col(CampaignWorkflowArtifact.generation_id) == item.id,
                    col(CampaignWorkflowArtifact.node_id)
                    == "localize_campaign_guardrails",
                )
                .order_by(col(CampaignWorkflowArtifact.created_at).desc())
            ).first()
            bundle: GuardrailBundle | None = None
            approvals: list[GuardrailReviewDecision] = []
            if guardrail_artifact is not None:
                bundle = GuardrailBundle.model_validate(guardrail_artifact.payload)
                approval_rows = self.session.exec(
                    select(CampaignWorkflowApproval)
                    .where(
                        col(CampaignWorkflowApproval.artifact_id)
                        == guardrail_artifact.id
                    )
                    .order_by(col(CampaignWorkflowApproval.created_at).desc())
                ).all()
                approvals = [
                    GuardrailReviewDecision(
                        approval_id=row.id,
                        artifact_id=row.artifact_id,
                        artifact_hash=row.artifact_hash,
                        gate=row.gate,
                        decision=cast(
                            Literal["approved", "overridden", "rejected"], row.decision
                        ),
                        decided_by_user_id=row.decided_by_user_id,
                        rationale=row.rationale,
                        created_at=row.created_at,
                    )
                    for row in approval_rows
                ]

            short_artifacts = self.session.exec(
                select(CampaignWorkflowArtifact)
                .where(
                    col(CampaignWorkflowArtifact.generation_id) == item.id,
                    col(CampaignWorkflowArtifact.node_id).like(
                        "localize_short_guardrails:%"
                    ),
                )
                .order_by(col(CampaignWorkflowArtifact.created_at).desc())
            ).all()
            short_risk_by_id: dict[str, CulturalRiskAssessment] = {}
            for s_art in short_artifacts:
                s_key = s_art.node_id.split(":", 1)[1]
                if s_key not in short_risk_by_id:
                    short_risk_by_id[s_key] = CulturalRiskAssessment.model_validate(
                        s_art.payload
                    )

            data.append(
                CampaignCountryGenerationPublic(
                    **item.model_dump(),
                    guardrail_status=bundle.overall_status if bundle else "unknown",
                    guardrail_artifact_id=guardrail_artifact.id
                    if guardrail_artifact
                    else None,
                    guardrail_artifact_hash=guardrail_artifact.output_hash
                    if guardrail_artifact
                    else None,
                    cultural_risk=bundle.cultural_risk if bundle else None,
                    calendar_fit=bundle.calendar_fit if bundle else None,
                    guardrail_approvals=approvals,
                    shorts=[
                        CampaignShortGenerationPublic(
                            **generation.model_dump(),
                            source_name=source.name,
                            source_date=source.date,
                            cultural_risk=short_risk_by_id.get(
                                str(generation.source_short_id)
                            ),
                        )
                        for generation, source in shorts
                    ],
                )
            )
        return CampaignCountryGenerationsPublic(data=data, count=len(data))
