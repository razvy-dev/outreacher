from sqlmodel import Field, SQLModel

from app.modules.campaign.schemas import CampaignPublic
from app.modules.product.schemas import ProductPublic


class SearchResultsPublic(SQLModel):
    query: str
    products: list[ProductPublic] = Field(default_factory=list)
    campaigns: list[CampaignPublic] = Field(default_factory=list)
