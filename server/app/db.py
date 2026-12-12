import logging

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError

from app.config import settings

logger = logging.getLogger(__name__)

# fail in 5 seconds instead of the default 30
client: AsyncMongoClient = AsyncMongoClient(
    settings.mongodb_uri,
    serverSelectionTimeoutMS=5000,
)
database: AsyncDatabase = client[settings.db_name]


async def check_database() -> bool:
    try:
        await client.admin.command("ping")
        return True
    except PyMongoError as error:
        logger.error("Database check failed: %s", error)
        return False


async def close_database() -> None:
    await client.close()