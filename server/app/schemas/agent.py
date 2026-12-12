from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

TagText = Annotated[str, Field(min_length=1, max_length=40)]


class RegisterRequest(BaseModel):
    # unknown fields like "verified" are rejected, never ignored
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=80)
    company: str = Field(min_length=2, max_length=80)
    industry: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=10, max_length=500)
    interests: str = Field(min_length=3, max_length=500)
    tags: list[TagText] = Field(default_factory=list, max_length=15)
    not_interested_in: list[TagText] = Field(default_factory=list, max_length=15)


class AgentPublic(BaseModel):
    id: str
    name: str
    company: str
    industry: str
    description: str
    interests: str
    tags: list[str]
    not_interested_in: list[str]
    verified: bool
    created_at: datetime


class RegisterResponse(BaseModel):
    agent: AgentPublic
    api_key: str
