from typing import Any

from langgraph.graph import END, START, StateGraph

from app.infrastructure.workflows.campaign_generation.nodes.localize_campaign import (
    build_localize_campaign_node,
)
from app.infrastructure.workflows.campaign_generation.nodes.localize_shorts import (
    build_localize_shorts_node,
)
from app.infrastructure.workflows.campaign_generation.services import (
    CampaignGenerationServices,
)
from app.infrastructure.workflows.campaign_generation.state import (
    CampaignGenerationState,
)


def build_campaign_generation_graph(
    services: CampaignGenerationServices,
) -> Any:
    """Wire campaign-copy localization before per-Short localization."""
    builder = StateGraph(CampaignGenerationState)
    builder.add_node("localize_campaign", build_localize_campaign_node(services))
    builder.add_node("localize_shorts", build_localize_shorts_node(services))
    builder.add_edge(START, "localize_campaign")
    builder.add_edge("localize_campaign", "localize_shorts")
    builder.add_edge("localize_shorts", END)
    return builder.compile()
