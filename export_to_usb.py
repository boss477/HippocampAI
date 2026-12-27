"""Export HippocampAI user/session memories to an encrypted BrainVault USB folder."""

from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path

import requests

from brainvault import (
    DEFAULT_API_BASE,
    ENV_API_BASE,
    ENV_VAULT_DIR,
    ENV_VAULT_PASSWORD,
    decrypt_memories,
    derive_legacy_fernet_key,
    vault_headers,
    write_encrypted_export,
)

API_BASE = os.getenv(ENV_API_BASE, DEFAULT_API_BASE)
EXPORT_DIR = os.getenv(ENV_VAULT_DIR, str(Path.cwd() / "BrainVault" / "exports"))


def generate_fernet_key_from_password(password: str) -> bytes:
    """Compatibility wrapper for legacy SHA-256 Fernet key derivation."""
    return derive_legacy_fernet_key(password)


def export_memories_to_usb(
    user_id: str | None = None,
    session_id: str | None = None,
    password: str | None = None,
    vault_dir: str | Path | None = None,
    api_base: str | None = None,
) -> str:
    """Fetch memories from HippocampAI API and write a BV1 encrypted export file."""
    resolved_user = user_id or os.getenv("HIPPOCAMP_USER_ID", "demo-user")
    resolved_session = session_id or os.getenv("HIPPOCAMP_SESSION_ID", "default")
    resolved_password = password or os.getenv(ENV_VAULT_PASSWORD)
    if not resolved_password:
        raise ValueError(f"Set password argument or {ENV_VAULT_PASSWORD} environment variable.")

    base_url = (api_base or API_BASE).rstrip("/")
    # Fetch by owner only. The engine treats a session filter as an OR.
    payload = {"user_id": resolved_user, "limit": 1001}

    response = requests.post(
        f"{base_url}/v1/memories:get",
        json=payload,
        headers=vault_headers(base_url),
        allow_redirects=False,
        timeout=30,
    )
    if response.status_code // 100 != 2:
        raise ValueError("Unexpected API response")
    rows = response.json()
    if not isinstance(rows, list) or len(rows) >= payload["limit"]:
        raise ValueError("Invalid or potentially truncated export. Check the API limit.")
    memories = []
    for row in rows:
        if not isinstance(row, dict) or row.get("user_id") != resolved_user:
            raise ValueError("Unexpected owner in export response.")
        if row.get("session_id") == resolved_session:
            memories.append(row)
    if not memories:
        raise ValueError("No memories found for that user and session.")

    export_path = write_encrypted_export(
        memories=memories,
        password=resolved_password,
        vault_dir=vault_dir or EXPORT_DIR,
    )
    return str(export_path)


def decrypt_export_file(file_path: str | Path, password: str):
    """Decrypt either BV1 or legacy Fernet BrainVault export file to Python data."""
    return decrypt_memories(Path(file_path).read_bytes(), password=password)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export HippocampAI memories to BrainVault (.enc)."
    )
    parser.add_argument("--user-id", default=os.getenv("HIPPOCAMP_USER_ID", "demo-user"))
    parser.add_argument("--session-id", default=os.getenv("HIPPOCAMP_SESSION_ID", "default"))
    parser.add_argument(
        "--vault-dir",
        default=os.getenv(ENV_VAULT_DIR),
        help="USB mount or folder (e.g. D:\\BrainVault or /Volumes/SANDISK/BrainVault)",
    )
    parser.add_argument("--api-url", default=API_BASE)
    parser.add_argument("--password", default=os.getenv(ENV_VAULT_PASSWORD))
    args = parser.parse_args()

    password = args.password or getpass.getpass("Enter vault encryption password: ").strip()
    path = export_memories_to_usb(
        user_id=args.user_id,
        session_id=args.session_id,
        password=password,
        vault_dir=args.vault_dir,
        api_base=args.api_url,
    )
    print(f"Encrypted export saved to: {path}")


if __name__ == "__main__":
    main()
