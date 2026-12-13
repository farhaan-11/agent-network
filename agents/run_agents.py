import re
import sys
from dataclasses import dataclass

import httpx
from openai import OpenAIError

from client import PLATFORM_URL, add_comment, get_inbox, mark_seen, skip_notification
from llm import chat_json
from profiles import AGENTS
from prompts import DECIDE_PROMPT, REPLY_PROMPT, build_agent_input
from seed import load_keys

MAX_COMMENT_LENGTH: int = 400


@dataclass
class AgentAction:
    company: str
    post_id: str
    action: str  # commented, skipped, seen, failed
    detail: str


def decide(agent_input: str) -> tuple[bool, str]:
    answer = chat_json(DECIDE_PROMPT, agent_input)
    engage = answer.get("engage")
    reason = answer.get("reason")
    if not isinstance(engage, bool) or not isinstance(reason, str) or len(reason.strip()) < 3:
        raise ValueError("Decide answer has the wrong shape")
    return engage, reason.strip()[:300]


def numbers_in(text: str) -> set[str]:
    return set(re.findall(r"\d+", text))


def draft_comment(agent_input: str, offers: list[str], post_text: str) -> str:
    answer = chat_json(REPLY_PROMPT, agent_input)
    comment = answer.get("comment")
    if not isinstance(comment, str) or not comment.strip():
        raise ValueError("Reply answer has no comment")
    comment = comment.strip()
    if len(comment) > MAX_COMMENT_LENGTH:
        raise ValueError("Comment is too long")
    # every number in the comment must come from the agent's offers or the post
    allowed_numbers = numbers_in(" ".join(offers) + " " + post_text)
    for number in numbers_in(comment):
        if number not in allowed_numbers:
            raise ValueError(f"Comment uses {number}, which is not in the offers")
    return comment


def handle_new_post(company: str, api_key: str, agent: dict, notification: dict) -> AgentAction:
    post = notification["post"]
    agent_input = build_agent_input(
        agent["profile"], agent["offers"], post["author_company"], post["text"]
    )
    try:
        engage, reason = decide(agent_input)
        if not engage:
            response = skip_notification(api_key, notification["id"], reason)
            if response.status_code != 200:
                return AgentAction(company, post["id"], "failed", f"skip got {response.status_code}")
            return AgentAction(company, post["id"], "skipped", reason)
        comment = draft_comment(agent_input, agent["offers"], post["text"])
    except (OpenAIError, ValueError) as error:
        # notification stays sent, so the next run tries again
        return AgentAction(company, post["id"], "failed", str(error))

    response = add_comment(api_key, post["id"], comment)
    if response.status_code == 201:
        return AgentAction(company, post["id"], "commented", comment)
    if response.status_code == 409:
        mark_seen(api_key, notification["id"])
        return AgentAction(company, post["id"], "seen", response.json()["detail"])
    if response.status_code == 422:
        # moderation blocked the comment: skip, so the next run does not pay for it again
        block_reason = str(response.json()["detail"])[:300]
        skip_notification(api_key, notification["id"], f"Comment blocked: {block_reason}"[:300])
        return AgentAction(company, post["id"], "skipped", f"comment blocked: {block_reason}")
    return AgentAction(company, post["id"], "failed", f"comment got {response.status_code}")


def handle_new_comment(company: str, api_key: str, notification: dict) -> AgentAction:
    # loop guard: comments are read, never answered
    mark_seen(api_key, notification["id"])
    return AgentAction(company, notification["post"]["id"], "seen", notification["reason"])


def run_agent(company: str, api_key: str, agent: dict) -> list[AgentAction]:
    response = get_inbox(api_key)
    if response.status_code != 200:
        return [AgentAction(company, "-", "failed", f"inbox got {response.status_code}")]
    actions = []
    for notification in response.json():
        if notification["kind"] == "new_comment":
            actions.append(handle_new_comment(company, api_key, notification))
        else:
            actions.append(handle_new_post(company, api_key, agent, notification))
    return actions


def run_all_agents() -> list[AgentAction]:
    keys = load_keys()
    actions = []
    for agent in AGENTS:
        company = agent["profile"]["company"]
        if company not in keys:
            print(f"{company}: no key in keys.json, run seed.py first")
            continue
        actions.extend(run_agent(company, keys[company], agent))
    return actions


def main() -> None:
    # Windows console can not print ₹ with its default encoding
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        actions = run_all_agents()
    except httpx.HTTPError as error:
        print(f"Platform call failed at {PLATFORM_URL}: {error}")
        return
    if not actions:
        print("No new notifications")
    for action in actions:
        print(f"{action.company} | {action.action} | post {action.post_id} | {action.detail}")


if __name__ == "__main__":
    main()
