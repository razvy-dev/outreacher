import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.core.exceptions import AppError
from app.infrastructure.search import indexer
from app.infrastructure.workflows.campaign_generation.models import (
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowArtifactEvidence,
    CampaignWorkflowAttempt,
    CampaignWorkflowBudgetEntry,
    CampaignWorkflowOutbox,
    CampaignWorkflowRun,
)
from app.modules.campaign.enums import CampaignObjective
from app.modules.campaign.models import Campaign, CampaignInputVersion
from app.modules.campaign.repository import CampaignRepository
from app.modules.campaign.schemas import (
    CampaignCreate,
    CampaignInputVersionPublic,
    CampaignPublic,
    CampaignUpdate,
)
from app.modules.campaign_internationalization.repository import (
    CampaignInternationalizationRepository,
)
from app.modules.organization.models import Organization

INPUT_UPDATE_FIELDS = frozenset(
    {
        "original_text",
        "source_country_code",
        "source_language_code",
        "objective",
        "asset_ids",
    }
)


class CampaignService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = CampaignRepository(session)
        self.internationalization_repository = CampaignInternationalizationRepository(
            session
        )

    def create(
        self, data: CampaignCreate, organization: Organization
    ) -> CampaignPublic:
        name = self._clean_required_text(
            data.name,
            code="invalid_campaign_name",
            message="Campaign name must contain a non-whitespace character.",
        )
        original_text = self._clean_required_text(
            data.original_text,
            code="invalid_original_text",
            message="Original text must contain a non-whitespace character.",
        )
        source_country_code = self._clean_country_code(data.source_country_code)
        source_language_code = self._clean_language_code(data.source_language_code)
        asset_ids = list(dict.fromkeys(data.asset_ids))
        product_ids = list(dict.fromkeys(data.product_ids))
        self._validate_date_range(data.start_date, data.end_date)
        self._validate_products(product_ids, organization.id)
        self._validate_input_references(
            organization_id=organization.id,
            asset_ids=asset_ids,
            source_country_code=source_country_code,
            source_language_code=source_language_code,
        )

        campaign = Campaign(
            organization_id=organization.id,
            name=name,
            start_date=data.start_date,
            end_date=data.end_date,
        )
        try:
            self.session.add(campaign)
            self.session.flush()
            self.repository.add_campaign_products(campaign.id, product_ids)
            input_version = CampaignInputVersion(
                campaign_id=campaign.id,
                version=1,
                original_text=original_text,
                source_country_code=source_country_code,
                source_language_code=source_language_code,
                objective=data.objective,
            )
            self.session.add(input_version)
            self.session.flush()
            if asset_ids:
                self.repository.add_input_assets(input_version.id, asset_ids)
            self.session.commit()
            self.session.refresh(campaign)
            self.session.refresh(input_version)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "campaign_conflict",
                "Could not save campaign due to a database constraint conflict.",
            ) from None

        public = self._to_public(
            campaign, input_version, asset_ids, product_ids=product_ids
        )
        indexer.index_campaign(public)
        return public

    def list_all(self, organization: Organization) -> tuple[list[CampaignPublic], int]:
        campaigns, count = self.repository.list_for_organization(organization.id)
        latest_by_campaign = self.repository.get_latest_input_versions_for_campaigns(
            [campaign.id for campaign in campaigns]
        )
        target_countries_by_campaign = (
            self.internationalization_repository.get_target_country_codes_for_campaigns(
                [campaign.id for campaign in campaigns]
            )
        )
        products_by_campaign = self.repository.get_product_ids_for_campaigns(
            [campaign.id for campaign in campaigns]
        )
        assets_by_version = self.repository.get_asset_ids_for_versions(
            [version.id for version in latest_by_campaign.values()]
        )
        items: list[CampaignPublic] = []
        for campaign in campaigns:
            latest = latest_by_campaign.get(campaign.id)
            asset_ids = assets_by_version.get(latest.id, []) if latest else []
            items.append(
                self._to_public(
                    campaign,
                    latest,
                    asset_ids,
                    target_countries_by_campaign.get(campaign.id, []),
                    products_by_campaign.get(campaign.id, []),
                )
            )
        return items, count

    def get(self, campaign_id: uuid.UUID, organization: Organization) -> CampaignPublic:
        campaign = self._get_record(campaign_id, organization)
        latest = self.repository.get_latest_input_version(campaign.id)
        asset_ids = self.repository.get_asset_ids(latest.id) if latest else []
        return self._to_public(
            campaign,
            latest,
            asset_ids,
            self.internationalization_repository.get_target_country_codes(campaign.id),
            self.repository.get_product_ids(campaign.id),
        )

    def update(
        self,
        campaign_id: uuid.UUID,
        data: CampaignUpdate,
        organization: Organization,
    ) -> CampaignPublic:
        campaign = self._get_record(campaign_id, organization)
        values = data.model_dump(exclude_unset=True)
        if not values:
            raise AppError(
                422,
                "empty_campaign_update",
                "Provide at least one campaign field to update.",
            )
        nullable_fields = {"start_date", "end_date"}
        if any(
            value is None and field not in nullable_fields
            for field, value in values.items()
        ):
            raise AppError(
                422,
                "null_campaign_field",
                "Campaign fields cannot be set to null.",
            )

        next_start_date = (
            data.start_date if "start_date" in values else campaign.start_date
        )
        next_end_date = data.end_date if "end_date" in values else campaign.end_date
        self._validate_date_range(next_start_date, next_end_date)
        if "start_date" in values:
            campaign.start_date = data.start_date
        if "end_date" in values:
            campaign.end_date = data.end_date

        if "product_ids" in values:
            product_ids = list(dict.fromkeys(data.product_ids or []))
            self._validate_products(product_ids, organization.id)
            self.repository.replace_campaign_products(campaign.id, product_ids)

        if "name" in values:
            campaign.name = self._clean_required_text(
                str(values["name"]),
                code="invalid_campaign_name",
                message="Campaign name must contain a non-whitespace character.",
            )
        campaign.updated_at = datetime.now(UTC)

        latest = self.repository.get_latest_input_version(campaign.id)
        has_input_changes = any(field in values for field in INPUT_UPDATE_FIELDS)
        if has_input_changes:
            latest = self._create_next_input_version(
                campaign=campaign,
                latest=latest,
                data=data,
                values=values,
                organization_id=organization.id,
            )

        try:
            self.session.add(campaign)
            self.session.commit()
            self.session.refresh(campaign)
            if latest is not None:
                self.session.refresh(latest)
        except IntegrityError:
            self.repository.rollback()
            raise AppError(
                409,
                "campaign_conflict",
                "Could not update campaign due to a database constraint conflict.",
            ) from None

        asset_ids = self.repository.get_asset_ids(latest.id) if latest else []
        public = self._to_public(
            campaign,
            latest,
            asset_ids,
            self.internationalization_repository.get_target_country_codes(campaign.id),
            self.repository.get_product_ids(campaign.id),
        )
        indexer.index_campaign(public)
        return public

    def delete(self, campaign_id: uuid.UUID, organization: Organization) -> None:
        campaign = self._get_record(campaign_id, organization)
        # Workflow records use restrictive FKs so run history cannot outlive a
        # hard-deleted campaign. Purge them in FK order inside the same commit.
        outbox_rows = self.session.exec(
            select(CampaignWorkflowOutbox).where(
                col(CampaignWorkflowOutbox.campaign_id) == campaign.id
            )
        ).all()
        for outbox in outbox_rows:
            outbox.status = "cancelled"
            outbox.lease_owner = None
            outbox.lease_expires_at = None
            self.session.add(outbox)
        run_ids = list(
            self.session.exec(
                select(CampaignWorkflowRun.id).where(
                    col(CampaignWorkflowRun.campaign_id) == campaign.id
                )
            ).all()
        )
        if run_ids:
            artifact_ids = list(
                self.session.exec(
                    select(CampaignWorkflowArtifact.id).where(
                        col(CampaignWorkflowArtifact.run_id).in_(run_ids)
                    )
                ).all()
            )
            if artifact_ids:
                self.session.exec(
                    delete(CampaignWorkflowArtifactEvidence).where(
                        col(CampaignWorkflowArtifactEvidence.artifact_id).in_(
                            artifact_ids
                        )
                    )
                )
                self.session.exec(
                    delete(CampaignWorkflowApproval).where(
                        col(CampaignWorkflowApproval.artifact_id).in_(artifact_ids)
                    )
                )
                self.session.exec(
                    delete(CampaignWorkflowArtifact).where(
                        col(CampaignWorkflowArtifact.id).in_(artifact_ids)
                    )
                )
            self.session.exec(
                delete(CampaignWorkflowApproval).where(
                    col(CampaignWorkflowApproval.run_id).in_(run_ids)
                )
            )
            self.session.exec(
                delete(CampaignWorkflowBudgetEntry).where(
                    col(CampaignWorkflowBudgetEntry.run_id).in_(run_ids)
                )
            )
            self.session.exec(
                delete(CampaignWorkflowAttempt).where(
                    col(CampaignWorkflowAttempt.run_id).in_(run_ids)
                )
            )
            self.session.exec(
                delete(CampaignWorkflowRun).where(
                    col(CampaignWorkflowRun.id).in_(run_ids)
                )
            )
        self.session.exec(
            delete(CampaignWorkflowOutbox).where(
                col(CampaignWorkflowOutbox.campaign_id) == campaign.id
            )
        )
        self.repository.delete(campaign)
        indexer.remove_campaign(campaign_id)

    def _create_next_input_version(
        self,
        campaign: Campaign,
        latest: CampaignInputVersion | None,
        data: CampaignUpdate,
        values: dict[str, object],
        organization_id: uuid.UUID,
    ) -> CampaignInputVersion:
        if latest is None:
            raise AppError(
                404,
                "campaign_input_not_found",
                "Campaign has no existing input version to update.",
            )

        original_text = (
            self._clean_required_text(
                data.original_text,
                code="invalid_original_text",
                message="Original text must contain a non-whitespace character.",
            )
            if "original_text" in values and data.original_text is not None
            else latest.original_text
        )
        source_country_code = (
            self._clean_country_code(data.source_country_code)
            if "source_country_code" in values and data.source_country_code is not None
            else latest.source_country_code
        )
        source_language_code = (
            self._clean_language_code(data.source_language_code)
            if "source_language_code" in values
            and data.source_language_code is not None
            else latest.source_language_code
        )
        objective: CampaignObjective = (
            data.objective
            if "objective" in values and data.objective is not None
            else latest.objective
        )
        asset_ids = (
            list(dict.fromkeys(data.asset_ids))
            if "asset_ids" in values and data.asset_ids is not None
            else self.repository.get_asset_ids(latest.id)
        )

        self._validate_input_references(
            organization_id=organization_id,
            asset_ids=asset_ids,
            source_country_code=source_country_code,
            source_language_code=source_language_code,
        )

        next_version = CampaignInputVersion(
            campaign_id=campaign.id,
            version=latest.version + 1,
            original_text=original_text,
            source_country_code=source_country_code,
            source_language_code=source_language_code,
            objective=objective,
        )
        self.session.add(next_version)
        self.session.flush()
        if asset_ids:
            self.repository.add_input_assets(next_version.id, asset_ids)
        return next_version

    def _validate_products(
        self, product_ids: list[uuid.UUID], organization_id: uuid.UUID
    ) -> None:
        if not product_ids:
            raise AppError(
                422,
                "invalid_campaign_products",
                "Select at least one product for this campaign.",
            )
        found_count = self.repository.count_products_for_organization(
            product_ids, organization_id
        )
        if found_count != len(product_ids):
            raise AppError(
                404,
                "product_not_found",
                "One or more products were not found for this organization.",
            )

    def _validate_input_references(
        self,
        *,
        organization_id: uuid.UUID,
        asset_ids: list[uuid.UUID],
        source_country_code: str,
        source_language_code: str,
    ) -> None:
        if asset_ids:
            found_count = self.repository.count_assets_for_organization(
                asset_ids, organization_id
            )
            if found_count != len(asset_ids):
                raise AppError(
                    404,
                    "asset_not_found",
                    "One or more assets were not found for this organization.",
                )
        if not self.repository.country_exists(source_country_code):
            raise AppError(
                422,
                "invalid_source_country",
                f"Country '{source_country_code}' does not exist.",
            )
        if not self.repository.language_exists(source_language_code):
            raise AppError(
                422,
                "invalid_source_language",
                f"Language '{source_language_code}' does not exist.",
            )

    def _get_record(
        self, campaign_id: uuid.UUID, organization: Organization
    ) -> Campaign:
        campaign = self.repository.get_for_organization(campaign_id, organization.id)
        if campaign is None:
            raise AppError(404, "campaign_not_found", "Campaign not found.")
        return campaign

    def _validate_date_range(
        self, start_date: date | None, end_date: date | None
    ) -> None:
        if start_date is not None and end_date is not None and end_date < start_date:
            raise AppError(
                422,
                "invalid_campaign_dates",
                "Campaign end date cannot be before its start date.",
            )

    def _clean_required_text(self, value: str, *, code: str, message: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise AppError(422, code, message)
        return cleaned

    def _clean_country_code(self, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 2:
            raise AppError(
                422,
                "invalid_source_country",
                "Source country code must be a 2-letter ISO code.",
            )
        return cleaned

    def _clean_language_code(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise AppError(
                422,
                "invalid_source_language",
                "Source language code must not be empty.",
            )
        return cleaned

    def _to_public(
        self,
        campaign: Campaign,
        input_version: CampaignInputVersion | None,
        asset_ids: list[uuid.UUID],
        target_country_codes: list[str] | None = None,
        product_ids: list[uuid.UUID] | None = None,
    ) -> CampaignPublic:
        current_input = (
            CampaignInputVersionPublic(
                id=input_version.id,
                campaign_id=input_version.campaign_id,
                version=input_version.version,
                original_text=input_version.original_text,
                source_country_code=input_version.source_country_code,
                source_language_code=input_version.source_language_code,
                objective=input_version.objective,
                asset_ids=asset_ids,
                created_at=input_version.created_at,
            )
            if input_version is not None
            else None
        )
        return CampaignPublic(
            id=campaign.id,
            organization_id=campaign.organization_id,
            name=campaign.name,
            source_campaign_id=campaign.source_campaign_id,
            status=campaign.status,
            target_country_codes=target_country_codes or [],
            product_ids=product_ids or [],
            start_date=campaign.start_date,
            end_date=campaign.end_date,
            created_at=campaign.created_at,
            updated_at=campaign.updated_at,
            current_input=current_input,
        )
