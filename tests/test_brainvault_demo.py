"""Focused tests for BrainVault encryption and the offline demo contract."""

from __future__ import annotations

import base64
import hashlib
import json
import sys

import pytest
from cryptography.fernet import Fernet, InvalidToken

import demo_brainvault
from brainvault import (
    ENV_API_BASE,
    ENVELOPE_PREFIX,
    decrypt_memories,
    encrypt_memories,
    get_latest_export,
    should_store_memory,
    write_encrypted_export,
)
from demo_brainvault import SAMPLE_TURNS, local_recall, main, run_demo


@pytest.fixture(autouse=True)
def _no_ambient_api_url(monkeypatch) -> None:
    """Keep the offline suite offline even when a live API URL is configured."""
    monkeypatch.delenv(ENV_API_BASE, raising=False)


def test_bv1_encrypt_decrypt_roundtrip_and_wrong_password() -> None:
    records = [{"text": "Prefer Qdrant HNSW + Redis cache", "importance": 9}]
    blob = encrypt_memories(records, password="correct-horse-battery")
    assert blob.decode("utf-8").startswith(ENVELOPE_PREFIX)
    assert decrypt_memories(blob, password="correct-horse-battery") == records
    with pytest.raises(InvalidToken):
        decrypt_memories(blob, password="wrong-password")


def test_legacy_sha256_fernet_export_remains_readable() -> None:
    records = [{"text": "Legacy SanDisk hackathon export", "importance": 8}]
    legacy_key = base64.urlsafe_b64encode(hashlib.sha256(b"legacy-pass").digest())
    legacy_blob = Fernet(legacy_key).encrypt(json.dumps(records).encode("utf-8"))
    assert decrypt_memories(legacy_blob, password="legacy-pass") == records


def test_remember_gate_skips_questions_and_keeps_project_facts() -> None:
    assert should_store_memory("We run Qdrant for hybrid vector search.") is True
    assert should_store_memory("What time is the meeting today?") is False
    assert should_store_memory("How does Qdrant handle HNSW?") is False


def test_demo_roundtrip_sample_and_output_contract(tmp_path) -> None:
    password = "vault-test-password"
    summary = run_demo(vault_dir=tmp_path, password=password)

    assert len(SAMPLE_TURNS) == 6
    assert summary["accepted_count"] == 4
    assert summary["skipped_count"] == 2
    assert summary["accepted_count"] + summary["skipped_count"] == len(SAMPLE_TURNS)
    assert summary["wrong_key_rejected"] is True
    assert summary["restored_count"] == summary["accepted_count"]
    assert len(summary["gated_turns"]) == len(SAMPLE_TURNS)
    assert summary["gated_turns"][1] == {
        "text": "What time is the meeting today?",
        "stored": False,
    }
    assert summary["gated_turns"][4]["stored"] is False
    assert summary["ciphertext_format"].startswith("BV1:")
    assert "password" not in summary
    assert password not in json.dumps(summary)
    assert len(summary["recalled"]) >= 1
    assert get_latest_export(tmp_path).exists()


def test_persistent_cli_fails_closed_without_password_when_noninteractive(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.delenv("BRAINVAULT_PASSWORD", raising=False)
    monkeypatch.setattr(sys, "argv", ["demo_brainvault.py", "--vault-dir", str(tmp_path)])

    class NonInteractiveStdin:
        @staticmethod
        def isatty() -> bool:
            return False

    monkeypatch.setattr(sys, "stdin", NonInteractiveStdin())
    with pytest.raises(SystemExit):
        main()
    assert not (tmp_path / "exports").exists()


def test_persistent_cli_uses_environment_secret_without_printing_it(
    tmp_path, monkeypatch, capsys
) -> None:
    secret = "environment-only-test-secret"
    monkeypatch.setenv("BRAINVAULT_PASSWORD", secret)
    monkeypatch.setattr(
        sys,
        "argv",
        ["demo_brainvault.py", "--vault-dir", str(tmp_path), "--json"],
    )

    main()
    captured = capsys.readouterr()
    summary = json.loads(captured.out)
    assert summary["accepted_count"] == 4
    assert secret not in captured.out
    assert secret not in captured.err
    assert get_latest_export(tmp_path).exists()


def test_default_temporary_cli_needs_no_password_and_prints_json(monkeypatch, capsys) -> None:
    monkeypatch.delenv("BRAINVAULT_PASSWORD", raising=False)
    monkeypatch.setattr(sys, "argv", ["demo_brainvault.py", "--json"])

    main()
    summary = json.loads(capsys.readouterr().out)
    assert summary["accepted_count"] == 4
    assert summary["skipped_count"] == 2
    assert "demo-passphrase-change-me" not in json.dumps(summary)


def test_default_temporary_cli_ignores_configured_passphrase(monkeypatch, capsys) -> None:
    secret = "real-persistent-vault-secret"
    monkeypatch.setenv("BRAINVAULT_PASSWORD", secret)
    monkeypatch.setattr(sys, "argv", ["demo_brainvault.py", "--json"])
    used: list[str] = []

    def recording_run_demo(**kwargs):
        used.append(kwargs["password"])
        return run_demo(**kwargs)

    monkeypatch.setattr(demo_brainvault, "run_demo", recording_run_demo)
    main()
    main()
    capsys.readouterr()
    assert secret not in used
    assert len(set(used)) == 2


def test_write_encrypted_export_is_discoverable(tmp_path) -> None:
    records = [{"text": "Store memory on USB drive", "importance": 7}]
    written = write_encrypted_export(records, password="usb-secret", vault_dir=tmp_path)
    latest = get_latest_export(tmp_path)
    assert latest == written
    assert local_recall(records, "USB drive", top_k=1)[0]["memory"]["text"] == records[0]["text"]


def test_restore_dry_run_does_not_contact_api(tmp_path, monkeypatch, capsys) -> None:
    import restore_from_usb

    write_encrypted_export([{"text": "A memory"}, {"tags": []}], "secret", tmp_path)
    monkeypatch.setenv("BRAINVAULT_PASSWORD", "secret")
    monkeypatch.setattr(
        sys, "argv", ["restore_from_usb.py", "--vault-dir", str(tmp_path), "--dry-run"]
    )
    monkeypatch.setattr(
        restore_from_usb.requests, "post", lambda *args, **kwargs: pytest.fail("API called")
    )
    restore_from_usb.main()
    output = capsys.readouterr().out
    assert "Restorable records: 1" in output
    assert "Invalid records: 1" in output


def test_cli_requires_explicit_sync(monkeypatch, capsys):
    monkeypatch.setenv(ENV_API_BASE, "https://example.invalid")
    monkeypatch.setattr(sys, "argv", ["demo_brainvault.py", "--json"])
    monkeypatch.setattr(
        demo_brainvault, "_remember_live", lambda *a: pytest.fail("unexpected sync")
    )
    main()
    assert json.loads(capsys.readouterr().out)["live_api_restored"] == 0
