"""Inspect an encrypted BrainVault .enc export offline without running the API."""

from __future__ import annotations

import argparse
import getpass
import json
import os
from pathlib import Path

from brainvault import (
    ENV_VAULT_PASSWORD,
    decrypt_memories,
    derive_legacy_fernet_key,
)


def generate_key_from_password(password: str) -> bytes:
    """Compatibility wrapper for legacy SHA-256 Fernet key derivation."""
    return derive_legacy_fernet_key(password)


def decrypt_file(file_path: str | Path, password: str) -> str:
    """Decrypt a BV1 or legacy .enc file and return formatted JSON."""
    records = decrypt_memories(Path(file_path).read_bytes(), password=password)
    return json.dumps(records, indent=2, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Decrypt and print a BrainVault .enc file offline.")
    parser.add_argument("file", nargs="?", help="Path to the .enc export file.")
    parser.add_argument("--password", default=os.getenv(ENV_VAULT_PASSWORD))
    args = parser.parse_args()

    file_path = args.file or input("Enter encrypted file path: ").strip()
    password = args.password or getpass.getpass("Enter password: ").strip()

    data = decrypt_file(file_path, password)
    print("\nDecrypted Memory:\n")
    print(data)


if __name__ == "__main__":
    main()
