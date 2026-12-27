import shutil

import pytest
from cryptography.fernet import InvalidToken

import brainvault as vault


def test_interrupted_publish_keeps_previous_snapshot(tmp_path, monkeypatch):
    original = vault.write_encrypted_export([], "pass", tmp_path)

    def interrupt(*args):
        raise OSError("unplugged")

    monkeypatch.setattr(vault.os, "replace", interrupt)
    with pytest.raises(OSError, match="unplugged"):
        vault.write_encrypted_export([{"text": "new"}], "pass", tmp_path)
    assert list(original.parent.iterdir()) == [original]


def test_copy_to_another_root_and_reject_truncation(tmp_path):
    records = [{"text": "Caf\u00e9", "tags": ["notes"], "importance": 8}]
    source = vault.write_encrypted_export(records, "pass", tmp_path / "A")
    destination = tmp_path / "B" / "exports"
    shutil.copytree(source.parent, destination)
    copied = vault.get_latest_export(destination).read_bytes()
    assert vault.decrypt_memories(copied, "pass") == records
    with pytest.raises(InvalidToken):
        vault.decrypt_memories(copied[:-16], "pass")


def test_export_scope(tmp_path, monkeypatch):
    from unittest.mock import Mock

    import export_to_usb as export

    rows = [{"user_id": "u", "session_id": sid, "text": sid} for sid in ["one", "two"]]
    monkeypatch.delenv("BRAINVAULT_TOKEN", raising=False)
    response = Mock(status_code=200)
    response.json.return_value = rows
    monkeypatch.setattr(export.requests, "post", Mock(return_value=response))

    def save():
        return export.export_memories_to_usb("u", "one", "pass", tmp_path)

    assert export.decrypt_export_file(save(), "pass") == rows[:1]
    rows[1]["user_id"] = "other"
    with pytest.raises(ValueError, match="owner"):
        save()
    response.json.return_value = [rows[0]] * 1001
    with pytest.raises(ValueError, match="truncated"):
        save()
    assert len(list(tmp_path.rglob("*.enc"))) == 1


def test_review_copy_preserves_source_and_selects_rows(tmp_path, monkeypatch, capsys):
    import sys

    import restore_from_usb as restore

    rows = [{"text": "original"}, {"memory": {"text": "old", "vector": [1]}}, {"text": "skip"}]
    original = vault.write_encrypted_export(rows, "pass", tmp_path)
    monkeypatch.setenv("BRAINVAULT_PASSWORD", "pass")
    monkeypatch.setattr(restore.requests, "post", lambda *a, **k: pytest.fail("network"))
    monkeypatch.setattr(restore.getpass, "getpass", lambda *a: "corrected")
    cli = ["restore", "--file", str(original), "--only", "1", "--only", "2"]
    monkeypatch.setattr(
        sys, "argv", cli + ["--save-copy", str(tmp_path / "copy"), "--edit", "2", "--drop", "1"]
    )
    restore.main()
    copy = vault.get_latest_export(tmp_path / "copy")
    saved = vault.decrypt_memories(copy.read_bytes(), "pass")
    assert len(saved) == 1
    assert saved[0]["memory"]["text"] == "corrected"
    assert "vector" not in saved[0]["memory"]
    assert vault.decrypt_memories(original.read_bytes(), "pass") == rows
    monkeypatch.setattr(sys, "argv", cli + ["--inspect"])
    restore.main()
    assert "skip" not in capsys.readouterr().out
