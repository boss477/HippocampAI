"""Tests for BrainVault portable encryption, legacy compatibility, and offline demo."""

from __future__ import annotations

import base64
import hashlib
import json

import pytest
from cryptography.fernet import Fernet, InvalidToken

from brainvault import (
    ENVELOPE_PREFIX,
    decrypt_memories,
    encrypt_memories,
    get_latest_export,
    should_store_memory,
    write_encrypted_export,
)
from demo_brainvault import local_recall, run_demo


def test_bv1_encrypt_decrypt_roundtrip_and_wrong_password():
    records = [{"text": "Prefer Qdrant HNSW + Redis cache", "importance": 9}]
    blob = encrypt_memories(records, password="correct-horse-battery")
    assert blob.decode("utf-8").startswith(ENVELOPE_PREFIX)

    restored = decrypt_memories(blob, password="correct-horse-battery")
    assert restored == records

    with pytest.raises(InvalidToken):
        decrypt_memories(blob, password="wrong-password")


def test_legacy_sha256_fernet_export_remains_readable():
    records = [{"text": "Legacy SanDisk hackathon export", "importance": 8}]
    legacy_key = base64.urlsafe_b64encode(hashlib.sha256(b"legacy-pass").digest())
    legacy_blob = Fernet(legacy_key).encrypt(json.dumps(records).encode("utf-8"))

    assert decrypt_memories(legacy_blob, password="legacy-pass") == records


def test_remember_gate_skips_questions_and_keeps_project_facts():
    assert should_store_memory("We run Qdrant for hybrid vector search.") is True
    assert should_store_memory("What time is the meeting today?") is False
    assert should_store_memory("How does Qdrant handle HNSW?") is False


def test_run_demo_end_to_end_and_latest_export(tmp_path):
    summary = run_demo(vault_dir=tmp_path, password="vault-test-password")

    assert summary["accepted_count"] == 4
    assert summary["skipped_count"] == 2
    assert summary["wrong_key_rejected"] is True
    assert summary["restored_count"] == 4
    assert len(summary["recalled"]) >= 1
    assert get_latest_export(tmp_path).exists()


def test_write_encrypted_export_is_discoverable(tmp_path):
    records = [{"text": "Store memory on USB drive", "importance": 7}]
    written = write_encrypted_export(records, password="usb-secret", vault_dir=tmp_path)
    latest = get_latest_export(tmp_path)
    assert latest == written
    assert local_recall(records, "USB drive", top_k=1)[0]["memory"]["text"] == records[0]["text"]
