"""Offline, date-aware retrieval over encrypted research snapshots."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from cryptography.fernet import InvalidToken

from brainvault import ENV_VAULT_PASSWORD, decrypt_memories, write_encrypted_export


def instant(value):
    date = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if date.tzinfo is None:
        raise ValueError("Include a UTC offset")
    return date


def read_note(path):
    note = json.loads(path.read_text("utf8"))
    digest = note["report_sha256"]
    if note["schema"] != "research-note/v1" or not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid report reference")
    raw = path.with_name(digest + ".json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Report checksum mismatch")
    report = json.loads(raw)
    instant(report["created_at"])
    keys = ("symbol", "exchange", "created_at", "data_kind", "first", "last")
    expected = {k: report[k] for k in keys}
    expected.update(
        schema="research-note/v1",
        report_sha256=digest,
        forecasts={
            k: dict(mae=v["mae"], horizon=v["horizon"], count=len(v["records"]))
            for k, v in report["forecasts"].items()
        },
        strategies=[
            {k: r[k] for k in ("rule", "cost_bps", "trade_count", "net_return", "max_drawdown")}
            for r in report["replays"]
        ],
    )
    if note != expected or note["data_kind"] not in ("synthetic", "historical"):
        raise ValueError("Summary differs from source report")
    return note


def pack(folder, destination, password):
    notes = [read_note(path) for path in sorted(folder.glob("*.note.json"))]
    if not notes:
        raise ValueError("No research summaries found")
    return write_encrypted_export(notes, password, destination)


def find(notes, symbol, exchange, kind, cutoff, rule=None):
    seen = set()
    for note in sorted(notes, key=lambda n: instant(n["created_at"]), reverse=True):
        if (
            note["schema"] != "research-note/v1"
            or note["symbol"] != symbol
            or note["exchange"] != exchange
            or note["data_kind"] != kind
            or instant(note["created_at"]) > cutoff
        ):
            continue
        if rule and not any(row["rule"] == rule for row in note["strategies"]):
            continue
        if note["report_sha256"] not in seen:
            seen.add(note["report_sha256"])
            yield note


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("pack")
    create.add_argument("folder", type=Path)
    create.add_argument("destination", type=Path)
    search = actions.add_parser("find")
    search.add_argument("snapshot", type=Path)
    search.add_argument("--symbol", required=True, type=str.upper)
    search.add_argument("--exchange", required=True, choices=["NSE", "BSE","FX","CRYPTO"])
    search.add_argument("--kind", required=True, choices=["synthetic", "historical"])
    search.add_argument("--as-of", type=instant, required=True)
    search.add_argument("--rule")
    args = parser.parse_args()
    password = os.getenv(ENV_VAULT_PASSWORD) or getpass.getpass("Research passphrase: ")
    try:
        if args.action == "pack":
            print(pack(args.folder, args.destination, password))
        else:
            notes = decrypt_memories(args.snapshot.read_bytes(), password)
            print(
                json.dumps(
                    list(find(notes, args.symbol, args.exchange, args.kind, args.as_of, args.rule)),
                    indent=2,
                )
            )
    except (OSError, InvalidToken, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"Check the research files, format and passphrase ({type(error).__name__})")


if __name__ == "__main__":
    main()
