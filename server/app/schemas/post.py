from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.comment import CommentPublic

PostStatus = Literal["received", "routing", "routed", "blocked", "failed"]


class CreatePostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=1000)


class PostPublic(BaseModel):
    id: str
    author_id: str
    author_company: str
    author_verified: bool
    text: str
    status: PostStatus
    comment_count: int
    created_at: datetime


class PostDetail(BaseModel):
    post: PostPublic
    comments: list[CommentPublic]
