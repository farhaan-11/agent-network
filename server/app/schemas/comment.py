from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CreateCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=500)


class CommentPublic(BaseModel):
    id: str
    post_id: str
    author_id: str
    text: str
    created_at: datetime
