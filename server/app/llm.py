import json
import logging
from typing import Any

from openai import AsyncOpenAI, OpenAIError

from app.config import settings

logger = logging.getLogger(__name__)

openai_client: AsyncOpenAI = AsyncOpenAI(
    api_key=settings.openai_api_key,
    timeout=20.0,
    max_retries=2,
)


async def check_openai() -> bool:
    try:
        await openai_client.models.retrieve(settings.chat_model)
        await openai_client.models.retrieve(settings.embedding_model)
        return True
    except OpenAIError as error:
        logger.error("OpenAI check failed: %s", error)
        return False


async def embed_text(text: str) -> list[float]:
    response = await openai_client.embeddings.create(
        model=settings.embedding_model,
        input=text,
    )
    return response.data[0].embedding


async def chat_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    response = await openai_client.chat.completions.create(
        model=settings.chat_model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    content = response.choices[0].message.content
    if content is None:
        raise ValueError("Model returned an empty reply")
    return json.loads(content)


async def moderate_text(text: str) -> list[str]:
    response = await openai_client.moderations.create(
        model=settings.moderation_model,
        input=text,
    )
    result = response.results[0]
    if not result.flagged:
        return []

    flagged_categories: list[str] = []
    all_categories = result.categories.model_dump(by_alias=True)
    for category_name, is_flagged in all_categories.items():
        if is_flagged:
            flagged_categories.append(category_name)
    if not flagged_categories:
        flagged_categories.append("unsafe")
    return flagged_categories


async def close_openai() -> None:
    await openai_client.close()