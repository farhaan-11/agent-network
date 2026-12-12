import logging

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


async def close_openai() -> None:
    await openai_client.close()