"""Agentic dual-layer memory pipeline (Redis short-term + HippocampAI + local/OpenAI LLM)."""

from __future__ import annotations

import os
import traceback

import requests
from openai import OpenAI

from brainvault import DEFAULT_API_BASE, ENV_API_BASE, should_store_memory
from redis_chat_memory import add_message, get_messages

API_BASE = os.getenv(ENV_API_BASE, DEFAULT_API_BASE)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:1234/v1")
LLM_API_KEY = os.getenv("OPENAI_API_KEY", "lm-studio")
MODEL_NAME = os.getenv("LLM_MODEL", "qwen3.5-9b")
MEMORY_THRESHOLD = float(os.getenv("MEMORY_THRESHOLD", "0.45"))

client = OpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)


def remember_long_term(text: str, user_id: str, session_id: str):
    url = f"{API_BASE.rstrip('/')}/v1/memories:remember"
    payload = {
        "text": text,
        "user_id": user_id,
        "session_id": session_id,
        "type": "fact",
        "importance": 7,
        "tags": ["chat", "memory"],
        "ttl_days": 365,
    }
    response = requests.post(url, json=payload, timeout=30)
    response.raise_for_status()
    return response.json()


def recall_long_term(query: str, user_id: str, session_id: str):
    url = f"{API_BASE.rstrip('/')}/v1/memories:recall"
    payload = {"query": query, "user_id": user_id, "session_id": session_id}
    response = requests.post(url, json=payload, timeout=30)
    response.raise_for_status()
    return response.json()


def should_store_long_term(text: str) -> bool:
    return should_store_memory(text)


def filter_recalled_memories(recalled):
    filtered = []
    if not recalled or not isinstance(recalled, list):
        return filtered

    for item in recalled:
        memory = item.get("memory", {})
        text = memory.get("text", "").strip()
        score = item.get("score", 0.0)
        if not text or text.endswith("?") or score < MEMORY_THRESHOLD:
            continue
        filtered.append(item)

    return filtered


def build_recent_chat_context(messages, max_items: int = 6) -> str:
    if not messages:
        return ""
    selected = messages[-max_items:]
    return "\n".join(f"{msg.get('role', 'user')}: {msg.get('content', '')}" for msg in selected)


def ask_llm(memory_context: str, recent_chat_context: str, user_text: str) -> str:
    prompt = f"""
You are a helpful AI assistant with long-term memory.

Recent chat:
{recent_chat_context}

Relevant memories:
{memory_context}

User question:
{user_text}

Instructions:
- Use the recalled memories only if they are actually relevant.
- If no relevant memory is available, answer normally.
- Do not invent fake project details.
- Keep the answer clear and direct.
"""
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": "You are a helpful AI assistant."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.3,
    )
    return response.choices[0].message.content


def process_message(user_id: str, session_id: str, text: str):
    add_message(session_id, "user", text)

    recent_chat = get_messages(session_id)
    recent_chat_context = build_recent_chat_context(recent_chat)

    recalled = filter_recalled_memories(recall_long_term(text, user_id, session_id))
    memories = []
    for item in recalled:
        memory_text = item.get("memory", {}).get("text", "")
        score = item.get("score", 0)
        if memory_text:
            memories.append(f"Score: {round(score, 3)}\nMemory: {memory_text}")

    answer = ask_llm("\n".join(memories), recent_chat_context, text)
    add_message(session_id, "assistant", answer)

    if should_store_long_term(text):
        remember_result = remember_long_term(text, user_id, session_id)
    else:
        remember_result = {"status": "not stored"}

    return {
        "assistant": answer,
        "used_memories": memories,
        "remember_result": remember_result,
    }


if __name__ == "__main__":
    user_id = os.getenv("HIPPOCAMP_USER_ID", "demo-user")
    session_id = os.getenv("HIPPOCAMP_SESSION_ID", "default")

    while True:
        user_input = input("\nYou: ").strip()
        if user_input.lower() in ["exit", "quit"]:
            break
        try:
            result = process_message(user_id, session_id, user_input)
            print("\nAssistant:\n", result["assistant"])
            print("\nUsed memory:\n", result["used_memories"])
            print("\nRemember result:\n", result["remember_result"])
        except Exception:
            print("\nFull Error:")
            traceback.print_exc()
