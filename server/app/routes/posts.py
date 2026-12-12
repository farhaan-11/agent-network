from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from app.schemas.post import CreatePostRequest, PostDetail, PostPublic, PostRouting
from app.security import require_agent
from app.services.errors import (
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ServiceUnavailableError,
)
from app.services.posts import create_post, get_post, get_routing, list_posts
from app.services.routing import route_post

router = APIRouter(prefix="/posts", tags=["posts"])


@router.post("", status_code=202, response_model=PostPublic)
async def create(
    request: CreatePostRequest,
    author: Annotated[dict[str, Any], Depends(require_agent)],
    background_tasks: BackgroundTasks,
) -> PostPublic:
    try:
        post = await create_post(author, request)
    except RateLimitError as error:
        raise HTTPException(status_code=429, detail=str(error), headers={"Retry-After": "60"})
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
    background_tasks.add_task(route_post, post.id)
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


@router.get("/{post_id}/routing", response_model=PostRouting)
async def read_routing(
    post_id: str,
    agent: Annotated[dict[str, Any], Depends(require_agent)],
) -> PostRouting:
    try:
        return await get_routing(post_id, agent["_id"])
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ForbiddenError as error:
        raise HTTPException(status_code=403, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
