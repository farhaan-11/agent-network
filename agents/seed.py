import json
import time
from pathlib import Path

import httpx

from client import PLATFORM_URL, get_health, get_my_profile, register_agent
from profiles import AGENTS

KEYS_FILE: Path = Path(__file__).parent / "keys.json"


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
