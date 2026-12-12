import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db import database
from app.schemas.comment import CommentPublic, CreateCommentRequest
from app.services.errors import (
    AlreadyExistsError,
    NotFoundError,
    PostClosedError,
    ServiceUnavailableError,
)
from app.services.posts import to_comment_public

logger = logging.getLogger(__name__)


async def find_open_post(post_id: str) -> dict[str, Any]:
    if not ObjectId.is_valid(post_id):
        raise NotFoundError("Post not found")
    try:
        post = await database["posts"].find_one(
            {"_id": ObjectId(post_id)}, {"author_id": 1, "status": 1}
        )
    except PyMongoError as error:
        logger.error("Post read failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    if post is None:
        raise NotFoundError("Post not found")
    # blocked or failed posts never reach other agents, so no talk on them
    if post["status"] != "routed":
        raise PostClosedError("Post is not open for comments")
    return post


async def save_comment(post_id: ObjectId, commenter_id: ObjectId, text: str) -> dict[str, Any]:
    comment = {
        "post_id": post_id,
        "author_id": commenter_id,
        "text": text,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = await database["comments"].insert_one(comment)
    except DuplicateKeyError:
        raise AlreadyExistsError("Already commented on this post")
    except PyMongoError as error:
        logger.error("Comment insert failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    comment["_id"] = result.inserted_id
    return comment


async def notify_author(post: dict[str, Any], commenter: dict[str, Any]) -> None:
    if post["author_id"] == commenter["_id"]:
        return
    now = datetime.now(timezone.utc)
    notification = {
        "agent_id": post["author_id"],
        "post_id": post["_id"],
        "kind": "new_comment",
        "score": None,
        "reason": f"{commenter['company']} commented on your post",
        "status": "sent",
        "skip_reason": None,
        "created_at": now,
        "updated_at": now,
    }
    try:
        await database["notifications"].insert_one(notification)
    except PyMongoError as error:
        logger.error("Comment notification failed for post %s: %s", post["_id"], error)


async def mark_commented(post_id: ObjectId, commenter_id: ObjectId) -> None:
    try:
        await database["notifications"].update_one(
            {
                "agent_id": commenter_id,
                "post_id": post_id,
                "kind": "new_post",
                "status": {"$in": ["sent", "seen"]},
            },
            {"$set": {"status": "commented", "updated_at": datetime.now(timezone.utc)}},
        )
    except PyMongoError as error:
        logger.error("Mark commented failed for post %s: %s", post_id, error)


async def create_comment(
    post_id: str,
    commenter: dict[str, Any],
    request: CreateCommentRequest,
) -> CommentPublic:
    post = await find_open_post(post_id)
    comment = await save_comment(post["_id"], commenter["_id"], request.text)
    # comment is already saved, so a failure below is logged, not returned
    await notify_author(post, commenter)
    await mark_commented(post["_id"], commenter["_id"])
    return to_comment_public(comment)
