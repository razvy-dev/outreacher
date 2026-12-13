import uuid

from sqlmodel import Session, col, func, select

from app.modules.creators.models import Creator


class CreatorRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, creator: Creator) -> Creator:
        self.session.add(creator)
        self.session.commit()
        self.session.refresh(creator)
        return creator

    def get(self, creator_id: uuid.UUID) -> Creator | None:
        return self.session.get(Creator, creator_id)

    def list_for_organization(self, organization_id: uuid.UUID) -> list[Creator]:
        return list(
            self.session.exec(
                select(Creator)
                .where(col(Creator.organization_id) == organization_id)
                .order_by(col(Creator.created_at).desc())
            ).all()
        )

    def find_by_platform(
        self,
        organization_id: uuid.UUID,
        platform: str,
        external_id: str,
    ) -> Creator | None:
        return self.session.exec(
            select(Creator).where(
                col(Creator.organization_id) == organization_id,
                col(Creator.platform) == platform,
                col(Creator.external_id) == external_id,
            )
        ).first()

    def find_by_username(
        self, organization_id: uuid.UUID, platform: str, username: str
    ) -> Creator | None:
        return self.session.exec(
            select(Creator).where(
                col(Creator.organization_id) == organization_id,
                col(Creator.platform) == platform,
                func.lower(col(Creator.username)) == username.lower(),
            )
        ).first()

    def find_by_contact_email(
        self, organization_id: uuid.UUID, email: str
    ) -> Creator | None:
        return self.session.exec(
            select(Creator).where(
                col(Creator.organization_id) == organization_id,
                func.lower(col(Creator.contact_email)) == email.lower(),
            )
        ).first()

    def find_by_profile_url(
        self, organization_id: uuid.UUID, profile_url: str
    ) -> Creator | None:
        return self.session.exec(
            select(Creator).where(
                col(Creator.organization_id) == organization_id,
                col(Creator.profile_url) == profile_url,
            )
        ).first()

    def delete(self, creator: Creator) -> None:
        self.session.delete(creator)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
