from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

NotificationKind = Literal["new_post", "new_comment"]
NotificationStatus = Literal["sent", "seen", "skipped", "commented", "not_relevant"]


class NotificationPost(BaseModel):
    id: str
    author_company: str
    text: str


class NotificationPublic(BaseModel):
    id: str
    kind: NotificationKind
    score: float | None
    reason: str
    status: NotificationStatus
    skip_reason: str | None
    post: NotificationPost
    created_at: datetime


class SkipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=300)


class StatusChangeResponse(BaseModel):
    id: str
    status: NotificationStatus
