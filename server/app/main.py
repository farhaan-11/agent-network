import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from app.db import check_database, close_database, get_vector_index_status, setup_indexes
from app.llm import check_openai, close_openai
from app.routes.admin import router as admin_router
from app.routes.agents import router as agents_router
from app.routes.comments import router as comments_router
from app.routes.notifications import router as notifications_router
from app.routes.posts import router as posts_router
from app.routes.subscriptions import router as subscriptions_router
from app.services.posts import fail_stuck_posts

logging.basicConfig(level=logging.INFO)


class HealthResponse(BaseModel):
    database: Literal["ok", "error"]
    openai: Literal["ok", "error"]
    vector_index: Literal["ready", "building", "missing", "error"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await setup_indexes()
    await fail_stuck_posts()
    yield
    await close_database()
    await close_openai()


app = FastAPI(title="Agent Network", lifespan=lifespan)
app.include_router(agents_router)
app.include_router(posts_router)
app.include_router(comments_router)
app.include_router(subscriptions_router)
app.include_router(notifications_router)
app.include_router(admin_router)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    database_ok = await check_database()
    openai_ok = await check_openai()
    return HealthResponse(
        database="ok" if database_ok else "error",
        openai="ok" if openai_ok else "error",
        vector_index=await get_vector_index_status(),
    )