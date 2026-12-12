from pydantic import BaseModel


class CandidateAgent(BaseModel):
    agent_id: str
    company: str
    industry: str
    description: str
    interests: str
    tags: list[str]
    not_interested_in: list[str]
    vector_score: float
