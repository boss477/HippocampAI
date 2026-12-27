import hashlib
import json

import pytest

from research_vault import find, instant, read_note


def test_cutoff_filters_newer_results_and_other_markets():
    base = dict(
        schema="research-note/v1",
        symbol="DEMO",
        exchange="NSE",
        data_kind="synthetic",
        created_at="2025-02-01T00:00:00Z",
        report_sha256="a",
        strategies=[{"rule": "watch"}],
    )
    rows = [
        base,
        base,
        dict(base, exchange="BSE", report_sha256="b"),
        dict(base, data_kind="historical", report_sha256="c"),
        dict(base, created_at="2025-02-02T00:00:00Z", report_sha256="d"),
    ]
    assert list(
        find(rows, "DEMO", "NSE", "synthetic", instant("2025-02-01T06:00:00+05:30"), "watch")
    ) == [base]
    with pytest.raises(ValueError):
        instant("2025-02-02")


def test_modified_summary_and_changed_source_are_rejected(tmp_path):
    common = dict(
        symbol="DEMO",
        exchange="NSE",
        created_at="2025-01-02T00:00:00Z",
        data_kind="synthetic",
        first="2024-01-01",
        last="2025-01-01",
        forecasts={},
    )
    raw = json.dumps(dict(common, replays=[])).encode()
    digest = hashlib.sha256(raw).hexdigest()
    source = tmp_path / (digest + ".json")
    source.write_bytes(raw)
    note = tmp_path / "run.note.json"
    row = dict(common, schema="research-note/v1", report_sha256=digest, strategies=[])
    note.write_text(json.dumps(row))
    assert read_note(note) == row
    note.write_text(json.dumps(dict(row, data_kind="historical")))
    with pytest.raises(ValueError, match="Summary"):
        read_note(note)
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        read_note(note)
