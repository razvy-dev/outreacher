import uuid

from sqlmodel import Session, col, select

from app.modules.campaign_day.models import CampaignDayItem


class CampaignDayItemRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def save(self, item: CampaignDayItem) -> CampaignDayItem:
        self.session.add(item)
        self.session.commit()
        self.session.refresh(item)
        return item

    def list_for_campaign(self, campaign_id: uuid.UUID) -> list[CampaignDayItem]:
        statement = (
            select(CampaignDayItem)
            .where(col(CampaignDayItem.campaign_id) == campaign_id)
            .order_by(
                col(CampaignDayItem.day),
                col(CampaignDayItem.created_at),
                col(CampaignDayItem.id),
            )
        )
        return list(self.session.exec(statement).all())

    def get_for_campaign(
        self, item_id: uuid.UUID, campaign_id: uuid.UUID
    ) -> CampaignDayItem | None:
        statement = select(CampaignDayItem).where(
            col(CampaignDayItem.id) == item_id,
            col(CampaignDayItem.campaign_id) == campaign_id,
        )
        return self.session.exec(statement).first()

    def delete(self, item: CampaignDayItem) -> None:
        self.session.delete(item)
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()
