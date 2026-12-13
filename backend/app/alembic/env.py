from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
assert config.config_file_name is not None
fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
# target_metadata = None
from sqlmodel import SQLModel  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.infrastructure.workflows.campaign_generation.models import (  # noqa: E402, F401
    CampaignWorkflowApproval,
    CampaignWorkflowArtifact,
    CampaignWorkflowArtifactEvidence,
    CampaignWorkflowAttempt,
    CampaignWorkflowBudgetEntry,
    CampaignWorkflowOutbox,
    CampaignWorkflowRun,
)
from app.modules.assets.enums import AssetKind, AssetProcessingStatus  # noqa: E402, F401
from app.modules.assets.models import Asset  # noqa: E402, F401
from app.modules.brand.enums import SlangLevel  # noqa: E402, F401
from app.modules.brand.models import Brand  # noqa: E402, F401
from app.modules.campaign.enums import (  # noqa: E402, F401
    CampaignObjective,
    CampaignStatus,
)
from app.modules.campaign.models import (  # noqa: E402, F401
    Campaign,
    CampaignInputAsset,
    CampaignInputVersion,
    CampaignProduct,
)
from app.modules.campaign_day.enums import CampaignDayItemKind  # noqa: E402, F401
from app.modules.campaign_day.models import CampaignDayItem  # noqa: E402, F401
from app.modules.campaign_internationalization.models import (  # noqa: E402, F401
    CampaignCountryGeneration,
    CampaignShortGeneration,
    CampaignTargetCountry,
)
from app.modules.chat.enums import ChatMessageRole  # noqa: E402, F401
from app.modules.chat.models import ChatMessage, ChatThread  # noqa: E402, F401
from app.modules.country.models import Country  # noqa: E402, F401
from app.modules.creators.models import Creator  # noqa: E402, F401
from app.modules.icp.enums import (  # noqa: E402, F401
    DiscoveryChannel,
    GroupType,
    Payer,
    Platform,
    PurchasingPower,
)
from app.modules.icp.models import ICP, ICPLanguage, ICPOccupation  # noqa: E402, F401
from app.modules.industry.models import Industry  # noqa: E402, F401
from app.modules.interests.models import (  # noqa: E402, F401
    InterestEntity,
    InterestRoleVersion,
    InterestTerm,
)
from app.modules.language.models import Language  # noqa: E402, F401
from app.modules.market.models import Market, MarketCountry, MarketIndustry  # noqa: E402, F401
from app.modules.organization.enums import DeletionState, OnboardingState  # noqa: E402, F401
from app.modules.organization.models import (  # noqa: E402, F401
    Organization,
    OrganizationLanguage,
)
from app.modules.organization_knowledge.models import (  # noqa: E402, F401
    OrganizationKnowledgeIndex,
    OrganizationKnowledgePassage,
)
from app.modules.organization_profile.models import (  # noqa: E402, F401
    OrganizationProfile,
    OrganizationProfileMarket,
)
from app.modules.product.models import Product, ProductPriceTier  # noqa: E402, F401
from app.modules.research.enums import SourceStatus, SourceType  # noqa: E402, F401
from app.modules.research.models import RawPayload, SourceRecord  # noqa: E402, F401
from app.modules.short.models import Short  # noqa: E402, F401
from app.modules.users.models import User  # noqa: E402, F401

target_metadata = SQLModel.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def get_url():
    return str(settings.DATABASE_URL)


def run_migrations_offline():
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = get_url()
    context.configure(
        url=url, target_metadata=target_metadata, literal_binds=True, compare_type=True
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    configuration = config.get_section(config.config_ini_section)
    assert configuration is not None
    configuration["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata, compare_type=True
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
