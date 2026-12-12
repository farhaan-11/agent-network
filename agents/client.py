import os

import httpx

PLATFORM_URL: str = os.environ.get("PLATFORM_URL", "http://localhost:8000")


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
