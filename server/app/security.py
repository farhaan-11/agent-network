import hashlib
import logging
import secrets
from typing import Annotated, Any

from fastapi import Header, HTTPException
from pymongo.errors import PyMongoError

from app.config import settings
from app.db import database

logger = logging.getLogger(__name__)

API_KEY_PREFIX: str = "an_"


def create_api_key() -> str:
    return API_KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


async def require_agent(
    x_api_key: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    if x_api_key is None:
        raise HTTPException(status_code=401, detail="Missing API key")

    key_hash = hash_api_key(x_api_key)
    try:
        agent = await database["agents"].find_one({"api_key_hash": key_hash})
    except PyMongoError as error:
        logger.error("Agent lookup failed: %s", error)
        raise HTTPException(status_code=503, detail="Database unavailable")

    if agent is None:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return agent


async def require_admin(
    x_admin_key: Annotated[str | None, Header()] = None,
) -> None:
    # an empty ADMIN_KEY must never let an empty header in
    if not settings.admin_key:
        raise HTTPException(status_code=503, detail="Admin key is not configured")
    if x_admin_key is None:
        raise HTTPException(status_code=401, detail="Missing admin key")
    # constant-time compare, so the key cannot be guessed from response timing
    # bytes, because compare_digest fails on non-ASCII text
    given_key = x_admin_key.encode("utf-8")
    real_key = settings.admin_key.encode("utf-8")
    if not secrets.compare_digest(given_key, real_key):
        raise HTTPException(status_code=403, detail="Invalid admin key")