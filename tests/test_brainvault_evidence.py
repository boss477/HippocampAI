import pytest

from vault_evidence import instant, search


def test_revision_conflict_and_abstention():
    old = dict(
        id="1",
        text="Other details. Vault uses blue.",
        topic="color",
        value="blue",
        created_at="2025-01-01T00:00:00Z",
        source="memo",
        user_id="u",
        superseded_by="2",
    )
    new = dict(
        old,
        id="2",
        text="Vault uses red.",
        value="red",
        created_at="2025-02-01T00:00:00Z",
        superseded_by=None,
    )
    rows = [old, new]
    now = instant("2025-03-01T00:00:00Z")
    match = search(rows, "u", "vault", instant("2025-01-02T00:00:00Z"))
    assert match["evidence"][0]["excerpt"] == "Vault uses blue."
    assert [r["id"] for r in search(rows, "u", "vault", now)["evidence"]] == ["2"]
    rows.append(dict(new, id="3", value="pink", text="Vault uses pink."))
    assert search(rows, "u", "vault", now)["status"] == "conflict"
    assert search(rows, "u", "where is coffee", now)["status"] == "insufficient"
    with pytest.raises(ValueError):
        search(rows, "other", "vault", now)
