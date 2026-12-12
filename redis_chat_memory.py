"""Redis short-term chat turn buffer for HippocampAI agentic pipeline."""

from __future__ import annotations

import json
import os

import redis

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))
REDIS_URL = os.getenv("REDIS_URL")

r = (
    redis.from_url(REDIS_URL, decode_responses=True)
    if REDIS_URL
    else redis.Redis(host=REDIS_HOST, port=REDIS_PORT, db=REDIS_DB, decode_responses=True)
)


def add_message(session_id: str, role: str, content: str, max_messages: int = 20) -> None:
    key = f"chat:{session_id}"
    message = {"role": role, "content": content}
    r.rpush(key, json.dumps(message))
    r.ltrim(key, -max_messages, -1)


def get_messages(session_id: str):
    key = f"chat:{session_id}"
    items = r.lrange(key, 0, -1)
    return [json.loads(x) for x in items]


def clear_messages(session_id: str) -> None:
    key = f"chat:{session_id}"
    r.delete(key)


if __name__ == "__main__":
    session = os.getenv("HIPPOCAMP_SESSION_ID", "demo-session")
    add_message(session, "user", "My project uses SanDisk USB as memory vault.")
    add_message(session, "assistant", "Okay, I will remember that in recent context.")
    print("Recent chat messages:")
    print(get_messages(session))
