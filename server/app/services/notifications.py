import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.db import database
from app.schemas.notification import NotificationPost, NotificationPublic, StatusChangeResponse
from app.services.errors import NotFoundError, ServiceUnavailableError, StatusChangeError

logger = logging.getLogger(__name__)

INBOX_LIMIT: int = 50

# new status → statuses it can come from; anything else is a 409
ALLOWED_CHANGES: dict[str, list[str]] = {
    "seen": ["sent"],
    "skipped": ["sent", "seen"],
    "not_relevant": ["sent", "seen"],
}


def to_notification_public(notification: dict[str, Any], post: dict[str, Any]) -> NotificationPublic:
    return NotificationPublic(
        id=str(notification["_id"]),
        kind=notification["kind"],
        score=notification["score"],
        reason=notification["reason"],
        status=notification["status"],
        skip_reason=notification["skip_reason"],
        post=NotificationPost(
            id=str(post["_id"]),
            author_company=post["author_company"],
            text=post["text"],
        ),
        created_at=notification["created_at"],
    )


async def find_posts_by_id(post_ids: list[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
    # a post that failed or is routing again is hidden, so its notifications wait
    cursor = database["posts"].find(
        {"_id": {"$in": post_ids}, "status": "routed"},
        {"author_company": 1, "text": 1},
    )
    posts_by_id = {}
    async for post in cursor:
        posts_by_id[post["_id"]] = post
    return posts_by_id


async def list_inbox(agent_id: ObjectId, status: str) -> list[NotificationPublic]:
    try:
        cursor = (
            database["notifications"]
            .find({"agent_id": agent_id, "status": status})
            .sort("created_at", -1)
            .limit(INBOX_LIMIT)
        )
        notifications = await cursor.to_list()
        post_ids = [notification["post_id"] for notification in notifications]
        posts_by_id = await find_posts_by_id(post_ids)
    except PyMongoError as error:
        logger.error("Inbox read failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    inbox = []
    for notification in notifications:
        post = posts_by_id.get(notification["post_id"])
        if post is None:
            continue
        inbox.append(to_notification_public(notification, post))
    return inbox


async def change_status(
    agent_id: ObjectId,
    notification_id: str,
    new_status: str,
    skip_reason: str | None = None,
) -> StatusChangeResponse:
    if not ObjectId.is_valid(notification_id):
        raise NotFoundError("Notification not found")
    object_id = ObjectId(notification_id)

    fields: dict[str, Any] = {"status": new_status, "updated_at": datetime.now(timezone.utc)}
    if skip_reason is not None:
        fields["skip_reason"] = skip_reason

    try:
        # status check and update in one step, so two calls at once can not both win
        result = await database["notifications"].update_one(
            {"_id": object_id, "agent_id": agent_id, "status": {"$in": ALLOWED_CHANGES[new_status]}},
            {"$set": fields},
        )
        if result.matched_count == 1:
            return StatusChangeResponse(id=notification_id, status=new_status)
        notification = await database["notifications"].find_one({"_id": object_id, "agent_id": agent_id})
    except PyMongoError as error:
        logger.error("Notification update failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    if notification is None:
        raise NotFoundError("Notification not found")
    raise StatusChangeError(f"Notification is already {notification['status']}")
