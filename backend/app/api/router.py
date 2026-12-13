from fastapi import APIRouter

from app.modules.assets.router import router as assets_router
from app.modules.auth.router import router as auth_router
from app.modules.brand.router import router as brand_router
from app.modules.campaign.router import router as campaign_router
from app.modules.campaign_day.router import router as campaign_day_router
from app.modules.campaign_internationalization.router import (
    router as campaign_internationalization_router,
)
from app.modules.campaign_workflow.creator_analogs_router import (
    router as creator_analogs_router,
)
from app.modules.campaign_workflow.export_router import (
    router as campaign_workflow_export_router,
)
from app.modules.campaign_workflow.router import router as campaign_workflow_router
from app.modules.chat.router import router as chat_router
from app.modules.country.router import router as country_router
from app.modules.health.router import router as health_router
from app.modules.icp.router import router as icp_router
from app.modules.industry.router import router as industry_router
from app.modules.interests.router import router as interests_router
from app.modules.language.router import router as language_router
from app.modules.market.router import router as market_router
from app.modules.onboarding.router import router as onboarding_router
from app.modules.organization.router import router as organization_router
from app.modules.organization_knowledge.router import (
    router as organization_knowledge_router,
)
from app.modules.organization_profile.router import (
    router as organization_profile_router,
)
from app.modules.product.router import router as product_router
from app.modules.research.router import router as research_router
from app.modules.search.router import router as search_router
from app.modules.short.router import router as short_router
from app.modules.users.router import router as users_router

# from app.modules.creators.router import router as creators_router
api_router = APIRouter()
api_router.include_router(assets_router)
api_router.include_router(brand_router)
api_router.include_router(campaign_router)
api_router.include_router(campaign_day_router)
api_router.include_router(campaign_internationalization_router)
api_router.include_router(campaign_workflow_router)
api_router.include_router(creator_analogs_router)
api_router.include_router(campaign_workflow_export_router)
api_router.include_router(chat_router)
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(health_router)
api_router.include_router(country_router)
# api_router.include_router(creators_router)
api_router.include_router(industry_router)
api_router.include_router(interests_router)
api_router.include_router(icp_router)
api_router.include_router(language_router)
api_router.include_router(market_router)
api_router.include_router(onboarding_router)
api_router.include_router(organization_router)
api_router.include_router(organization_profile_router)
api_router.include_router(organization_knowledge_router)
api_router.include_router(product_router)
api_router.include_router(research_router)
api_router.include_router(search_router)
api_router.include_router(short_router)
