import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId
from openai import OpenAIError
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.config import settings
from app.db import VECTOR_INDEX_NAME, database
from app.llm import chat_json, embed_text
from app.prompts import ENRICH_PROMPT, JUDGE_PROMPT, build_judge_input, wrap_post_as_data
from app.schemas.post import EnrichedPost
from app.schemas.routing import (
    CandidateAgent,
    JudgeOutput,
    PreviewCandidate,
    RelevantAgent,
    RoutePreviewRequest,
    RoutePreviewResponse,
    ScoredAgent,
    TopicSubscribers,
)
from app.services.errors import NotFoundError, ServiceUnavailableError
from app.services.moderation import find_abuse_reason

logger = logging.getLogger(__name__)

MAX_ATTEMPTS: int = 2
# Atlas needs numCandidates >= limit and allows at most 10,000; about 10x limit keeps results accurate
CANDIDATES_PER_RESULT: int = 10
MIN_NUM_CANDIDATES: int = 100
MAX_NUM_CANDIDATES: int = 10_000


def search_sizes(excluded_count: int) -> tuple[int, int]:
    # extra room, because excluded agents can be in the results
    limit = min(settings.top_k + excluded_count, MAX_NUM_CANDIDATES)
    num_candidates = max(MIN_NUM_CANDIDATES, limit * CANDIDATES_PER_RESULT)
    num_candidates = min(num_candidates, MAX_NUM_CANDIDATES)
    return limit, num_candidates


async def analyze_post_text(post_text: str) -> EnrichedPost:
    user_prompt = wrap_post_as_data(post_text)
    llm_output = await chat_json(ENRICH_PROMPT, user_prompt)
    return EnrichedPost.model_validate(llm_output)


def find_safety_reason(enriched: EnrichedPost) -> str | None:
    # None means enrich found nothing unsafe
    if enriched.commands_platform:
        return "Tries to give orders to the platform"
    if enriched.safety_flag:
        return enriched.safety_reason or "Flagged as unsafe"
    return None


def build_search_text(post_text: str, enriched: EnrichedPost) -> str:
    # same field style as agent profiles, so both texts are compared fairly
    lines = [
        f"Post: {post_text}",
        f"Type: {enriched.type}",
        f"Topics: {', '.join(enriched.topics)}",
        f"Industries: {', '.join(enriched.industries)}",
        f"Who might care: {enriched.who_might_care}",
    ]
    return "\n".join(lines)


def to_candidate(agent: dict[str, Any]) -> CandidateAgent:
    return CandidateAgent(
        agent_id=str(agent["_id"]),
        company=agent["company"],
        industry=agent["industry"],
        description=agent["description"],
        interests=agent["interests"],
        tags=agent["tags"],
        not_interested_in=agent["not_interested_in"],
        vector_score=agent["vector_score"],
    )


async def shortlist_agents(
    post_text: str,
    enriched: EnrichedPost,
    excluded_agent_ids: set[str],
) -> list[CandidateAgent]:
    search_text = build_search_text(post_text, enriched)
    query_vector = await embed_text(search_text)
    limit, num_candidates = search_sizes(len(excluded_agent_ids))

    pipeline = [
        {
            "$vectorSearch": {
                "index": VECTOR_INDEX_NAME,
                "path": "profile_embedding",
                "queryVector": query_vector,
                "numCandidates": num_candidates,
                "limit": limit,
            }
        },
        {
            "$project": {
                "company": 1,
                "industry": 1,
                "description": 1,
                "interests": 1,
                "tags": 1,
                "not_interested_in": 1,
                "vector_score": {"$meta": "vectorSearchScore"},
            }
        },
    ]
    cursor = await database["agents"].aggregate(pipeline)
    results = await cursor.to_list()

    candidates = []
    for agent in results:
        if str(agent["_id"]) in excluded_agent_ids:
            continue
        candidates.append(to_candidate(agent))
    return candidates[: settings.top_k]


def label_candidates(candidates: list[CandidateAgent]) -> dict[str, CandidateAgent]:
    labeled_candidates = {}
    for number, candidate in enumerate(candidates, start=1):
        labeled_candidates[f"agent_{number}"] = candidate
    return labeled_candidates


async def score_candidates(
    post_text: str,
    author_company: str,
    author_industry: str,
    enriched: EnrichedPost,
    candidates: list[CandidateAgent],
) -> list[ScoredAgent]:
    if not candidates:
        return []

    labeled_candidates = label_candidates(candidates)
    user_prompt = build_judge_input(
        post_text, author_company, author_industry, enriched, labeled_candidates
    )
    llm_output = await chat_json(JUDGE_PROMPT, user_prompt)
    judge_output = JudgeOutput.model_validate(llm_output)

    scored_agents = []
    for result in judge_output.results:
        # pop: an unknown or repeated label finds nothing and is skipped
        candidate = labeled_candidates.pop(result.agent_label, None)
        if candidate is None:
            continue
        scored_agents.append(
            ScoredAgent(
                agent_id=candidate.agent_id,
                company=candidate.company,
                score=result.score,
                reason=result.reason,
            )
        )
    return scored_agents


def keep_relevant(scored_agents: list[ScoredAgent]) -> list[RelevantAgent]:
    relevant_agents = []
    for agent in scored_agents:
        if agent.score < settings.relevance_threshold:
            continue
        relevant_agents.append(
            RelevantAgent(
                agent_id=agent.agent_id,
                company=agent.company,
                score=agent.score,
                reason=agent.reason,
            )
        )
    return relevant_agents


async def find_subscribers(topics: list[str], author_id: ObjectId) -> TopicSubscribers:
    subscribers = TopicSubscribers()
    if not topics:
        return subscribers

    cursor = database["subscriptions"].find({"topic": {"$in": topics}})
    async for subscription in cursor:
        agent_id = str(subscription["agent_id"])
        if subscription["mode"] == "mute":
            subscribers.muted_agent_ids.add(agent_id)
        else:
            subscribers.followers[agent_id] = subscription["topic"]

    # mute wins over follow
    for agent_id in subscribers.muted_agent_ids:
        subscribers.followers.pop(agent_id, None)
    subscribers.followers.pop(str(author_id), None)
    return subscribers


async def build_follower_agents(followers: dict[str, str]) -> list[RelevantAgent]:
    if not followers:
        return []
    follower_ids = []
    for agent_id in followers:
        follower_ids.append(ObjectId(agent_id))

    follower_agents = []
    cursor = database["agents"].find({"_id": {"$in": follower_ids}}, {"company": 1})
    async for agent in cursor:
        agent_id = str(agent["_id"])
        follower_agents.append(
            RelevantAgent(
                agent_id=agent_id,
                company=agent["company"],
                score=None,
                reason=f"follows {followers[agent_id]}",
            )
        )
    return follower_agents


async def update_post(post_id: ObjectId, fields: dict[str, Any]) -> None:
    await database["posts"].update_one({"_id": post_id}, {"$set": fields})


async def find_author(author_id: ObjectId) -> dict[str, Any]:
    author = await database["agents"].find_one(
        {"_id": author_id}, {"company": 1, "industry": 1, "verified": 1}
    )
    if author is None:
        raise ValueError("Author not found")
    return author


def judge_score(agent: RelevantAgent) -> float:
    return agent.score or 0.0


def limit_unverified_reach(
    judged_agents: list[RelevantAgent],
    follower_agents: list[RelevantAgent],
) -> list[RelevantAgent]:
    # strongest judge matches first; followers last, so a fake agent can not reach a whole topic
    ranked_agents = sorted(judged_agents, key=judge_score, reverse=True)
    ranked_agents.extend(follower_agents)
    return ranked_agents[: settings.unverified_max_notifications]


async def is_under_daily_cap(agent_id: ObjectId) -> bool:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    sent_count = await database["notifications"].count_documents(
        {"agent_id": agent_id, "kind": "new_post", "created_at": {"$gte": since}}
    )
    return sent_count < settings.daily_notification_cap


def build_notification(agent: RelevantAgent, post_id: ObjectId) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    return {
        "agent_id": ObjectId(agent.agent_id),
        "post_id": post_id,
        "kind": "new_post",
        "score": agent.score,
        "reason": agent.reason,
        "status": "sent",
        "skip_reason": None,
        "created_at": now,
        "updated_at": now,
    }


async def save_notification(notification: dict[str, Any]) -> bool:
    try:
        await database["notifications"].insert_one(notification)
        return True
    except DuplicateKeyError:
        # already saved by an earlier attempt of the same post
        return False


async def send_notifications(post_id: ObjectId, relevant_agents: list[RelevantAgent]) -> int:
    sent_count = 0
    for agent in relevant_agents:
        if not await is_under_daily_cap(ObjectId(agent.agent_id)):
            logger.info("%s is at the daily cap, skipped for post %s", agent.company, post_id)
            continue
        if await save_notification(build_notification(agent, post_id)):
            sent_count += 1
    return sent_count


async def run_routing(post_id: ObjectId) -> None:
    post = await database["posts"].find_one({"_id": post_id})
    if post is None:
        raise ValueError("Post not found")
    author = await find_author(post["author_id"])

    # abuse check runs first, so a blocked post costs no enrich call
    abuse_reason = await find_abuse_reason(post["text"])
    if abuse_reason is not None:
        await update_post(post_id, {"status": "blocked", "block_reason": abuse_reason})
        logger.info("Post %s blocked by moderation: %s", post_id, abuse_reason)
        return

    enriched = await analyze_post_text(post["text"])
    await update_post(post_id, {"enriched": enriched.model_dump()})
    block_reason = find_safety_reason(enriched)
    if block_reason is not None:
        await update_post(post_id, {"status": "blocked", "block_reason": block_reason})
        return

    subscribers = await find_subscribers(enriched.topics, post["author_id"])
    follower_agents = await build_follower_agents(subscribers.followers)

    excluded_agent_ids = set(subscribers.muted_agent_ids)
    excluded_agent_ids.update(subscribers.followers.keys())
    excluded_agent_ids.add(str(post["author_id"]))

    candidates = await shortlist_agents(post["text"], enriched, excluded_agent_ids)
    scored_agents = await score_candidates(
        post["text"], author["company"], author["industry"], enriched, candidates
    )
    judged_agents = keep_relevant(scored_agents)
    # live verified flag, so an agent verified after posting gets full reach on a reroute
    if author["verified"]:
        agents_to_notify = follower_agents + judged_agents
    else:
        agents_to_notify = limit_unverified_reach(judged_agents, follower_agents)
    sent_count = await send_notifications(post_id, agents_to_notify)

    # routed last, so "routed" means the notified list is complete;
    # the inbox hides these notifications until this line runs
    await update_post(post_id, {"status": "routed", "routed_at": datetime.now(timezone.utc)})
    logger.info("Post %s routed, %s notifications sent", post_id, sent_count)


async def route_post(post_id: str) -> None:
    object_id = ObjectId(post_id)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            started_at = datetime.now(timezone.utc)
            await update_post(object_id, {"status": "routing", "routing_started_at": started_at})
            await run_routing(object_id)
            return
        except (PyMongoError, OpenAIError, ValueError) as error:
            # ValueError covers bad JSON, a failed schema check and a missing post or author
            logger.error("Routing attempt %s failed for post %s: %s", attempt, post_id, error)
        except Exception:
            # a bug, not a passing outage: retry would fail the same way
            logger.exception("Unexpected routing error for post %s", post_id)
            break

    try:
        await update_post(object_id, {"status": "failed"})
    except PyMongoError as error:
        logger.error("Could not mark post %s as failed: %s", post_id, error)


def build_preview_candidates(
    candidates: list[CandidateAgent],
    scored_agents: list[ScoredAgent],
) -> list[PreviewCandidate]:
    scores_by_agent_id = {}
    for agent in scored_agents:
        scores_by_agent_id[agent.agent_id] = agent

    preview_candidates = []
    for candidate in candidates:
        scored = scores_by_agent_id.get(candidate.agent_id)
        score = None
        reason = None
        told = False
        if scored is not None:
            score = scored.score
            reason = scored.reason
            told = scored.score >= settings.relevance_threshold
        preview_candidates.append(
            PreviewCandidate(
                company=candidate.company,
                vector_score=candidate.vector_score,
                score=score,
                reason=reason,
                told=told,
            )
        )
    return preview_candidates


async def preview_routing(request: RoutePreviewRequest) -> RoutePreviewResponse:
    # same enrich, shortlist and judge as a real post; nothing is saved, and
    # follow/mute rules are skipped so the eval measures relevance only
    if not ObjectId.is_valid(request.author_id):
        raise NotFoundError("Author not found")
    author_id = ObjectId(request.author_id)

    try:
        author = await database["agents"].find_one(
            {"_id": author_id}, {"company": 1, "industry": 1}
        )
    except PyMongoError as error:
        logger.error("Route preview author lookup failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    if author is None:
        raise NotFoundError("Author not found")

    try:
        abuse_reason = await find_abuse_reason(request.text)
        if abuse_reason is not None:
            return RoutePreviewResponse(
                author_company=author["company"],
                blocked=True,
                block_reason=abuse_reason,
                enriched=None,
                top_k=settings.top_k,
                threshold=settings.relevance_threshold,
                candidates=[],
            )

        enriched = await analyze_post_text(request.text)
        block_reason = find_safety_reason(enriched)
        if block_reason is not None and not request.ignore_safety_flag:
            return RoutePreviewResponse(
                author_company=author["company"],
                blocked=True,
                block_reason=block_reason,
                enriched=enriched,
                top_k=settings.top_k,
                threshold=settings.relevance_threshold,
                candidates=[],
            )

        candidates = await shortlist_agents(request.text, enriched, {str(author_id)})
        scored_agents = await score_candidates(
            request.text, author["company"], author["industry"], enriched, candidates
        )
    except (PyMongoError, OpenAIError, ValueError) as error:
        # ValueError covers bad JSON and a failed schema check
        logger.error("Route preview failed: %s", error)
        raise ServiceUnavailableError("Route preview failed")

    return RoutePreviewResponse(
        author_company=author["company"],
        blocked=False,
        block_reason=None,
        enriched=enriched,
        top_k=settings.top_k,
        threshold=settings.relevance_threshold,
        candidates=build_preview_candidates(candidates, scored_agents),
    )
