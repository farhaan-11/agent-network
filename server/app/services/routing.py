import logging
from typing import Any

from bson import ObjectId
from openai import OpenAIError
from pymongo.errors import PyMongoError

from app.config import settings
from app.db import VECTOR_INDEX_NAME, database
from app.llm import chat_json, embed_text
from app.prompts import ENRICH_PROMPT, JUDGE_PROMPT, build_judge_input, wrap_post_as_data
from app.schemas.post import EnrichedPost
from app.schemas.routing import CandidateAgent, JudgeOutput, RelevantAgent

logger = logging.getLogger(__name__)


async def analyze_post_text(post_text: str) -> EnrichedPost:
    user_prompt = wrap_post_as_data(post_text)
    llm_output = await chat_json(ENRICH_PROMPT, user_prompt)
    return EnrichedPost.model_validate(llm_output)


async def enrich_and_save_post(post_id: str) -> None:
    object_id = ObjectId(post_id)
    try:
        post = await database["posts"].find_one({"_id": object_id})
        if post is None:
            logger.error("Post %s not found for enrich", post_id)
            return
        enriched = await analyze_post_text(post["text"])
        await database["posts"].update_one(
            {"_id": object_id},
            {"$set": {"enriched": enriched.model_dump()}},
        )
    except (PyMongoError, OpenAIError, ValueError) as error:
        # ValueError covers bad JSON, a failed schema check and an empty reply
        logger.error("Enrich failed for post %s: %s", post_id, error)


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


async def shortlist_agents(post: dict[str, Any], enriched: EnrichedPost) -> list[CandidateAgent]:
    search_text = build_search_text(post["text"], enriched)
    query_vector = await embed_text(search_text)

    pipeline = [
        {
            "$vectorSearch": {
                "index": VECTOR_INDEX_NAME,
                "path": "profile_embedding",
                "queryVector": query_vector,
                "numCandidates": 100,
                # one extra, because the author can be in the results
                "limit": settings.top_k + 1,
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
        if agent["_id"] == post["author_id"]:
            continue
        candidates.append(to_candidate(agent))
    return candidates[: settings.top_k]


def label_candidates(candidates: list[CandidateAgent]) -> dict[str, CandidateAgent]:
    labeled_candidates = {}
    for number, candidate in enumerate(candidates, start=1):
        labeled_candidates[f"agent_{number}"] = candidate
    return labeled_candidates


async def judge_candidates(
    post_text: str,
    author_company: str,
    author_industry: str,
    enriched: EnrichedPost,
    candidates: list[CandidateAgent],
) -> list[RelevantAgent]:
    if not candidates:
        return []

    labeled_candidates = label_candidates(candidates)
    user_prompt = build_judge_input(
        post_text, author_company, author_industry, enriched, labeled_candidates
    )
    llm_output = await chat_json(JUDGE_PROMPT, user_prompt)
    judge_output = JudgeOutput.model_validate(llm_output)

    relevant_agents = []
    for result in judge_output.results:
        # pop: an unknown or repeated label finds nothing and is skipped
        candidate = labeled_candidates.pop(result.agent_label, None)
        if candidate is None:
            continue
        if result.score < settings.relevance_threshold:
            continue
        relevant_agents.append(
            RelevantAgent(
                agent_id=candidate.agent_id,
                company=candidate.company,
                score=result.score,
                reason=result.reason,
            )
        )
    return relevant_agents
