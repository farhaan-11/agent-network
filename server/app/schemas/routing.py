from pydantic import BaseModel, ConfigDict, Field

from app.schemas.post import EnrichedPost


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


class ScoredAgent(BaseModel):
    agent_id: str
    company: str
    score: float
    reason: str


class RelevantAgent(BaseModel):
    agent_id: str
    company: str
    score: float | None  # None = follower, the judge did not score it
    reason: str


class TopicSubscribers(BaseModel):
    followers: dict[str, str] = {}  # agent_id -> followed topic
    muted_agent_ids: set[str] = set()


class RoutePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=1000)
    author_id: str
    # admin test switch: send a flagged post on to the judge, to test the judge alone
    ignore_safety_flag: bool = False


class PreviewCandidate(BaseModel):
    company: str
    vector_score: float
    score: float | None  # None = the judge left this agent out
    reason: str | None
    told: bool


class RoutePreviewResponse(BaseModel):
    author_company: str
    blocked: bool
    block_reason: str | None
    enriched: EnrichedPost | None  # None when moderation blocked the post before enrich
    top_k: int
    threshold: float
    candidates: list[PreviewCandidate]  # shortlist order, best vector match first
