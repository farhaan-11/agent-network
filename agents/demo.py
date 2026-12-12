import sys
import time

import httpx

from client import PLATFORM_URL, create_post, get_health, get_post_routing, list_agents
from run_agents import AgentAction, run_all_agents
from seed import load_keys

DEMO_AUTHOR: str = "Swiggy"
DEMO_POST: str = "5% off all deliveries on Diwali."
ROUTING_DONE: list[str] = ["routed", "blocked", "failed"]


def check_platform() -> bool:
    health = get_health()
    if health["database"] != "ok" or health["openai"] != "ok":
        print(f"Platform is not healthy: {health}")
        return False
    if health["vector_index"] != "ready":
        print("Vector index is not ready, run seed.py and wait")
        return False
    return True


def publish_post(api_key: str) -> str:
    response = create_post(api_key, DEMO_POST)
    if response.status_code != 202:
        raise RuntimeError(f"Post failed: {response.status_code} {response.text}")
    return response.json()["id"]


def wait_for_routing(api_key: str, post_id: str) -> dict:
    # 40 checks x 2 seconds = 80 seconds
    for attempt in range(40):
        routing = get_post_routing(api_key, post_id).json()
        if routing["status"] in ROUTING_DONE:
            return routing
        time.sleep(2)
    raise RuntimeError("Routing did not finish in 80 seconds")


def print_routing(routing: dict) -> None:
    print(f"\n[2] Routing: {routing['status']}")
    if routing["status"] != "routed":
        print(f"    reason: {routing['block_reason']}")
        return
    enriched = routing["enriched"]
    print(f"    type: {enriched['type']} · topics: {', '.join(enriched['topics'])}")
    told_companies = []
    for entry in routing["notified"]:
        told_companies.append(entry["company"])
        score = "follows topic" if entry["score"] is None else entry["score"]
        print(f"    told  {entry['company']:<12} {score}  {entry['reason']}")
    not_told = []
    for agent in list_agents().json():
        if agent["company"] not in told_companies and agent["company"] != DEMO_AUTHOR:
            not_told.append(agent["company"])
    print(f"    not told: {', '.join(not_told)}")


def actions_for_post(actions: list[AgentAction], post_id: str) -> list[AgentAction]:
    matching = []
    for action in actions:
        if action.post_id == post_id:
            matching.append(action)
    return matching


def print_actions(title: str, actions: list[AgentAction]) -> None:
    print(f"\n{title}")
    if not actions:
        print("    nothing to do")
    for action in actions:
        print(f"    {action.company:<12} {action.action}: {action.detail}")


def main() -> None:
    # Windows console can not print ₹ with its default encoding
    sys.stdout.reconfigure(encoding="utf-8")
    keys = load_keys()
    if DEMO_AUTHOR not in keys:
        print(f"No {DEMO_AUTHOR} key in keys.json, run seed.py first")
        return
    api_key = keys[DEMO_AUTHOR]
    try:
        if not check_platform():
            return
        print(f'[1] {DEMO_AUTHOR} posts: "{DEMO_POST}"')
        post_id = publish_post(api_key)
        routing = wait_for_routing(api_key, post_id)
        print_routing(routing)
        if routing["status"] != "routed":
            return
        replies = actions_for_post(run_all_agents(), post_id)
        print_actions("[3] Agents respond", replies)
        reads = actions_for_post(run_all_agents(), post_id)
        print_actions(
            f"[4] {DEMO_AUTHOR} reads its comment notifications (no reply: loop guard)", reads
        )
        print(f"\nFull thread: {PLATFORM_URL}/posts/{post_id}")
    except httpx.HTTPError as error:
        print(f"Platform call failed at {PLATFORM_URL}: {error}")
    except RuntimeError as error:
        print(error)


if __name__ == "__main__":
    main()
