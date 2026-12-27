"""Restore encrypted BrainVault USB exports into a running HippocampAI instance."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path
from typing import Any

import requests
from cryptography.fernet import InvalidToken

from brainvault import (
    DEFAULT_API_BASE,
    ENV_API_BASE,
    ENV_VAULT_DIR,
    ENV_VAULT_PASSWORD,
    decrypt_memories,
    derive_legacy_fernet_key,
    get_latest_export,
    vault_headers,
    write_encrypted_export,
)

API_BASE = os.getenv(ENV_API_BASE, DEFAULT_API_BASE)
USB_EXPORT_DIR = os.getenv(ENV_VAULT_DIR, str(Path.cwd() / "BrainVault" / "exports"))
USER_ID = os.getenv("HIPPOCAMP_USER_ID", "demo-user")
SESSION_ID = os.getenv("HIPPOCAMP_SESSION_ID", "default")


def generate_key_from_password(password: str) -> bytes:
    """Compatibility wrapper for legacy SHA-256 Fernet key derivation."""
    return derive_legacy_fernet_key(password)


def decrypt_file(file_path: str | Path, password: str) -> str:
    """Decrypt a BV1 or legacy export file and return pretty JSON text."""
    records = decrypt_memories(Path(file_path).read_bytes(), password=password)
    return json.dumps(records, indent=2, ensure_ascii=False)


def get_latest_enc_file(folder: str | Path) -> str:
    """Return path to the newest .enc export file in the vault folder."""
    return str(get_latest_export(folder))


def record(item):
    mem = item.get("memory", item) if isinstance(item, dict) else None
    if isinstance(mem, dict) and isinstance(mem.get("text"), str) and mem["text"].strip():
        return mem
    return None


def restore_memories_from_json(
    memories_data: list[dict[str, Any]],
    api_base: str | None = None,
    default_user_id: str | None = None,
    default_session_id: str | None = None,
) -> tuple[int, int]:
    """Re-ingest decrypted memories via HippocampAI's /v1/memories:remember endpoint."""
    if not isinstance(memories_data, list):
        raise ValueError("Decrypted export is not a list of memories.")

    base_url = (api_base or API_BASE).rstrip("/")
    fallback_user = default_user_id or USER_ID
    fallback_session = default_session_id or SESSION_ID
    restored = 0
    failed = 0

    for item in memories_data:
        memory = record(item)
        if not isinstance(memory, dict):
            failed += 1
            continue

        text = memory.get("text")
        if not text:
            failed += 1
            continue

        payload = {
            "text": text,
            "user_id": memory.get("user_id", fallback_user),
            "session_id": memory.get("session_id", fallback_session),
            "type": memory.get("type", "fact"),
            "importance": memory.get("importance", 5),
            "tags": memory.get("tags", []),
            "ttl_days": 365,
        }

        try:
            response = requests.post(
                f"{base_url}/v1/memories:remember",
                json=payload,
                headers=vault_headers(base_url),
                allow_redirects=False,
                timeout=30,
            )
            if response.status_code // 100 != 2:
                raise ValueError("Unexpected API response")
            restored += 1
        except Exception:
            failed += 1

    return restored, failed


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Restore latest BrainVault export into HippocampAI."
    )
    parser.add_argument("--vault-dir", default=os.getenv(ENV_VAULT_DIR, USB_EXPORT_DIR))
    parser.add_argument(
        "--file", default=None, help="Specific .enc export file (defaults to latest)."
    )
    parser.add_argument("--api-url", default=API_BASE)
    parser.add_argument("--user-id", default=USER_ID)
    parser.add_argument("--session-id", default=SESSION_ID)
    parser.add_argument("--password", default=os.getenv(ENV_VAULT_PASSWORD))
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect the decrypted export without sending memories to the API.",
    )
    parser.add_argument(
        "--inspect", action="store_true", help="Display plaintext records locally and exit"
    )
    parser.add_argument(
        "--only", type=int, action="append", help="One-based row to include (repeatable)"
    )
    parser.add_argument("--save-copy", type=Path, help="Write a new encrypted vault and exit")
    parser.add_argument("--edit", type=int, help="Prompt for replacement text for a selected row")
    parser.add_argument("--drop", type=int, action="append", default=[])
    args = parser.parse_args()
    if (args.edit is not None or args.drop) and not args.save_copy:
        parser.error("Changes require --save-copy")

    password = args.password or getpass.getpass("Enter vault decryption password: ").strip()
    target_file = args.file or get_latest_enc_file(args.vault_dir)
    print(f"Latest encrypted file: {target_file}")

    try:
        data = decrypt_memories(Path(target_file).read_bytes(), password)
    except (InvalidToken, ValueError, OSError):
        parser.error(
            "Cannot open snapshot. Check file, passphrase and format or select an earlier --file."
        )

    indices = list(dict.fromkeys(args.only or range(1, len(data) + 1)))
    if any(i < 1 or i > len(data) for i in indices):
        parser.error("Row outside snapshot")
    data = [data[i - 1] for i in indices]
    if args.save_copy:
        from datetime import datetime, timezone

        if args.inspect or args.dry_run or not set(args.drop).issubset(indices):
            parser.error("Check save mode and selected rows")
        if args.edit is not None:
            if args.edit not in indices or args.edit in args.drop:
                parser.error("Edit requires a retained row")
            mem = record(data[indices.index(args.edit)])
            replacement = getpass.getpass("Replacement text: ").strip()
            if not mem or not replacement:
                parser.error("A valid record and replacement are required")
            mem["text"] = replacement
            mem["updated_at"] = datetime.now(timezone.utc).isoformat()
            mem["text_length"] = len(replacement)
            for key in ("embedding", "vector", "token_count", "entities", "relationships", "facts"):
                mem.pop(key, None)
        kept = [item for i, item in zip(indices, data) if i not in args.drop]
        print(write_encrypted_export(kept, password, args.save_copy))
        return
    if args.inspect:
        for index, item in zip(indices, data):
            print(json.dumps({"row": index, "record": item}))
        return
    if args.dry_run:
        valid = sum(1 for item in data if record(item))
        print(f"Records: {len(data)}")
        print(f"Restorable records: {valid}")
        print(f"Invalid records: {len(data) - valid}")
        return

    restored, failed = restore_memories_from_json(
        data,
        api_base=args.api_url,
        default_user_id=args.user_id,
        default_session_id=args.session_id,
    )
    print(f"Restored memories: {restored}")
    print(f"Failed memories: {failed}")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
