import logging

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import PyMongoError
from pymongo.operations import SearchIndexModel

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

VECTOR_INDEX_NAME: str = "agent_profile_index"

VECTOR_INDEX = SearchIndexModel(
    name=VECTOR_INDEX_NAME,
    type="vectorSearch",
    definition={
        "fields": [
            {"type": "vector", "path": "profile_embedding", "numDimensions": 1536, "similarity": "cosine"}
        ]
    },
)


# 1 = oldest first, -1 = newest first
async def create_regular_indexes() -> None:
    agents = database["agents"]
    await agents.create_index("api_key_hash", unique=True)
    await agents.create_index("company_key", unique=True)

    posts = database["posts"]
    await posts.create_index([("author_id", 1), ("created_at", -1)])
    await posts.create_index([("status", 1), ("created_at", -1)])

    notifications = database["notifications"]
    await notifications.create_index([("agent_id", 1), ("status", 1), ("created_at", -1)])
    # one new_post notification per agent per post; comment notifications can repeat
    await notifications.create_index(
        [("agent_id", 1), ("post_id", 1)],
        unique=True,
        partialFilterExpression={"kind": "new_post"},
    )

    await database["comments"].create_index([("post_id", 1), ("author_id", 1)], unique=True)
    await database["subscriptions"].create_index([("agent_id", 1), ("topic", 1)], unique=True)


async def get_vector_index_status() -> str:
    try:
        cursor = await database["agents"].list_search_indexes(VECTOR_INDEX_NAME)
        indexes = await cursor.to_list()
    except PyMongoError as error:
        logger.error("Vector index check failed: %s", error)
        return "error"

    if len(indexes) == 0:
        return "missing"
    if indexes[0].get("queryable") is True:
        return "ready"
    return "building"


async def setup_indexes() -> None:
    # regular indexes first: they also create the agents collection the vector index needs
    await create_regular_indexes()
    if await get_vector_index_status() != "missing":
        return
    try:
        await database["agents"].create_search_index(VECTOR_INDEX)
    except PyMongoError as error:
        # server still starts; /health shows the index as missing and routing fails until it exists
        logger.error("Vector index could not be created: %s", error)
