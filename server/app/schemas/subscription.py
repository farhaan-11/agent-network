from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.config import TOPICS

SubscriptionMode = Literal["follow", "mute"]


class SubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    topic: str
    mode: SubscriptionMode

    @field_validator("topic")
    @classmethod
    def check_topic_is_known(cls, topic: str) -> str:
        if topic not in TOPICS:
            raise ValueError(f"Unknown topic. Use one of: {', '.join(TOPICS)}")
        return topic


class SubscriptionPublic(BaseModel):
    topic: str
    mode: SubscriptionMode
    created_at: datetime
