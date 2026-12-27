"""Offline BrainVault round-trip demo with an opt-in live API sync."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import sys
import tempfile
from pathlib import Path
from typing import Any

from cryptography.fernet import InvalidToken

from brainvault import (
    DEFAULT_API_BASE,
    ENV_VAULT_PASSWORD,
    decrypt_memories,
    should_store_memory,
    vault_headers,
    write_encrypted_export,
)

SAMPLE_TURNS = [
    {
        "text": "Keep BrainVault exports encrypted with Fernet on SanDisk USB storage.",
        "type": "preference",
        "importance": 8,
        "tags": ["brainvault", "usb", "encrypt"],
    },
    {
        "text": "What time is the meeting today?",
        "type": "fact",
        "importance": 3,
        "tags": ["ephemeral"],
    },
    {
        "text": "We run Qdrant for hybrid vector search and Redis for short-term chat turns.",
        "type": "fact",
        "importance": 9,
        "tags": ["qdrant", "redis", "architecture"],
    },
    {
        "text": "Local inference uses LM Studio or Ollama qwen models when offline.",
        "type": "fact",
        "importance": 7,
        "tags": ["ollama", "lm studio", "local model"],
    },
    {
        "text": "Did you commit the latest config?",
        "type": "fact",
        "importance": 2,
        "tags": ["question"],
    },
    {
        "text": "Deploy HippocampAI FastAPI backend with BGE-small embeddings on port 8000.",
        "type": "fact",
        "importance": 8,
        "tags": ["backend", "hippocampai"],
    },
]


_COMMON_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "at",
        "for",
        "how",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "was",
        "what",
        "where",
        "which",
        "who",
        "with",
    }
)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - _COMMON_WORDS


def local_recall(
    memories: list[dict[str, Any]],
    query: str,
    top_k: int = 3,
    min_score: float = 0.2,
) -> list[dict[str, Any]]:
    """Deterministic lexical recall used by the zero-infrastructure demo."""
    query_tokens = _tokenize(query)
    if not query_tokens:
        return []
    scored: list[dict[str, Any]] = []
    for item in memories:
        mem = item.get("memory", item)
        text = mem.get("text", "")
        mem_tokens = _tokenize(text)
        overlap = len(query_tokens & mem_tokens)
        if overlap == 0:
            continue
        lexical = overlap / len(query_tokens)
        importance_boost = float(mem.get("importance", 5)) / 10.0
        score = round(0.75 * lexical + 0.25 * importance_boost, 3)
        if score >= min_score and not text.strip().endswith("?"):
            scored.append(
                {
                    "memory": mem,
                    "score": score,
                    "matched_terms": sorted(query_tokens & mem_tokens),
                    "importance_boost": round(0.25 * importance_boost, 3),
                }
            )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def _remember_live(
    api_base: str,
    user_id: str,
    session_id: str,
    records: list[dict[str, Any]],
) -> int:
    """Opt-in sync to a reachable HippocampAI API; not used by offline mode."""
    import requests

    stored = 0
    for mem in records:
        payload = {
            "text": mem["text"],
            "user_id": mem.get("user_id", user_id),
            "session_id": mem.get("session_id", session_id),
            "type": mem.get("type", "fact"),
            "importance": mem.get("importance", 7),
            "tags": mem.get("tags", []),
            "ttl_days": 365,
        }
        response = requests.post(
            f"{api_base.rstrip('/')}/v1/memories:remember",
            json=payload,
            headers=vault_headers(api_base),
            allow_redirects=False,
            timeout=15,
        )
        if response.status_code // 100 != 2:
            raise ValueError("Unexpected API response")
        stored += 1
    return stored


def run_demo(
    vault_dir: Path,
    password: str,
    user_id: str = "demo-user",
    session_id: str = "portable-session",
    query: str = "How does BrainVault store Qdrant and USB memories offline?",
    api_base: str | None = None,
) -> dict[str, Any]:
    """Run remember -> encrypt -> reject bad key -> restore -> local recall."""
    gated_turns = []
    accepted_records: list[dict[str, Any]] = []
    for turn in SAMPLE_TURNS:
        keep = should_store_memory(turn["text"])
        gated_turns.append({"text": turn["text"], "stored": keep})
        if keep:
            accepted_records.append(
                {
                    "text": turn["text"],
                    "user_id": user_id,
                    "session_id": session_id,
                    "type": turn["type"],
                    "importance": turn["importance"],
                    "tags": turn["tags"],
                }
            )

    export_path = write_encrypted_export(accepted_records, password=password, vault_dir=vault_dir)
    raw_bytes = export_path.read_bytes()
    wrong_key_rejected = False
    try:
        decrypt_memories(raw_bytes, password=password + "-wrong")
    except InvalidToken:
        wrong_key_rejected = True

    restored_records = decrypt_memories(raw_bytes, password=password)
    if restored_records != accepted_records:
        raise ValueError("Restored records differ from the demo input.")
    live_restored = 0
    if api_base:
        live_restored = _remember_live(api_base, user_id, session_id, restored_records)
    recalled = local_recall(restored_records, query=query, top_k=3)
    return {
        "user_id": user_id,
        "session_id": session_id,
        "gated_turns": gated_turns,
        "accepted_count": len(accepted_records),
        "skipped_count": len(SAMPLE_TURNS) - len(accepted_records),
        "export_path": str(export_path),
        "export_bytes": len(raw_bytes),
        "ciphertext_format": "BV1: salted PBKDF2-HMAC-SHA256 + Fernet",
        "wrong_key_rejected": wrong_key_rejected,
        "restored_count": len(restored_records),
        "live_api_restored": live_restored,
        "query": query,
        "recalled": recalled,
    }


def _print_report(summary: dict[str, Any]) -> None:
    print("=" * 68)
    print("HippocampAI BrainVault - Offline Memory Round-Trip Demo")
    print("=" * 68)
    print("\n1) Local keyword remember gate")
    for item in summary["gated_turns"]:
        tag = "STORE" if item["stored"] else "SKIP "
        print(f" [{tag}] {item['text']}")
    print(
        f"\n2) Encrypted Vault Export ({summary['accepted_count']} stored, "
        f"{summary['skipped_count']} skipped)"
    )
    print(f" Path   : {summary['export_path']}")
    print(f" Size   : {summary['export_bytes']} bytes")
    print(f" Format : {summary['ciphertext_format']}")
    print("\n3) Wrong-Passphrase Check")
    status = "PASS (InvalidToken raised)" if summary["wrong_key_rejected"] else "FAIL"
    print(f" Wrong key : {status}")
    print(f"\n4) Restore -> Local Recall ({summary['restored_count']} memories loaded)")
    if summary["live_api_restored"]:
        print(f" Synced to : configured live API ({summary['live_api_restored']} records)")
    print(f" Query : {summary['query']}")
    for idx, hit in enumerate(summary["recalled"], start=1):
        print(f" #{idx} [score={hit['score']:.3f}] {hit['memory']['text']}")
        # Show the evidence behind each result.
        print("    matched " + ", ".join(hit["matched_terms"]))


def _emit_summary(summary: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        _print_report(summary)


def _resolve_password(parser: argparse.ArgumentParser, persistent: bool) -> str:
    """Never use a public fallback password for a persistent export."""
    if not persistent:
        return secrets.token_urlsafe(32)
    password = os.getenv(ENV_VAULT_PASSWORD)
    if password:
        return password
    if not sys.stdin.isatty():
        parser.error(
            f"A persistent vault requires {ENV_VAULT_PASSWORD} or an interactive passphrase prompt."
        )
    password = getpass.getpass("BrainVault passphrase: ")
    if not password:
        parser.error("The BrainVault passphrase must not be empty.")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the offline HippocampAI BrainVault round-trip demo."
    )
    parser.add_argument(
        "--vault-dir",
        type=Path,
        default=None,
        help="Persistent vault directory; omitted means an isolated temporary directory.",
    )
    parser.add_argument(
        "--query",
        default="How does BrainVault store Qdrant and USB memories offline?",
        help="Recall query to run after restoring the vault.",
    )
    parser.add_argument(
        "--api-url",
        default=None,
        help=f"Optional live HippocampAI API URL (e.g. {DEFAULT_API_BASE}); sends restored records.",
    )
    parser.add_argument("--json", action="store_true", help="Print structured JSON output.")
    args = parser.parse_args()

    password = _resolve_password(parser, persistent=args.vault_dir is not None)
    if args.vault_dir is None:
        with tempfile.TemporaryDirectory(prefix="brainvault-demo-") as tmp_dir:
            summary = run_demo(
                vault_dir=Path(tmp_dir), password=password, query=args.query, api_base=args.api_url
            )
            _emit_summary(summary, args.json)
        return

    summary = run_demo(
        vault_dir=args.vault_dir,
        password=password,
        query=args.query,
        api_base=args.api_url,
    )
    _emit_summary(summary, args.json)


if __name__ == "__main__":
    main()
