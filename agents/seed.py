import json
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

from client import PLATFORM_URL, get_health, get_my_profile, register_agent, verify_agent
from profiles import AGENTS

KEYS_FILE: Path = Path(__file__).parent / "keys.json"

# seed acts as the platform admin here, still only over HTTP
load_dotenv(Path(__file__).parent.parent / ".env")
ADMIN_KEY: str = os.environ.get("ADMIN_KEY", "")


def load_keys() -> dict[str, str]:
    if not KEYS_FILE.exists():
        return {}
    return json.loads(KEYS_FILE.read_text(encoding="utf-8"))


def save_keys(keys: dict[str, str]) -> None:
    KEYS_FILE.write_text(json.dumps(keys, indent=2), encoding="utf-8")


def register_all_agents(keys: dict[str, str]) -> None:
    for agent in AGENTS:
        company = agent["profile"]["company"]

        if company in keys:
            check = get_my_profile(keys[company])
            if check.status_code == 200:
                print(f"{company}: already registered")
                continue

        response = register_agent(agent["profile"])
        if response.status_code == 201:
            keys[company] = response.json()["api_key"]
            # save after each agent, so a crash midway loses no key
            save_keys(keys)
            print(f"{company}: registered")
        elif response.status_code == 409:
            print(f"{company}: exists on the platform but its key is lost (delete it in Atlas)")
        else:
            print(f"{company}: failed ({response.status_code}) {response.text}")


def verify_all_agents(keys: dict[str, str]) -> None:
    if not ADMIN_KEY:
        print("ADMIN_KEY missing in .env, seed agents stay unverified")
        return

    verified_count = 0
    for company, api_key in keys.items():
        profile = get_my_profile(api_key)
        if profile.status_code != 200:
            print(f"{company}: cannot read profile ({profile.status_code}), not verified")
            continue
        if profile.json()["verified"]:
            verified_count += 1
            continue

        response = verify_agent(ADMIN_KEY, profile.json()["id"])
        if response.status_code == 200:
            verified_count += 1
            print(f"{company}: verified")
        else:
            print(f"{company}: verify failed ({response.status_code}) {response.text}")
    print(f"{verified_count} of {len(keys)} agents verified")


def wait_for_vector_index() -> bool:
    # 18 checks x 10 seconds = 3 minutes
    for attempt in range(18):
        status = get_health()["vector_index"]
        if status == "ready":
            return True
        print(f"vector index: {status}, checking again in 10 seconds")
        time.sleep(10)
    return False


def main() -> None:
    keys = load_keys()
    try:
        register_all_agents(keys)
        verify_all_agents(keys)
        index_ready = wait_for_vector_index()
    except httpx.ConnectError:
        print(f"Server not running at {PLATFORM_URL}. Start it first.")
        return

    print(f"{len(keys)} of {len(AGENTS)} agents have keys in keys.json")
    if index_ready:
        print("vector index: ready")
    else:
        print("vector index not ready after 3 minutes, run seed.py again later")


if __name__ == "__main__":
    main()
