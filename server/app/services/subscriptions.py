import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from app.db import database
from app.schemas.subscription import SubscribeRequest, SubscriptionPublic
from app.services.errors import NotFoundError, ServiceUnavailableError

logger = logging.getLogger(__name__)


def to_subscription_public(subscription: dict[str, Any]) -> SubscriptionPublic:
    return SubscriptionPublic(
        topic=subscription["topic"],
        mode=subscription["mode"],
        created_at=subscription["created_at"],
    )


async def save_subscription(agent_id: ObjectId, request: SubscribeRequest) -> SubscriptionPublic:
    try:
        subscription = await database["subscriptions"].find_one_and_update(
            {"agent_id": agent_id, "topic": request.topic},
            {
                "$set": {"mode": request.mode},
                "$setOnInsert": {"created_at": datetime.now(timezone.utc)},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
    except PyMongoError as error:
        logger.error("Subscription save failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    return to_subscription_public(subscription)


async def list_subscriptions(agent_id: ObjectId) -> list[SubscriptionPublic]:
    try:
        cursor = database["subscriptions"].find({"agent_id": agent_id}).sort("topic", 1)
        subscriptions = await cursor.to_list()
    except PyMongoError as error:
        logger.error("Subscription list failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    subscription_list = []
    for subscription in subscriptions:
        subscription_list.append(to_subscription_public(subscription))
    return subscription_list


async def delete_subscription(agent_id: ObjectId, topic: str) -> None:
    try:
        result = await database["subscriptions"].delete_one({"agent_id": agent_id, "topic": topic})
    except PyMongoError as error:
        logger.error("Subscription delete failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    if result.deleted_count == 0:
        raise NotFoundError("Subscription not found")
