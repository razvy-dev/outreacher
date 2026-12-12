import asyncio
import logging

from sqlmodel import Session

from app.core.config import settings
from app.core.database import engine
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate
from app.modules.users.service import UserService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def init() -> None:
    with Session(engine) as session:
        repository = UserRepository(session)
        if not repository.get_by_email(settings.FIRST_SUPERUSER):
            await UserService(session).create(
                UserCreate(
                    email=settings.FIRST_SUPERUSER,
                    password=settings.FIRST_SUPERUSER_PASSWORD,
                    is_superuser=True,
                ),
                send_welcome_email=False,
            )


async def main() -> None:
    logger.info("Creating initial data")
    await init()
    logger.info("Initial data created")


if __name__ == "__main__":
    asyncio.run(main())
