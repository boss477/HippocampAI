import pytest

import brainvault as vault


def test_interrupted_publish_keeps_previous_snapshot(tmp_path, monkeypatch):
    original = vault.write_encrypted_export([], "pass", tmp_path)
    def interrupt(*args):
        raise OSError("unplugged")
    monkeypatch.setattr(vault.os, "replace", interrupt)
    with pytest.raises(OSError, match="unplugged"):
        vault.write_encrypted_export([{"text":"new"}], "pass", tmp_path)
    assert list(original.parent.iterdir()) == [original]
