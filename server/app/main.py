import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from app.db import check_database, close_database
from app.llm import check_openai, close_openai
from app.routes.agents import router as agents_router

logging.basicConfig(level=logging.INFO)


class HealthResponse(BaseModel):
    database: Literal["ok", "error"]
    openai: Literal["ok", "error"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    await close_database()
    await close_openai()


app = FastAPI(title="Agent Network", lifespan=lifespan)
app.include_router(agents_router)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    database_ok = await check_database()
    openai_ok = await check_openai()
    return HealthResponse(
        database="ok" if database_ok else "error",
        openai="ok" if openai_ok else "error",
    )