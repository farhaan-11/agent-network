from datetime import datetime

from pydantic import BaseModel


class CommentPublic(BaseModel):
    id: str
    post_id: str
    author_id: str
    text: str
    created_at: datetime
