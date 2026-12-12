"""N01 validate-and-snapshot domain service.

Validates that a country generation run has complete, organization-owned inputs
and freezes immutable references (ids, versions, content hashes) to them. The
service never substitutes current or default values for missing data: a missing
required input becomes a blocker and an optional one becomes a warning.

The service is split into a database loader (``CampaignSnapshotService``) and a
pure evaluator (``evaluate_snapshot``) so the validation rules can be exercised
against sanitized fixtures without a database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, col, select

from app.infrastructure.workflows.campaign_generation.artifacts import (
    AssetReference,
    canonical_hash,
)
from app.modules.assets.enums import AssetProcessingStatus
from app.modules.assets.models import Asset
from app.modules.campaign.models import (
    Campaign,
    CampaignInputAsset,
    CampaignInputVersion,
    CampaignProduct,
)
from app.modules.campaign_internationalization.generation_schemas import (
    CountryGenerationInput,
)
from app.modules.campaign_internationalization.models import (
    CampaignCountryGeneration,
    CampaignTargetCountry,
)
from app.modules.organization.enums import DeletionState
from app.modules.organization.models import Organization
from app.modules.organization_profile.models import (
    OrganizationProfile,
    OrganizationProfileMarket,
)
from app.modules.product.models import Product, ProductPriceTier
from app.modules.short.models import Short

SnapshotSchemaVersion = Literal["n01.snapshot.v1"]
SnapshotStatus = Literal["ready", "blocked"]
AssetRole = Literal["input_asset", "source_short"]

SNAPSHOT_SCHEMA_VERSION: SnapshotSchemaVersion = "n01.snapshot.v1"
SNAPSHOT_SERVICE_VERSION = "n01-snapshot-service-1"


# --------------------------------------------------------------------------- #
# Result contract (persisted as the N01 artifact payload)
# --------------------------------------------------------------------------- #


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SnapshotBlocker(_Frozen):
    code: str = Field(min_length=1, max_length=64)
    field: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1, max_length=500)


class InputVersionRef(_Frozen):
    input_version_id: UUID
    campaign_id: UUID
    version: int = Field(ge=1)
    original_text_hash: str = Field(min_length=64, max_length=64)


class ProductRef(_Frozen):
    product_id: UUID
    content_hash: str = Field(min_length=64, max_length=64)
    price_tier_count: int = Field(ge=0)


class OrganizationProfileRef(_Frozen):
    profile_id: UUID
    content_hash: str = Field(min_length=64, max_length=64)


class SnapshotAssetRef(_Frozen):
    asset_id: UUID
    checksum: str = Field(min_length=1, max_length=128)
    mime: str = Field(min_length=1, max_length=255)
    role: AssetRole
    short_id: UUID | None = None


class SnapshotResult(_Frozen):
    schema_version: SnapshotSchemaVersion = SNAPSHOT_SCHEMA_VERSION
    service_version: str = SNAPSHOT_SERVICE_VERSION
    status: SnapshotStatus
    organization_id: UUID
    campaign_id: UUID
    source_campaign_id: UUID | None
    generation_id: UUID
    input_version: InputVersionRef | None
    objective: str | None
    source_country_code: str | None
    source_language_code: str | None
    target_country_code: str | None
    target_language_code: str | None
    products: list[ProductRef]
    organization_profile: OrganizationProfileRef | None
    assets: list[SnapshotAssetRef]
    blockers: list[SnapshotBlocker]
    warnings: list[str]

    def asset_references(self) -> list[AssetReference]:
        """Shared-contract asset refs for ``save_artifact(assets=...)``."""
        return [
            AssetReference(
                asset_id=item.asset_id, checksum=item.checksum, mime=item.mime
            )
            for item in self.assets
        ]


# --------------------------------------------------------------------------- #
# Loaded facts (in-memory only, never persisted)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class CampaignFacts:
    id: UUID
    organization_id: UUID
    source_campaign_id: UUID | None


@dataclass(frozen=True)
class GenerationFacts:
    id: UUID
    campaign_id: UUID
    country_code: str


@dataclass(frozen=True)
class InputVersionFacts:
    id: UUID
    campaign_id: UUID
    version: int
    original_text: str
    objective: str | None
    source_country_code: str
    source_language_code: str


@dataclass(frozen=True)
class PriceTierFacts:
    id: UUID
    start_date: date
    end_date: date
    price: Decimal


@dataclass(frozen=True)
class ProductFacts:
    id: UUID
    name: str
    description: str
    price: Decimal
    event_start: date | None = None
    event_end: date | None = None
    venue: str | None = None
    venue_address: str | None = None
    price_tiers: tuple[PriceTierFacts, ...] = ()


@dataclass(frozen=True)
class ProfileFacts:
    id: UUID
    description: str | None
    positioning: str | None
    market_ids: tuple[UUID, ...] = ()


@dataclass(frozen=True)
class AssetFacts:
    id: UUID
    role: AssetRole
    owned: bool
    checksum: str = ""
    mime: str = ""
    processing_status: str = ""
    short_id: UUID | None = None


@dataclass(frozen=True)
class SnapshotFacts:
    """Everything the evaluator needs; foreign rows carry only their ids."""

    campaign: CampaignFacts | None = None
    organization_found: bool = False
    organization_deletion_state: str | None = None
    source_campaign: CampaignFacts | None = None
    generation: GenerationFacts | None = None
    target_country_selected: bool = False
    input_version: InputVersionFacts | None = None
    products: tuple[ProductFacts, ...] = ()
    foreign_product_ids: tuple[UUID, ...] = ()
    profile: ProfileFacts | None = None
    assets: tuple[AssetFacts, ...] = ()
    source_short_ids: tuple[UUID, ...] = ()


# --------------------------------------------------------------------------- #
# Pure evaluator
# --------------------------------------------------------------------------- #


def _text_hash(value: str) -> str:
    return canonical_hash({"text": value})


def product_content_hash(product: ProductFacts) -> str:
    tiers = sorted(
        product.price_tiers, key=lambda tier: (tier.start_date, str(tier.id))
    )
    return canonical_hash(
        {
            "name": product.name,
            "description": product.description,
            "price": str(product.price),
            "event_start": product.event_start.isoformat()
            if product.event_start
            else None,
            "event_end": product.event_end.isoformat() if product.event_end else None,
            "venue": product.venue,
            "venue_address": product.venue_address,
            "price_tiers": [
                {
                    "id": str(tier.id),
                    "start_date": tier.start_date.isoformat(),
                    "end_date": tier.end_date.isoformat(),
                    "price": str(tier.price),
                }
                for tier in tiers
            ],
        }
    )


def profile_content_hash(profile: ProfileFacts) -> str:
    return canonical_hash(
        {
            "description": profile.description,
            "positioning": profile.positioning,
            "market_ids": sorted(str(value) for value in profile.market_ids),
        }
    )


def evaluate_snapshot(
    generation_input: CountryGenerationInput, facts: SnapshotFacts
) -> SnapshotResult:
    """Validate loaded facts against the run input and freeze references."""
    blockers: list[SnapshotBlocker] = []
    warnings: list[str] = []

    def block(code: str, field_name: str, message: str) -> None:
        blockers.append(SnapshotBlocker(code=code, field=field_name, message=message))

    org_id = generation_input.organization_id

    # Campaign ownership.
    campaign = facts.campaign
    if campaign is None:
        block("campaign_not_found", "campaign_id", "Campaign does not exist.")
    elif campaign.organization_id != org_id:
        block(
            "campaign_organization_mismatch",
            "campaign_id",
            "Campaign does not belong to the organization.",
        )
        campaign = None

    # Organization lifecycle.
    if not facts.organization_found:
        block(
            "organization_not_found", "organization_id", "Organization does not exist."
        )
    elif facts.organization_deletion_state != DeletionState.ACTIVE.value:
        block(
            "organization_not_active",
            "organization_id",
            "Organization is in a deletion state.",
        )

    # Source campaign (the campaign whose input is being localized).
    source_campaign_id: UUID | None = None
    if campaign is not None:
        if campaign.source_campaign_id is None:
            block(
                "source_campaign_missing",
                "source_campaign_id",
                "Campaign is not a country version of a source campaign.",
            )
        elif facts.source_campaign is None:
            block(
                "source_campaign_not_found",
                "source_campaign_id",
                "Source campaign does not exist.",
            )
        elif facts.source_campaign.organization_id != org_id:
            block(
                "source_campaign_organization_mismatch",
                "source_campaign_id",
                "Source campaign does not belong to the organization.",
            )
        else:
            source_campaign_id = facts.source_campaign.id

    # Generation row and target country.
    target_country_code = generation_input.target_country_code or None
    if facts.generation is None:
        block(
            "generation_not_found",
            "generation_id",
            "Country generation record does not exist.",
        )
    elif (
        facts.generation.campaign_id != generation_input.campaign_id
        or facts.generation.country_code != generation_input.target_country_code
    ):
        block(
            "generation_scope_mismatch",
            "generation_id",
            "Country generation record does not match the campaign and target country.",
        )
    if target_country_code is None:
        block(
            "target_country_missing",
            "target_country_code",
            "Target country is missing.",
        )
    elif not facts.target_country_selected:
        block(
            "target_country_not_selected",
            "target_country_code",
            "Target country is not selected for this campaign.",
        )

    target_language_code = generation_input.target_language_code
    if target_language_code is None:
        warnings.append(
            "target_language_missing: Target language is not set; downstream nodes "
            "must not assume one."
        )

    # Campaign input version (same resolution as the generation loader).
    input_version_ref: InputVersionRef | None = None
    objective: str | None = None
    source_country_code: str | None = None
    source_language_code: str | None = None
    version = facts.input_version
    if source_campaign_id is not None and version is None:
        block(
            "input_version_missing",
            "campaign_input_version",
            "Source campaign has no saved campaign input.",
        )
    elif version is not None:
        objective = version.objective or None
        source_country_code = version.source_country_code
        source_language_code = version.source_language_code
        if objective is None:
            block("objective_missing", "objective", "Campaign objective is missing.")
        if not version.original_text.strip():
            block(
                "original_text_missing",
                "original_text",
                "Campaign original text is empty.",
            )
        mismatched = [
            name
            for name, stored, given in (
                (
                    "original_text",
                    version.original_text,
                    generation_input.original_text,
                ),
                ("objective", version.objective, generation_input.objective),
                (
                    "source_country_code",
                    version.source_country_code,
                    generation_input.source_country_code,
                ),
                (
                    "source_language_code",
                    version.source_language_code,
                    generation_input.source_language_code,
                ),
            )
            if stored != given
        ]
        for name in mismatched:
            block(
                "input_version_mismatch",
                name,
                "Latest saved campaign input differs from the run input; "
                "restart the generation instead of mixing versions.",
            )
        input_version_ref = InputVersionRef(
            input_version_id=version.id,
            campaign_id=version.campaign_id,
            version=version.version,
            original_text_hash=_text_hash(version.original_text),
        )

    # Products.
    for product_id in sorted(facts.foreign_product_ids, key=str):
        block(
            "product_organization_mismatch",
            f"products[{product_id}]",
            "Linked product does not belong to the organization.",
        )
    product_refs = [
        ProductRef(
            product_id=product.id,
            content_hash=product_content_hash(product),
            price_tier_count=len(product.price_tiers),
        )
        for product in sorted(facts.products, key=lambda item: str(item.id))
    ]
    if source_campaign_id is not None and not product_refs:
        block(
            "products_missing",
            "products",
            "At least one organization-owned product must be linked to the campaign.",
        )

    # Organization profile (optional context: warn, never default).
    profile_ref: OrganizationProfileRef | None = None
    if facts.profile is None:
        warnings.append(
            "organization_profile_missing: Organization profile is not set; no "
            "profile version is frozen."
        )
    else:
        profile_ref = OrganizationProfileRef(
            profile_id=facts.profile.id,
            content_hash=profile_content_hash(facts.profile),
        )

    # Assets (campaign input assets and source short media).
    asset_refs: list[SnapshotAssetRef] = []
    run_short_ids = {item.source_short_id for item in generation_input.shorts}
    focus_short_id = getattr(generation_input, "focus_short_id", None)
    for asset in sorted(facts.assets, key=lambda item: (item.role, str(item.id))):
        # A per-Short run freezes only its own Short's media.
        if (
            focus_short_id is not None
            and asset.short_id is not None
            and asset.short_id not in run_short_ids
        ):
            continue
        asset_field = f"assets[{asset.id}]"
        if not asset.owned:
            block(
                "asset_organization_mismatch",
                asset_field,
                "Asset does not belong to the organization.",
            )
            continue
        valid = True
        if asset.processing_status != AssetProcessingStatus.READY.value:
            block("asset_not_ready", asset_field, "Asset is not in a ready state.")
            valid = False
        if not asset.checksum:
            block("asset_checksum_missing", asset_field, "Asset has no checksum.")
            valid = False
        if not asset.mime:
            block("asset_mime_missing", asset_field, "Asset has no MIME type.")
            valid = False
        if valid:
            asset_refs.append(
                SnapshotAssetRef(
                    asset_id=asset.id,
                    checksum=asset.checksum,
                    mime=asset.mime,
                    role=asset.role,
                    short_id=asset.short_id,
                )
            )

    if source_campaign_id is not None:
        expected_shorts = {item.source_short_id for item in generation_input.shorts}
        source_shorts = set(facts.source_short_ids)
        # A per-Short run (focus_short_id) carries only its focus Short, which
        # must still belong to the source campaign; a whole-campaign run must
        # match the source Shorts exactly.
        mismatch = (
            not expected_shorts or not expected_shorts.issubset(source_shorts)
            if focus_short_id is not None
            else expected_shorts != source_shorts
        )
        if mismatch:
            block(
                "source_shorts_mismatch",
                "shorts",
                "Source campaign shorts differ from the run input.",
            )
    if not facts.assets:
        warnings.append(
            "source_media_missing: No input assets or source shorts are linked; "
            "only text outputs are possible."
        )

    return SnapshotResult(
        status="blocked" if blockers else "ready",
        organization_id=org_id,
        campaign_id=generation_input.campaign_id,
        source_campaign_id=source_campaign_id,
        generation_id=generation_input.generation_id,
        input_version=input_version_ref,
        objective=objective,
        source_country_code=source_country_code,
        source_language_code=source_language_code,
        target_country_code=target_country_code,
        target_language_code=target_language_code,
        products=product_refs,
        organization_profile=profile_ref,
        assets=asset_refs,
        blockers=blockers,
        warnings=warnings,
    )


# --------------------------------------------------------------------------- #
# Database loader
# --------------------------------------------------------------------------- #


class CampaignSnapshotService:
    """Loads organization-scoped facts for N01 and evaluates them."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def snapshot(self, generation_input: CountryGenerationInput) -> SnapshotResult:
        try:
            facts = self.load_facts(generation_input)
        except Exception:
            # Leave the shared session usable for the caller's failure record.
            self.session.rollback()
            raise
        return evaluate_snapshot(generation_input, facts)

    def load_facts(self, generation_input: CountryGenerationInput) -> SnapshotFacts:
        session = self.session
        org_id = generation_input.organization_id

        organization = session.get(Organization, org_id)
        organization_found = organization is not None
        deletion_state = (
            organization.deletion_state.value if organization is not None else None
        )

        campaign_row = session.get(Campaign, generation_input.campaign_id)
        campaign = (
            CampaignFacts(
                id=campaign_row.id,
                organization_id=campaign_row.organization_id,
                source_campaign_id=campaign_row.source_campaign_id,
            )
            if campaign_row is not None
            else None
        )
        if campaign is None or campaign.organization_id != org_id:
            # Do not read anything else for a campaign outside the tenant.
            return SnapshotFacts(
                campaign=campaign,
                organization_found=organization_found,
                organization_deletion_state=deletion_state,
            )

        generation_row = session.get(
            CampaignCountryGeneration, generation_input.generation_id
        )
        generation = (
            GenerationFacts(
                id=generation_row.id,
                campaign_id=generation_row.campaign_id,
                country_code=generation_row.country_code,
            )
            if generation_row is not None
            else None
        )
        target_country_selected = (
            session.exec(
                select(CampaignTargetCountry).where(
                    col(CampaignTargetCountry.campaign_id) == campaign.id,
                    col(CampaignTargetCountry.country_code)
                    == generation_input.target_country_code,
                )
            ).first()
            is not None
        )
        profile = self._load_profile(org_id)

        source_row = (
            session.get(Campaign, campaign.source_campaign_id)
            if campaign.source_campaign_id is not None
            else None
        )
        source = (
            CampaignFacts(
                id=source_row.id,
                organization_id=source_row.organization_id,
                source_campaign_id=source_row.source_campaign_id,
            )
            if source_row is not None
            else None
        )
        base = SnapshotFacts(
            campaign=campaign,
            organization_found=organization_found,
            organization_deletion_state=deletion_state,
            source_campaign=source,
            generation=generation,
            target_country_selected=target_country_selected,
            profile=profile,
        )
        if source is None or source.organization_id != org_id:
            return base

        version_row = session.exec(
            select(CampaignInputVersion)
            .where(col(CampaignInputVersion.campaign_id) == source.id)
            .order_by(col(CampaignInputVersion.version).desc())
        ).first()
        input_version = (
            InputVersionFacts(
                id=version_row.id,
                campaign_id=version_row.campaign_id,
                version=version_row.version,
                original_text=version_row.original_text,
                objective=version_row.objective.value
                if version_row.objective
                else None,
                source_country_code=version_row.source_country_code,
                source_language_code=version_row.source_language_code,
            )
            if version_row is not None
            else None
        )
        products, foreign_product_ids = self._load_products(source.id, org_id)
        assets, short_ids = self._load_assets(
            source.id, version_row.id if version_row is not None else None, org_id
        )
        return SnapshotFacts(
            campaign=base.campaign,
            organization_found=base.organization_found,
            organization_deletion_state=base.organization_deletion_state,
            source_campaign=base.source_campaign,
            generation=base.generation,
            target_country_selected=base.target_country_selected,
            input_version=input_version,
            products=products,
            foreign_product_ids=foreign_product_ids,
            profile=base.profile,
            assets=assets,
            source_short_ids=short_ids,
        )

    def _load_profile(self, org_id: UUID) -> ProfileFacts | None:
        row = self.session.exec(
            select(OrganizationProfile).where(
                col(OrganizationProfile.organization_id) == org_id
            )
        ).first()
        if row is None:
            return None
        market_ids = self.session.exec(
            select(OrganizationProfileMarket.market_id).where(
                col(OrganizationProfileMarket.organization_profile_id) == row.id
            )
        ).all()
        return ProfileFacts(
            id=row.id,
            description=row.description,
            positioning=row.positioning,
            market_ids=tuple(sorted(market_ids, key=str)),
        )

    def _load_products(
        self, source_campaign_id: UUID, org_id: UUID
    ) -> tuple[tuple[ProductFacts, ...], tuple[UUID, ...]]:
        linked = self.session.exec(
            select(Product.id, Product.organization_id)
            .join(CampaignProduct, col(CampaignProduct.product_id) == col(Product.id))
            .where(col(CampaignProduct.campaign_id) == source_campaign_id)
        ).all()
        owned_ids = [pid for pid, owner in linked if owner == org_id]
        foreign_ids = tuple(
            sorted((pid for pid, owner in linked if owner != org_id), key=str)
        )
        if not owned_ids:
            return (), foreign_ids
        rows = self.session.exec(
            select(Product).where(
                col(Product.id).in_(owned_ids),
                col(Product.organization_id) == org_id,
            )
        ).all()
        tiers = self.session.exec(
            select(ProductPriceTier).where(
                col(ProductPriceTier.product_id).in_(owned_ids)
            )
        ).all()
        tiers_by_product: dict[UUID, list[PriceTierFacts]] = {}
        for tier in tiers:
            tiers_by_product.setdefault(tier.product_id, []).append(
                PriceTierFacts(
                    id=tier.id,
                    start_date=tier.start_date,
                    end_date=tier.end_date,
                    price=tier.price,
                )
            )
        products = tuple(
            ProductFacts(
                id=row.id,
                name=row.name,
                description=row.description,
                price=row.price,
                event_start=row.event_start,
                event_end=row.event_end,
                venue=row.venue,
                venue_address=row.venue_address,
                price_tiers=tuple(tiers_by_product.get(row.id, [])),
            )
            for row in rows
        )
        return products, foreign_ids

    def _load_assets(
        self, source_campaign_id: UUID, input_version_id: UUID | None, org_id: UUID
    ) -> tuple[tuple[AssetFacts, ...], tuple[UUID, ...]]:
        facts: list[AssetFacts] = []

        def to_facts(
            asset: Asset, role: AssetRole, short_id: UUID | None
        ) -> AssetFacts:
            if asset.organization_id != org_id:
                return AssetFacts(
                    id=asset.id, role=role, owned=False, short_id=short_id
                )
            return AssetFacts(
                id=asset.id,
                role=role,
                owned=True,
                checksum=asset.checksum,
                mime=asset.mime,
                processing_status=asset.processing_status.value,
                short_id=short_id,
            )

        if input_version_id is not None:
            input_assets = self.session.exec(
                select(Asset)
                .join(
                    CampaignInputAsset,
                    col(CampaignInputAsset.asset_id) == col(Asset.id),
                )
                .where(
                    col(CampaignInputAsset.campaign_input_version_id)
                    == input_version_id
                )
            ).all()
            facts.extend(to_facts(asset, "input_asset", None) for asset in input_assets)

        short_rows = self.session.exec(
            select(Short.id, Asset)
            .join(Asset, col(Asset.id) == col(Short.asset_id))
            .where(col(Short.campaign_id) == source_campaign_id)
        ).all()
        facts.extend(
            to_facts(asset, "source_short", short_id) for short_id, asset in short_rows
        )
        # Only organization-owned shorts count as run inputs (loader rule).
        short_ids = tuple(
            sorted(
                (
                    short_id
                    for short_id, asset in short_rows
                    if asset.organization_id == org_id
                ),
                key=str,
            )
        )
        return tuple(facts), short_ids
