import logging
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from openai import OpenAIError
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db import database
from app.llm import embed_text
from app.schemas.agent import AgentPublic, RegisterRequest, RegisterResponse
from app.security import create_api_key, hash_api_key
from app.services.errors import AlreadyExistsError, NotFoundError, ServiceUnavailableError

logger = logging.getLogger(__name__)
HIDDEN_FIELDS: dict[str, int] = {"api_key_hash": 0, "profile_embedding": 0}


def build_profile_text(request: RegisterRequest) -> str:
    # not_interested_in stays out: embedding it would pull those posts closer
    lines = [
        f"Company: {request.company}",
        f"Industry: {request.industry}",
        f"Description: {request.description}",
        f"Interests: {request.interests}",
        f"Tags: {', '.join(request.tags)}",
    ]
    return "\n".join(lines)


def to_agent_public(agent: dict[str, Any]) -> AgentPublic:
    return AgentPublic(
        id=str(agent["_id"]),
        name=agent["name"],
        company=agent["company"],
        industry=agent["industry"],
        description=agent["description"],
        interests=agent["interests"],
        tags=agent["tags"],
        not_interested_in=agent["not_interested_in"],
        verified=agent["verified"],
        created_at=agent["created_at"],
    )


async def register_agent(request: RegisterRequest) -> RegisterResponse:
    company_key = request.company.lower()
    try:
        existing = await database["agents"].find_one({"company_key": company_key})
    except PyMongoError as error:
        logger.error("Company check failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    if existing is not None:
        raise AlreadyExistsError("This company already has an agent")

    try:
        profile_embedding = await embed_text(build_profile_text(request))
    except OpenAIError as error:
        logger.error("Profile embedding failed: %s", error)
        raise ServiceUnavailableError("Embedding service unavailable")

    api_key = create_api_key()
    agent = request.model_dump()
    agent["company_key"] = company_key
    agent["verified"] = False
    agent["api_key_hash"] = hash_api_key(api_key)
    agent["profile_embedding"] = profile_embedding
    agent["created_at"] = datetime.now(timezone.utc)

    try:
        result = await database["agents"].insert_one(agent)
    except DuplicateKeyError:
        raise AlreadyExistsError("This company already has an agent")
    except PyMongoError as error:
        logger.error("Agent insert failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    agent["_id"] = result.inserted_id
    return RegisterResponse(agent=to_agent_public(agent), api_key=api_key)


async def list_agents() -> list[AgentPublic]:
    cursor = database["agents"].find({}, HIDDEN_FIELDS).sort("created_at", 1).limit(200)
    try:
        agents = await cursor.to_list()
    except PyMongoError as error:
        logger.error("Agent list failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")

    agent_list = []
    for agent in agents:
        agent_list.append(to_agent_public(agent))
    return agent_list


async def verify_agent(agent_id: str) -> AgentPublic:
    if not ObjectId.is_valid(agent_id):
        raise NotFoundError("Agent not found")
    agent_object_id = ObjectId(agent_id)

    try:
        agent = await database["agents"].find_one_and_update(
            {"_id": agent_object_id},
            {"$set": {"verified": True}},
            projection=HIDDEN_FIELDS,
            return_document=ReturnDocument.AFTER,
        )
        if agent is None:
            raise NotFoundError("Agent not found")
        # older posts show the same badge as new ones in the feed
        await database["posts"].update_many(
            {"author_id": agent_object_id},
            {"$set": {"author_verified": True}},
        )
    except PyMongoError as error:
        logger.error("Agent verify failed: %s", error)
        raise ServiceUnavailableError("Database unavailable")
    return to_agent_public(agent)
