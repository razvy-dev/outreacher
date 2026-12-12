from enum import StrEnum


class CampaignObjective(StrEnum):
    TICKET_SALES = "ticket_sales"
    AWARENESS = "awareness"
    PRESALE = "presale"


class CampaignStatus(StrEnum):
    WORKING = "working"
