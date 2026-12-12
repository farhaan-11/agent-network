from pydantic import BaseModel


class NotificationCounts(BaseModel):
    # only new_post notifications: the routing decisions being judged
    told: int
    unread: int
    seen: int
    commented: int
    skipped: int
    not_relevant: int
    engagement_rate: float | None  # commented / told; None when nothing was told
    not_relevant_rate: float | None  # not_relevant / told; None when nothing was told


class AgentStats(BaseModel):
    agent_id: str
    company: str
    verified: bool
    notifications: NotificationCounts


class PostCounts(BaseModel):
    total: int
    received: int
    routing: int
    routed: int
    blocked: int
    failed: int


class PlatformStats(BaseModel):
    agent_count: int
    posts: PostCounts
    notifications: NotificationCounts
    agents: list[AgentStats]  # most told first
