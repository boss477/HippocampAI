"""Local evidence search over portable snapshots with explicit revisions."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import InvalidToken

from brainvault import ENV_VAULT_PASSWORD, decrypt_memories, write_encrypted_export
from research_vault import instant


def checked(rows, owner):
    if not owner or not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty owner export")
    seen = set()
    for row in rows:
        if row["user_id"] != owner or not row["id"] or row["id"] in seen:
            raise ValueError("Owner mismatch or duplicate ID")
        seen.add(row["id"])
        instant(row["created_at"])
    return rows


def terms(text):
    return set(re.findall(r"\w+", text.casefold())) - set(
        "a an the and is was who what how where do does are in of to for".split()
    )


def search(rows, owner, query, as_of):
    visible = {r["id"]: r for r in checked(rows, owner) if instant(r["created_at"]) <= as_of}
    active = [r for r in visible.values() if r.get("superseded_by") not in visible]
    wanted = terms(query)
    hits = []
    for row in active:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", row["text"])
        quote = max(sentences, key=lambda s: len(terms(s) & wanted))
        matched = terms(quote) & wanted
        if not matched or len(matched) * 2 < len(wanted):
            continue
        conflicts = [
            other["id"]
            for other in active
            if row.get("topic")
            and other.get("topic") == row["topic"]
            and row.get("value") is not None
            and other.get("value") is not None
            and row["value"] != other["value"]
        ]
        hits.append(
            dict(
                id=row["id"],
                source=row.get("source") or "unknown",
                created_at=row["created_at"],
                excerpt=quote,
                matched=sorted(matched),
                conflicts=conflicts,
            )
        )
    hits.sort(key=lambda x: (len(x["matched"]), instant(x["created_at"])), reverse=True)
    return dict(
        status="insufficient"
        if not hits
        else "conflict"
        if any(h["conflicts"] for h in hits[:5])
        else "matched",
        evidence=hits[:5],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["pack", "find"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--owner", required=True)
    parser.add_argument("--query")
    parser.add_argument("--as-of", type=instant, default=datetime.now(timezone.utc))
    args = parser.parse_args()
    password = os.getenv(ENV_VAULT_PASSWORD)
    if not password and args.action == "pack" and not sys.stdin.isatty():
        parser.error("Set BRAINVAULT_PASSWORD before piping records")
    password = password or getpass.getpass("Vault passphrase: ")
    try:
        if args.action == "pack":
            rows = checked(json.load(sys.stdin), args.owner)
            print(write_encrypted_export(rows, password, args.path))
        else:
            if not args.query:
                parser.error("Supply --query")
            rows = decrypt_memories(args.path.read_bytes(), password)
            print(json.dumps(search(rows, args.owner, args.query, args.as_of), indent=2))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, InvalidToken):
        parser.error("Check the owner, passphrase and input snapshot")


if __name__ == "__main__":
    main()
