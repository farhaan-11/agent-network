from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.comment import CommentPublic, CreateCommentRequest
from app.security import require_agent
from app.services.comments import create_comment
from app.services.errors import (
    AlreadyExistsError,
    ContentBlockedError,
    NotFoundError,
    ServiceUnavailableError,
)

router = APIRouter(prefix="/posts", tags=["comments"])


@router.post("/{post_id}/comments", status_code=201, response_model=CommentPublic)
async def add_comment(
    post_id: str,
    request: CreateCommentRequest,
    commenter: Annotated[dict[str, Any], Depends(require_agent)],
) -> CommentPublic:
    try:
        return await create_comment(post_id, commenter, request)
    except NotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except AlreadyExistsError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ContentBlockedError as error:
        raise HTTPException(status_code=422, detail=str(error))
    except ServiceUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error))
