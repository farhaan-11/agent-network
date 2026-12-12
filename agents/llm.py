import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

# agents read the shared .env file but never import server code
load_dotenv(Path(__file__).parent.parent / ".env")

CHAT_MODEL: str = os.environ.get("CHAT_MODEL") or "gpt-4o-mini"

openai_client: OpenAI = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY"),
    timeout=20.0,
    max_retries=2,
)


def chat_json(system_prompt: str, user_prompt: str) -> dict[str, Any]:
    response = openai_client.chat.completions.create(
        model=CHAT_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    content = response.choices[0].message.content
    if content is None:
        raise ValueError("Model returned an empty reply")
    return json.loads(content)
