import logging

from bson import ObjectId
from openai import OpenAIError
from pymongo.errors import PyMongoError

from app.db import database
from app.llm import chat_json
from app.prompts import ENRICH_PROMPT, wrap_post_as_data
from app.schemas.post import EnrichedPost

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
