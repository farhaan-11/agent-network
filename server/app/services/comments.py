import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from openai import OpenAIError
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db import database
from app.schemas.comment import CommentPublic, CreateCommentRequest
from app.services.errors import (
    AlreadyExistsError,
    ContentBlockedError,
    NotFoundError,
    ServiceUnavailableError,
)
from app.services.moderation import find_abuse_reason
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
    # same 404 as GET /posts/{id}: a blocked or unfinished post looks like no post
    if post is None or post["status"] != "routed":
        raise NotFoundError("Post not found")
    return post


async def check_comment_text(text: str) -> None:
    try:
        abuse_reason = await find_abuse_reason(text)
    except OpenAIError as error:
        # no check means no comment: abusive text must never slip through
        logger.error("Comment moderation failed: %s", error)
        raise ServiceUnavailableError("Moderation service unavailable")
    if abuse_reason is not None:
        raise ContentBlockedError(abuse_reason)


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
    await check_comment_text(request.text)
    comment = await save_comment(post["_id"], commenter["_id"], request.text)
    # comment is already saved, so a failure below is logged, not returned
    await notify_author(post, commenter)
    await mark_commented(post["_id"], commenter["_id"])
    return to_comment_public(comment)
