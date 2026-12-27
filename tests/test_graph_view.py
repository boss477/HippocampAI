"""Tests for the 3D memory knowledge graph view (Phase 2).

These run offline, with no Qdrant, Redis or LLM:

    python -m pytest --noconftest -q tests/test_graph_view.py
"""

from __future__ import annotations

import json
import sys
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# The package imports sentence-transformers at import time. These tests never
# embed anything, so a stand-in keeps them light when it isn't installed.
try:  # pragma: no cover - depends on the environment
    import sentence_transformers  # noqa: F401
except ImportError:  # pragma: no cover
    _stub = types.ModuleType("sentence_transformers")

    class _Unused:
        """Constructs fine (some modules build an embedder at import), never embeds."""

        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, name):
            raise RuntimeError("sentence-transformers is not installed")

    _stub.SentenceTransformer = _Unused
    _stub.CrossEncoder = _Unused
    sys.modules["sentence_transformers"] = _stub

from hippocampai.graph.indexing import (  # noqa: E402
    build_graph_from_memories,
    index_memory,
    stable_fact_id,
)
from hippocampai.graph.knowledge_graph import KnowledgeGraph  # noqa: E402
from hippocampai.graph.memory_graph import RelationType  # noqa: E402
from hippocampai.graph.view import build_graph_view, render_graph_page  # noqa: E402
from hippocampai.models.memory import Memory, MemoryType  # noqa: E402
from hippocampai.pipeline.entity_recognition import (  # noqa: E402
    EntityRecognizer,
    EntityRelationship,
)
from hippocampai.pipeline.entity_recognition import RelationType as EntityRelationType  # noqa: E402
from hippocampai.pipeline.fact_extraction import FactExtractionPipeline  # noqa: E402

T0 = datetime(2026, 3, 1, tzinfo=timezone.utc)


def _memory(
    mid: str,
    text: str,
    user: str = "alice",
    importance: float = 5.0,
    day: int = 0,
    tags=None,
    mtype: str = "fact",
) -> Memory:
    return Memory(
        id=mid,
        text=text,
        user_id=user,
        type=MemoryType(mtype),
        importance=importance,
        tags=tags or [],
        created_at=T0 + timedelta(days=day),
    )


@pytest.fixture()
def shared_graph():
    """Alice and Bob both mention Google; Bob's memory links two entities."""
    alice = [
        _memory(
            "a1", "I work at Google as a software engineer.", importance=8, day=0, tags=["work"]
        ),
        _memory("a2", "Sarah Chen is my manager.", importance=6, day=2, tags=["work", "people"]),
        _memory("a3", "I prefer filter coffee in the morning.", importance=3, day=5, tags=["food"]),
    ]
    bob = [
        _memory(
            "b1",
            "I work at Google and Priya Nair is my mentor.",
            user="bob",
            day=1,
            tags=["secret-bob-tag"],
        )
    ]
    graph = build_graph_from_memories(alice + bob)
    # An entity-entity edge derived only from Bob's memory, carrying his text.
    graph.link_entities(
        EntityRelationship(
            from_entity_id="person_priya_nair",
            to_entity_id="organization_google",
            relation_type=EntityRelationType.WORKS_AT,
            confidence=0.9,
            context="bob's private sentence",
        )
    )
    graph.add_relationship("a3", "a1", RelationType.RELATED_TO, 0.4)
    return graph, alice, bob


def test_stable_fact_id_is_deterministic_and_normalised():
    assert stable_fact_id("Likes  Coffee") == stable_fact_id("likes coffee")
    assert stable_fact_id("likes coffee") != stable_fact_id("likes tea")
    assert stable_fact_id("x").startswith("fact_") and len(stable_fact_id("x")) == 17


def test_index_memory_adds_memory_entities_facts_and_topics():
    graph = KnowledgeGraph()
    memory = _memory("m1", "I work at Google as a software engineer.", tags=["work"])
    counts = index_memory(graph, memory, EntityRecognizer(), FactExtractionPipeline())

    assert "m1" in graph.graph and graph.graph.nodes["m1"]["node_type"] == "memory"
    assert counts["entities"] >= 1 and counts["facts"] >= 1 and counts["topics"] == 1
    kinds = {graph.graph.nodes[n].get("node_type") for n in graph.graph.successors("m1")}
    assert {"entity", "fact", "topic"} <= kinds
    assert "m1" in graph._user_graphs["alice"]


def test_view_is_scoped_to_one_user(shared_graph):
    graph, alice, bob = shared_graph
    view = build_graph_view(graph, user_id="alice", memories=alice + bob)
    ids = {n["id"] for n in view["nodes"]}
    text = json.dumps(view)

    assert {"a1", "a2", "a3"} <= ids
    assert "b1" not in ids
    assert "secret-bob-tag" not in text and "bob's private sentence" not in text
    assert "Priya" not in text  # only reachable through Bob's memory
    google = next(n for n in view["nodes"] if n["id"] == "entity_organization_google")
    assert google["mentions"] == 1  # Bob's mention is not counted
    # Global attributes that could carry another user's data are not copied.
    for node in view["nodes"]:
        assert "source" not in node and "context" not in node and "mention_count" not in node
    for link in view["links"]:
        assert set(link) == {"source", "target", "relation", "edge_type", "weight"}
        assert link["source"] in ids and link["target"] in ids


def test_view_fields_and_stats(shared_graph):
    graph, alice, _ = shared_graph
    view = build_graph_view(graph, user_id="alice", memories=alice)
    memory_nodes = [n for n in view["nodes"] if n["kind"] == "memory"]

    # Most important memory first.
    assert [n["id"] for n in memory_nodes] == ["a1", "a2", "a3"]
    a1 = memory_nodes[0]
    assert a1["text"].startswith("I work at Google") and a1["importance"] == 8.0
    assert a1["tags"] == ["work"] and a1["created_at"].startswith("2026-03-01")
    assert a1["val"] > memory_nodes[-1]["val"]

    stats = view["stats"]
    assert stats["nodes"] == len(view["nodes"]) and stats["links"] == len(view["links"])
    assert stats["by_kind"]["memory"] == 3
    assert stats["by_relation"].get("related_to", 0) >= 1
    assert stats["first_memory_at"] < stats["last_memory_at"]
    assert stats["truncated"] is False
    assert all(isinstance(n["community"], int) for n in view["nodes"])
    assert stats["communities"] == len({n["community"] for n in view["nodes"]})
    json.dumps(view)  # JSON-ready


def test_cap_keeps_the_most_important_memories(shared_graph):
    graph, alice, _ = shared_graph
    view = build_graph_view(graph, user_id="alice", memories=alice, max_nodes=2)
    assert [n["id"] for n in view["nodes"]] == ["a1", "a2"]
    assert view["stats"]["truncated"] is True


def test_include_kinds_filters_nodes(shared_graph):
    graph, alice, _ = shared_graph
    view = build_graph_view(graph, user_id="alice", memories=alice, include_kinds=["topic"])
    assert {n["kind"] for n in view["nodes"]} == {"memory", "topic"}


def test_view_without_memory_objects_still_labels_nodes(shared_graph):
    graph, _, _ = shared_graph
    view = build_graph_view(graph, user_id="alice")
    a1 = next(n for n in view["nodes"] if n["id"] == "a1")
    assert a1["label"] == "fact memory" and a1["text"] is None


def test_unknown_user_gives_an_empty_view(shared_graph):
    graph, _, _ = shared_graph
    view = build_graph_view(graph, user_id="nobody")
    assert view["nodes"] == [] and view["links"] == [] and view["stats"]["communities"] == 0


def test_rendered_page_embeds_data_safely():
    graph = build_graph_from_memories(
        [
            _memory("x1", "</script><script>alert(1)</script> & more", tags=["<b>tag</b>"]),
        ]
    )
    view = build_graph_view(graph, user_id="alice", memories=None)
    view["nodes"][0]["text"] = "</script><script>alert(1)</script>"
    page = render_graph_page(view, title="A <title> & co")

    assert "</script><script>alert(1)" not in page
    assert "\\u003c/script\\u003e" in page
    assert "<title>A &lt;title&gt; &amp; co</title>" in page
    assert '<script src="/graph3d/vendor/3d-force-graph.min.js"></script>' in page
    assert "/*__GRAPH_DATA__*/" not in page and "<!--FORCE_GRAPH_LIBRARY-->" not in page
    start = page.index("window.HIPPO_GRAPH = ") + len("window.HIPPO_GRAPH = ")
    end = page.index(";</script>", start)
    embedded = json.loads(page[start:end])
    assert embedded["nodes"][0]["text"] == "</script><script>alert(1)</script>"


def test_rendered_page_can_inline_the_library():
    page = render_graph_page(None, inline_library=True)
    assert "window.HIPPO_GRAPH = null;" in page
    assert "3d-force-graph" in page and 'src="/graph3d/vendor' not in page
    assert len(page) > 1_000_000


def test_cli_demo_writes_html_and_json(tmp_path):
    from hippocampai.graph.cli import main

    html = tmp_path / "demo.html"
    data = tmp_path / "demo.json"
    assert main(["--demo", "-o", str(html)]) == 0
    assert main(["--demo", "-o", str(data)]) == 0
    view = json.loads(data.read_text(encoding="utf-8"))
    assert view["user_id"] == "demo_user"
    assert view["stats"]["by_kind"]["memory"] == 25
    assert {"supersedes", "contradicts"} <= set(view["stats"]["by_relation"])
    assert "window.HIPPO_GRAPH = {" in html.read_text(encoding="utf-8")


def test_cli_reads_memories_jsonl_and_saved_graph(tmp_path):
    from hippocampai.graph.cli import main
    from hippocampai.graph.graph_persistence import save

    memories = [
        _memory("m1", "I work at Google.", user="carol", tags=["work"]),
        _memory("m2", "I live in Chennai.", user="carol", tags=["home"]),
    ]
    jsonl = tmp_path / "carol.jsonl"
    jsonl.write_text("\n".join(m.model_dump_json() for m in memories), encoding="utf-8")
    out = tmp_path / "carol.json"
    assert main(["--memories", str(jsonl), "-o", str(out)]) == 0
    view = json.loads(out.read_text(encoding="utf-8"))
    assert view["user_id"] == "carol" and view["stats"]["by_kind"]["memory"] == 2

    saved = tmp_path / "graph.json"
    save(build_graph_from_memories(memories), str(saved))
    out2 = tmp_path / "from-saved.json"
    assert main(["--graph-file", str(saved), "--with-memories", str(jsonl), "-o", str(out2)]) == 0
    view2 = json.loads(out2.read_text(encoding="utf-8"))
    assert {n["id"] for n in view2["nodes"] if n["kind"] == "memory"} == {"m1", "m2"}
    assert any(n.get("text") == "I live in Chennai." for n in view2["nodes"])


# ---------------------------------------------------------------- API routes


class _FakeClient:
    def __init__(self, memories, graph=None):
        self._memories = memories
        self.graph = graph or KnowledgeGraph()

    def get_memories(self, user_id, filters=None, limit=100):
        return [m for m in self._memories if m.user_id == user_id][:limit]


@pytest.fixture()
def api(shared_graph):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    try:
        from hippocampai.api import graph_routes
        from hippocampai.api.deps import get_memory_client
    except Exception as exc:  # optional server dependencies missing
        pytest.skip(f"API dependencies not installed: {exc}")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    graph, alice, bob = shared_graph
    app = FastAPI()
    app.include_router(graph_routes.router)
    fake = _FakeClient(alice + bob, graph)
    app.dependency_overrides[get_memory_client] = lambda: fake
    return TestClient(app), fake


def test_api_view_uses_the_live_graph(api):
    client, _ = api
    r = client.get("/api/graph/view", params={"user_id": "alice"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "live" and body["user_id"] == "alice"
    assert {"a1", "a2", "a3"} <= {n["id"] for n in body["nodes"]}
    assert "b1" not in {n["id"] for n in body["nodes"]}


def test_api_rebuilds_when_the_live_graph_has_no_memories(api):
    client, fake = api
    fake.graph = KnowledgeGraph()
    r = client.get("/api/graph/view", params={"user_id": "alice", "kinds": "entity,topic"})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "rebuilt"
    assert {n["kind"] for n in body["nodes"]} <= {"memory", "entity", "topic"}
    assert body["stats"]["by_kind"]["memory"] == 3


def test_api_rejects_bad_input(api):
    client, _ = api
    assert client.get("/api/graph/view").status_code == 422
    assert (
        client.get(
            "/api/graph/view", params={"user_id": "alice", "kinds": "spaceships"}
        ).status_code
        == 400
    )
    assert (
        client.get("/api/graph/view", params={"user_id": "alice", "max_nodes": 0}).status_code
        == 422
    )


def test_api_serves_the_page_and_library(api):
    client, _ = api
    page = client.get("/graph3d")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert "/graph3d/vendor/3d-force-graph.min.js" in page.text
    lib = client.get("/graph3d/vendor/3d-force-graph.min.js")
    assert lib.status_code == 200 and lib.content.startswith(b"// Version 1.81.9 3d-force-graph")


def test_edges_between_shared_entities_need_a_common_memory(shared_graph):
    graph, alice, _ = shared_graph
    # Alice mentions Google (a1) and Sarah Chen (a2) in different memories.
    # An edge between them that came from somewhere else must not appear.
    assert graph.link_entities(
        EntityRelationship(
            from_entity_id="person_sarah_chen",
            to_entity_id="organization_google",
            relation_type=EntityRelationType.WORKS_AT,
            confidence=0.8,
            context="from another user",
        )
    )
    view = build_graph_view(graph, user_id="alice", memories=alice)
    pairs = {(link["source"], link["target"]) for link in view["links"]}
    assert ("entity_person_sarah_chen", "entity_organization_google") not in pairs
    assert {"entity_person_sarah_chen", "entity_organization_google"} <= {
        n["id"] for n in view["nodes"]
    }


def test_only_given_memories_hides_memories_missing_from_storage(shared_graph):
    graph, alice, _ = shared_graph
    still_stored = [m for m in alice if m.id != "a2"]  # a2 was deleted from storage
    view = build_graph_view(graph, user_id="alice", memories=still_stored, only_given_memories=True)
    ids = {n["id"] for n in view["nodes"]}
    assert "a2" not in ids and "entity_person_sarah_chen" not in ids
    assert {"a1", "a3"} <= ids


def test_index_entry_pointing_at_another_users_node_is_ignored(shared_graph):
    graph, alice, bob = shared_graph
    graph._user_graphs["alice"].add("b1")  # stale or corrupted index entry
    view = build_graph_view(graph, user_id="alice", memories=alice + bob)
    assert "b1" not in {n["id"] for n in view["nodes"]}


def test_cli_refuses_to_mix_users_unless_asked(tmp_path):
    from hippocampai.graph.cli import main

    jsonl = tmp_path / "two-users.jsonl"
    jsonl.write_text(
        "\n".join(
            m.model_dump_json()
            for m in [
                _memory("m1", "I work at Google.", user="ann"),
                _memory("m2", "Hi", user="ben"),
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit, match="2 users"):
        main(["--memories", str(jsonl), "-o", str(tmp_path / "x.json")])
    assert main(["--memories", str(jsonl), "--user", "ann", "-o", str(tmp_path / "a.json")]) == 0
    ann = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert {n["id"] for n in ann["nodes"] if n["kind"] == "memory"} == {"m1"}
    assert main(["--memories", str(jsonl), "--all-users", "-o", str(tmp_path / "all.json")]) == 0


def test_cli_reads_the_exporters_gzipped_jsonl_with_header(tmp_path):
    import gzip

    from hippocampai.graph.cli import main

    header = {"schema": "hippocampai-export", "version": "1.0", "exported_at": "2026-12-01"}
    record = {
        "id": "m9",
        "text": "I live in Chennai.",
        "user_id": "dee",
        "type": "fact",
        "importance": 6.0,
        "confidence": 0.9,
        "tags": ["home"],
        "created_at": "2026-12-01T00:00:00+00:00",
        "updated_at": "2026-12-01T00:00:00+00:00",
        "metadata": {},
        "vector": [0.1, 0.2],
        "namespace": "default",
    }
    path = tmp_path / "export.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write(json.dumps(header) + "\n" + json.dumps(record) + "\n")
    out = tmp_path / "dee.json"
    assert main(["--memories", str(path), "-o", str(out)]) == 0
    view = json.loads(out.read_text(encoding="utf-8"))
    assert view["user_id"] == "dee"
    assert [n["text"] for n in view["nodes"] if n["kind"] == "memory"] == ["I live in Chennai."]


def test_api_never_shows_memories_deleted_from_storage(api):
    client, fake = api
    fake._memories = [m for m in fake._memories if m.id != "a2"]
    body = client.get("/api/graph/view", params={"user_id": "alice"}).json()
    assert body["source"] == "live"
    assert "a2" not in {n["id"] for n in body["nodes"]}
