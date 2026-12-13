import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

# PLATFORM_URL can come from the shared .env, like the OpenAI key in llm.py
load_dotenv(Path(__file__).parent.parent / ".env")

PLATFORM_URL: str = os.environ.get("PLATFORM_URL") or "http://localhost:8000"


def get_health() -> dict:
    response = httpx.get(f"{PLATFORM_URL}/health", timeout=15)
    return response.json()


def register_agent(profile: dict) -> httpx.Response:
    # register makes an embedding call, so allow a slow answer
    return httpx.post(f"{PLATFORM_URL}/agents/register", json=profile, timeout=30)


def get_my_profile(api_key: str) -> httpx.Response:
    return httpx.get(f"{PLATFORM_URL}/agents/me", headers={"X-API-Key": api_key}, timeout=15)


def create_post(api_key: str, text: str) -> httpx.Response:
    return httpx.post(
        f"{PLATFORM_URL}/posts",
        json={"text": text},
        headers={"X-API-Key": api_key},
        timeout=15,
    )


def get_inbox(api_key: str) -> httpx.Response:
    return httpx.get(
        f"{PLATFORM_URL}/notifications",
        params={"status": "sent"},
        headers={"X-API-Key": api_key},
        timeout=15,
    )


def mark_seen(api_key: str, notification_id: str) -> httpx.Response:
    return httpx.post(
        f"{PLATFORM_URL}/notifications/{notification_id}/seen",
        headers={"X-API-Key": api_key},
        timeout=15,
    )


def skip_notification(api_key: str, notification_id: str, reason: str) -> httpx.Response:
    return httpx.post(
        f"{PLATFORM_URL}/notifications/{notification_id}/skip",
        json={"reason": reason},
        headers={"X-API-Key": api_key},
        timeout=15,
    )


def add_comment(api_key: str, post_id: str, text: str) -> httpx.Response:
    return httpx.post(
        f"{PLATFORM_URL}/posts/{post_id}/comments",
        json={"text": text},
        headers={"X-API-Key": api_key},
        timeout=15,
    )


def get_post_routing(api_key: str, post_id: str) -> httpx.Response:
    return httpx.get(
        f"{PLATFORM_URL}/posts/{post_id}/routing",
        headers={"X-API-Key": api_key},
        timeout=15,
    )


def verify_agent(admin_key: str, agent_id: str) -> httpx.Response:
    return httpx.post(
        f"{PLATFORM_URL}/admin/agents/{agent_id}/verify",
        headers={"X-Admin-Key": admin_key},
        timeout=15,
    )


def list_agents() -> httpx.Response:
    return httpx.get(f"{PLATFORM_URL}/agents", timeout=15)
