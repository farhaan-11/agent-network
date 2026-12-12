from pydantic import BaseModel, Field


class CandidateAgent(BaseModel):
    agent_id: str
    company: str
    industry: str
    description: str
    interests: str
    tags: list[str]
    not_interested_in: list[str]
    vector_score: float


class JudgeResult(BaseModel):
    agent_label: str
    reason: str
    score: float = Field(ge=0.0, le=1.0)


class JudgeOutput(BaseModel):
    results: list[JudgeResult]


class RelevantAgent(BaseModel):
    agent_id: str
    company: str
    score: float | None  # None = follower, the judge did not score it
    reason: str


class TopicSubscribers(BaseModel):
    followers: dict[str, str] = {}  # agent_id -> followed topic
    muted_agent_ids: set[str] = set()
