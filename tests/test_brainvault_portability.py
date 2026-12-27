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
        vault.write_encrypted_export([{"text":"new"}], "pass", tmp_path)
    assert list(original.parent.iterdir()) == [original]


def test_copy_to_another_root_and_reject_truncation(tmp_path):
    records = [{"text":"Caf\u00e9", "tags":["notes"], "importance":8}]
    source = vault.write_encrypted_export(records, "pass", tmp_path / "A")
    destination = tmp_path / "B" / "exports"
    shutil.copytree(source.parent, destination)
    copied = vault.get_latest_export(destination).read_bytes()
    assert vault.decrypt_memories(copied, "pass") == records
    with pytest.raises(InvalidToken):
        vault.decrypt_memories(copied[:-16], "pass")
