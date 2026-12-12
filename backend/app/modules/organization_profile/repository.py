import uuid

from sqlmodel import Session, col, select

from app.modules.organization_profile.models import (
    OrganizationProfile,
    OrganizationProfileMarket,
)


class OrganizationProfileRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self, profile: OrganizationProfile, market_ids: list[uuid.UUID]
    ) -> OrganizationProfile:
        self.session.add(profile)
        self.session.flush()
        self.session.add_all(
            [
                OrganizationProfileMarket(
                    organization_profile_id=profile.id, market_id=market_id
                )
                for market_id in market_ids
            ]
        )
        self.session.commit()
        self.session.refresh(profile)
        return profile

    def get_by_organization(
        self, organization_id: uuid.UUID
    ) -> OrganizationProfile | None:
        statement = select(OrganizationProfile).where(
            col(OrganizationProfile.organization_id) == organization_id
        )
        return self.session.exec(statement).first()

    def update(
        self, profile: OrganizationProfile, market_ids: list[uuid.UUID] | None
    ) -> OrganizationProfile:
        if market_ids is not None:
            for row in self.session.exec(
                select(OrganizationProfileMarket).where(
                    col(OrganizationProfileMarket.organization_profile_id) == profile.id
                )
            ).all():
                self.session.delete(row)
            self.session.flush()
            self.session.add_all(
                [
                    OrganizationProfileMarket(
                        organization_profile_id=profile.id, market_id=market_id
                    )
                    for market_id in market_ids
                ]
            )
        self.session.add(profile)
        self.session.commit()
        self.session.refresh(profile)
        return profile

    def get_market_ids(self, profile_id: uuid.UUID) -> list[uuid.UUID]:
        statement = (
            select(OrganizationProfileMarket.market_id)
            .where(OrganizationProfileMarket.organization_profile_id == profile_id)
            .order_by(col(OrganizationProfileMarket.market_id))
        )
        return list(self.session.exec(statement).all())

    def rollback(self) -> None:
        self.session.rollback()
