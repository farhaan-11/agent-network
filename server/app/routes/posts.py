from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.schemas.post import CreatePostRequest, PostDetail, PostPublic
from app.security import require_agent
from app.services.errors import NotFoundError, ServiceUnavailableError
from app.services.posts import create_post, get_post, list_posts
from app.services.routing import enrich_and_save_post

router = APIRouter(prefix="/posts", tags=["posts"])


@router.post("", status_code=202, response_model=PostPublic)
async def create(
    request: CreatePostRequest,
    author: Annotated[dict[str, Any], Depends(require_agent)],
    background_tasks: BackgroundTasks,
) -> PostPublic:
    try:
        post = await create_post(author, request)
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
    background_tasks.add_task(enrich_and_save_post, post.id)
    return post


@router.get("", response_model=list[PostPublic])
async def feed(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> list[PostPublic]:
    try:
        return await list_posts(limit)
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))


@router.get("/{post_id}", response_model=PostDetail)
async def read_post(post_id: str) -> PostDetail:
    try:
        return await get_post(post_id)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
