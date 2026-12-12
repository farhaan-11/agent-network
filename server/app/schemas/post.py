from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import TOPICS
from app.schemas.comment import CommentPublic

PostStatus = Literal["received", "routing", "routed", "blocked", "failed"]
PostType = Literal["offer", "announcement", "market_update"]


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


class EnrichedPost(BaseModel):
    commands_platform: bool
    type: PostType
    topics: list[str]
    industries: list[str]
    who_might_care: str
    safety_flag: bool
    safety_reason: str | None = None

    @field_validator("topics")
    @classmethod
    def remove_unknown_topics(cls, topics: list[str]) -> list[str]:
        known_topics = []
        for topic in topics:
            if topic in TOPICS and topic not in known_topics:
                known_topics.append(topic)
        return known_topics


class RoutingEntry(BaseModel):
    agent_id: str
    company: str
    score: float | None
    reason: str
    status: str


class PostRouting(BaseModel):
    post_id: str
    status: PostStatus
    block_reason: str | None
    enriched: EnrichedPost | None
    notified: list[RoutingEntry]


class RerouteResponse(BaseModel):
    post_id: str
    status: PostStatus
