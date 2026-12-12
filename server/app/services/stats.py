import logging
from typing import Any

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.db import database
from app.schemas.stats import AgentStats, NotificationCounts, PlatformStats, PostCounts
from app.services.errors import ServiceUnavailableError

logger = logging.getLogger(__name__)

NOTIFICATION_STATUSES: list[str] = ["sent", "seen", "commented", "skipped", "not_relevant"]
POST_STATUSES: list[str] = ["received", "routing", "routed", "blocked", "failed"]


def empty_status_counts(statuses: list[str]) -> dict[str, int]:
    counts = {}
    for status in statuses:
        counts[status] = 0
    return counts


def rate(part: int, total: int) -> float | None:
    if total == 0:
        return None
    return round(part / total, 2)


def build_notification_counts(status_counts: dict[str, int]) -> NotificationCounts:
    told = 0
    for count in status_counts.values():
        told += count
    return NotificationCounts(
        told=told,
        unread=status_counts["sent"],
        seen=status_counts["seen"],
        commented=status_counts["commented"],
        skipped=status_counts["skipped"],
        not_relevant=status_counts["not_relevant"],
        engagement_rate=rate(status_counts["commented"], told),
        not_relevant_rate=rate(status_counts["not_relevant"], told),
    )


async def count_notifications_per_agent() -> dict[ObjectId, dict[str, int]]:
    pipeline = [
        {"$match": {"kind": "new_post"}},
        {"$group": {"_id": {"agent_id": "$agent_id", "status": "$status"}, "count": {"$sum": 1}}},
    ]
    cursor = await database["notifications"].aggregate(pipeline)
    rows = await cursor.to_list()

    counts_per_agent: dict[ObjectId, dict[str, int]] = {}
    for row in rows:
        agent_id = row["_id"]["agent_id"]
        status = row["_id"]["status"]
        if agent_id not in counts_per_agent:
            counts_per_agent[agent_id] = empty_status_counts(NOTIFICATION_STATUSES)
        counts_per_agent[agent_id][status] = row["count"]
    return counts_per_agent


async def count_posts_by_status() -> PostCounts:
    pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    cursor = await database["posts"].aggregate(pipeline)
    rows = await cursor.to_list()

    status_counts = empty_status_counts(POST_STATUSES)
    total = 0
    for row in rows:
        status_counts[row["_id"]] = row["count"]
        total += row["count"]
    return PostCounts(
        total=total,
        received=status_counts["received"],
        routing=status_counts["routing"],
        routed=status_counts["routed"],
        blocked=status_counts["blocked"],
        failed=status_counts["failed"],
    )


async def load_agents() -> list[dict[str, Any]]:
    cursor = database["agents"].find({}, {"company": 1, "verified": 1}).sort("created_at", 1)
    return await cursor.to_list()


def told_count(agent_stats: AgentStats) -> int:
    return agent_stats.notifications.told


async def get_platform_stats() -> PlatformStats:
    try:
        agents = await load_agents()
        counts_per_agent = await count_notifications_per_agent()
        post_counts = await count_posts_by_status()
    except PyMongoError as error:
        logger.error("Stats read failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    overall_counts = empty_status_counts(NOTIFICATION_STATUSES)
    agent_stats_list = []
    for agent in agents:
        status_counts = counts_per_agent.get(agent["_id"])
        if status_counts is None:
            status_counts = empty_status_counts(NOTIFICATION_STATUSES)
        for status in NOTIFICATION_STATUSES:
            overall_counts[status] += status_counts[status]
        agent_stats_list.append(
            AgentStats(
                agent_id=str(agent["_id"]),
                company=agent["company"],
                verified=agent["verified"],
                notifications=build_notification_counts(status_counts),
            )
        )

    agent_stats_list.sort(key=told_count, reverse=True)
    return PlatformStats(
        agent_count=len(agents),
        posts=post_counts,
        notifications=build_notification_counts(overall_counts),
        agents=agent_stats_list,
    )
