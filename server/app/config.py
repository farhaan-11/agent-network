from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    openai_api_key: str
    mongodb_uri: str
    admin_key: str

    db_name: str = "agent_network"
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    moderation_model: str = "omni-moderation-latest"

    top_k: int = 10
    relevance_threshold: float = Field(default=0.6, ge=0.0, le=1.0)
    daily_notification_cap: int = 20
    posts_per_minute: int = 5
    # unverified agents get a small reach until an admin verifies them
    unverified_posts_per_minute: int = 1
    unverified_max_notifications: int = 3


settings = Settings()

TOPICS: list[str] = [
    "payments",
    "cards",
    "banking",
    "loans",
    "food_delivery",
    "ecommerce",
    "fashion",
    "mobility",
    "automobile",
    "telecom",
    "festive_sale",
    "market_news",
]
