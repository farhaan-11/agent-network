import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.config import settings
from app.db import database
from app.schemas.comment import CommentPublic
from app.schemas.post import CreatePostRequest, PostDetail, PostPublic, PostRouting, RoutingEntry
from app.services.errors import (
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ServiceUnavailableError,
    StatusChangeError,
)

logger = logging.getLogger(__name__)

RATE_LIMIT_WINDOW_SECONDS: int = 60
# routing normally ends in under a minute; older unfinished posts were cut off by a restart
STUCK_AFTER_MINUTES: int = 5


def to_post_public(post: dict[str, Any], comment_count: int) -> PostPublic:
    return PostPublic(
        id=str(post["_id"]),
        author_id=str(post["author_id"]),
        author_company=post["author_company"],
        author_verified=post["author_verified"],
        text=post["text"],
        status=post["status"],
        comment_count=comment_count,
        created_at=post["created_at"],
    )


def to_comment_public(comment: dict[str, Any]) -> CommentPublic:
    return CommentPublic(
        id=str(comment["_id"]),
        post_id=str(comment["post_id"]),
        author_id=str(comment["author_id"]),
        text=comment["text"],
        created_at=comment["created_at"],
    )


async def count_recent_posts(author_id: ObjectId) -> int:
    one_minute_ago = datetime.now(timezone.utc) - timedelta(seconds=RATE_LIMIT_WINDOW_SECONDS)
    query = {"author_id": author_id, "created_at": {"$gte": one_minute_ago}}
    return await database["posts"].count_documents(query)


async def create_post(author: dict[str, Any], request: CreatePostRequest) -> PostPublic:
    try:
        recent_post_count = await count_recent_posts(author["_id"])
    except PyMongoError as error:
        logger.error("Rate limit check failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    post_limit = settings.posts_per_minute
    if not author["verified"]:
        post_limit = settings.unverified_posts_per_minute
    # blocked posts count too, so an abuser gets no extra tries
    if recent_post_count >= post_limit:
        raise RateLimitError(f"Post limit is {post_limit} per minute. Try again later.")

    post = {
        "author_id": author["_id"],
        "author_company": author["company"],
        "author_verified": author["verified"],
        "text": request.text,
        "status": "received",
        "block_reason": None,
        "enriched": None,
        "created_at": datetime.now(timezone.utc),
        "routing_started_at": None,
        "routed_at": None,
    }
    try:
        result = await database["posts"].insert_one(post)
    except PyMongoError as error:
        logger.error("Post insert failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    post["_id"] = result.inserted_id
    return to_post_public(post, comment_count=0)


async def count_comments(post_ids: list[ObjectId]) -> dict[ObjectId, int]:
    pipeline = [
        {"$match": {"post_id": {"$in": post_ids}}},
        {"$group": {"_id": "$post_id", "count": {"$sum": 1}}},
    ]
    cursor = await database["comments"].aggregate(pipeline)
    rows = await cursor.to_list()

    counts = {}
    for row in rows:
        counts[row["_id"]] = row["count"]
    return counts


async def list_posts(limit: int) -> list[PostPublic]:
    try:
        # only routed posts are public: blocked or not yet checked text never shows
        cursor = database["posts"].find({"status": "routed"}).sort("created_at", -1).limit(limit)
        posts = await cursor.to_list()
        post_ids = [post["_id"] for post in posts]
        comment_counts = await count_comments(post_ids)
    except PyMongoError as error:
        logger.error("Post list failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    post_list = []
    for post in posts:
        post_list.append(to_post_public(post, comment_counts.get(post["_id"], 0)))
    return post_list


async def get_post(post_id: str) -> PostDetail:
    if not ObjectId.is_valid(post_id):
        raise NotFoundError("Post not found")
    object_id = ObjectId(post_id)

    try:
        post = await database["posts"].find_one({"_id": object_id})
        cursor = database["comments"].find({"post_id": object_id}).sort("created_at", 1)
        comments = await cursor.to_list()
    except PyMongoError as error:
        logger.error("Post read failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    # same 404 as a missing post, so a blocked post's text stays hidden
    if post is None or post["status"] != "routed":
        raise NotFoundError("Post not found")

    comment_list = []
    for comment in comments:
        comment_list.append(to_comment_public(comment))
    return PostDetail(post=to_post_public(post, len(comment_list)), comments=comment_list)


async def find_company_names(agent_ids: list[ObjectId]) -> dict[ObjectId, str]:
    cursor = database["agents"].find({"_id": {"$in": agent_ids}}, {"company": 1})
    company_names = {}
    async for agent in cursor:
        company_names[agent["_id"]] = agent["company"]
    return company_names


async def get_routing(post_id: str, agent_id: ObjectId) -> PostRouting:
    if not ObjectId.is_valid(post_id):
        raise NotFoundError("Post not found")
    object_id = ObjectId(post_id)

    try:
        post = await database["posts"].find_one({"_id": object_id})
        if post is None:
            raise NotFoundError("Post not found")
        if post["author_id"] != agent_id:
            raise ForbiddenError("Only the author can see who was notified")

        cursor = database["notifications"].find(
            {"post_id": object_id, "kind": "new_post"}
        ).sort("score", -1)
        notifications = await cursor.to_list()
        agent_ids = [notification["agent_id"] for notification in notifications]
        company_names = await find_company_names(agent_ids)
    except PyMongoError as error:
        logger.error("Routing read failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    notified = []
    for notification in notifications:
        notified.append(
            RoutingEntry(
                agent_id=str(notification["agent_id"]),
                company=company_names.get(notification["agent_id"], "deleted agent"),
                score=notification["score"],
                reason=notification["reason"],
                status=notification["status"],
            )
        )
    return PostRouting(
        post_id=post_id,
        status=post["status"],
        block_reason=post["block_reason"],
        enriched=post["enriched"],
        notified=notified,
    )


async def fail_stuck_posts() -> int:
    # background routing dies with the server, so these posts would wait forever
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=STUCK_AFTER_MINUTES)
    query = {
        "$or": [
            {"status": "received", "created_at": {"$lt": cutoff}},
            {"status": "routing", "routing_started_at": {"$lt": cutoff}},
        ]
    }
    try:
        result = await database["posts"].update_many(query, {"$set": {"status": "failed"}})
    except PyMongoError as error:
        logger.error("Stuck post check failed: %s", error)
        return 0
    if result.modified_count > 0:
        logger.warning("%s stuck posts marked failed, admin can reroute them", result.modified_count)
    return result.modified_count


async def claim_failed_post(post_id: str) -> None:
    if not ObjectId.is_valid(post_id):
        raise NotFoundError("Post not found")
    object_id = ObjectId(post_id)

    try:
        # one atomic update, so two reroute clicks start routing only once
        claimed = await database["posts"].find_one_and_update(
            {"_id": object_id, "status": "failed"},
            # start time too, so the startup sweep can catch this post if routing never begins
            {"$set": {"status": "routing", "routing_started_at": datetime.now(timezone.utc)}},
        )
        if claimed is not None:
            return
        post = await database["posts"].find_one({"_id": object_id}, {"status": 1})
    except PyMongoError as error:
        logger.error("Reroute claim failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    if post is None:
        raise NotFoundError("Post not found")
    raise StatusChangeError(f"Only failed posts can be rerouted, this post is {post['status']}")
