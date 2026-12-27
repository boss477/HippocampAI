"""A small, fictional set of memories for trying the 3D graph viewer.

Everything here is made up. It needs no LLM and no vector database: the
pattern-based extractors turn it into entities, facts and topics, and a few
hand-made memory-to-memory links show how ``contradicts``, ``supersedes`` and
``similar_to`` look in the viewer.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from hippocampai.graph.knowledge_graph import KnowledgeGraph
from hippocampai.graph.memory_graph import RelationType

DEMO_USER_ID = "demo_user"

# (key, days after start, type, importance, tags, text)
_DEMO_MEMORIES: list[tuple[str, int, str, float, list[str], str]] = [
    ("job_old", 0, "fact", 8.0, ["work"], "I work at Northwind Labs as a data engineer in Pune."),
    ("manager", 3, "fact", 6.5, ["work", "people"], "Maya Rao is my manager at Northwind Labs."),
    ("lives", 5, "fact", 7.0, ["home"], "I live in Pune near the river with my sister Anika."),
    ("coffee", 8, "preference", 4.0, ["food"], "I prefer filter coffee in the morning, no sugar."),
    (
        "standup",
        10,
        "habit",
        5.0,
        ["work", "routine"],
        "I join the team standup every day at 9:30.",
    ),
    (
        "python",
        14,
        "fact",
        6.0,
        ["skills"],
        "I know Python and SQL well and use Airflow every day.",
    ),
    (
        "rust_goal",
        20,
        "goal",
        7.5,
        ["skills", "learning"],
        "I want to learn Rust this year to build a vector database.",
    ),
    ("rust_book", 26, "event", 4.5, ["learning"], "I started reading the Rust book on 2 February."),
    (
        "gym",
        30,
        "habit",
        5.5,
        ["health", "routine"],
        "I go to the gym on Monday, Wednesday and Friday evenings.",
    ),
    (
        "anika_bday",
        34,
        "event",
        6.0,
        ["people", "family"],
        "Anika's birthday is on 14 March and she loves board games.",
    ),
    (
        "conf",
        41,
        "event",
        6.5,
        ["work", "travel"],
        "I am speaking at PyCon India in Bangalore about data pipelines.",
    ),
    (
        "meetings",
        45,
        "preference",
        5.0,
        ["work", "routine"],
        "I hate meetings before 10am and keep mornings for deep work.",
    ),
    (
        "vector_db",
        52,
        "goal",
        8.0,
        ["skills", "projects"],
        "I am building a small vector database in Rust called Tern.",
    ),
    (
        "tern_bench",
        60,
        "event",
        6.0,
        ["projects"],
        "Tern answered 10k searches a second in my first benchmark.",
    ),
    (
        "dev",
        66,
        "fact",
        5.0,
        ["people", "projects"],
        "Dev Sharma reviews my Rust code on weekends.",
    ),
    (
        "job_new",
        75,
        "fact",
        9.0,
        ["work"],
        "I work at Helix AI as a machine learning engineer in Bangalore.",
    ),
    (
        "moved",
        78,
        "event",
        8.0,
        ["home", "travel"],
        "I moved to Bangalore in May for the new job at Helix AI.",
    ),
    ("lives_new", 80, "fact", 7.5, ["home"], "I live in Bangalore in Indiranagar now."),
    ("manager_new", 82, "fact", 6.5, ["work", "people"], "Arjun Mehta is my manager at Helix AI."),
    (
        "coffee_new",
        90,
        "preference",
        4.0,
        ["food"],
        "I switched to cold brew coffee since moving to Bangalore.",
    ),
    (
        "gym_new",
        95,
        "habit",
        5.0,
        ["health", "routine"],
        "I run in Cubbon Park on Saturday mornings instead of the gym.",
    ),
    (
        "rag",
        101,
        "goal",
        7.0,
        ["projects", "work"],
        "I want Tern to power the retrieval layer of our RAG system at Helix AI.",
    ),
    (
        "paper",
        110,
        "goal",
        6.0,
        ["learning"],
        "I plan to write a blog post on HNSW indexes after the Tern benchmark.",
    ),
    ("maya_keep", 116, "fact", 4.5, ["people"], "Maya Rao still mentors me once a month on calls."),
    (
        "anika_visit",
        122,
        "event",
        5.5,
        ["family", "travel"],
        "Anika visits Bangalore in August for a week.",
    ),
]

# (from, to, relation, weight)
_DEMO_LINKS: list[tuple[str, str, RelationType, float]] = [
    ("job_new", "job_old", RelationType.SUPERSEDES, 0.95),
    ("lives_new", "lives", RelationType.SUPERSEDES, 0.9),
    ("manager_new", "manager", RelationType.SUPERSEDES, 0.85),
    ("coffee_new", "coffee", RelationType.CONTRADICTS, 0.8),
    ("gym_new", "gym", RelationType.CONTRADICTS, 0.7),
    ("moved", "job_new", RelationType.CAUSED_BY, 0.9),
    ("moved", "lives_new", RelationType.LEADS_TO, 0.85),
    ("rust_book", "rust_goal", RelationType.SUPPORTS, 0.8),
    ("vector_db", "rust_goal", RelationType.SUPPORTS, 0.85),
    ("tern_bench", "vector_db", RelationType.PART_OF, 0.8),
    ("rag", "vector_db", RelationType.LEADS_TO, 0.75),
    ("paper", "tern_bench", RelationType.LEADS_TO, 0.6),
    ("meetings", "standup", RelationType.SIMILAR_TO, 0.55),
    ("maya_keep", "manager", RelationType.RELATED_TO, 0.6),
    ("anika_visit", "anika_bday", RelationType.SIMILAR_TO, 0.5),
]


def demo_memories(user_id: str = DEMO_USER_ID) -> list[Any]:
    """Return the demo memories as ``Memory`` objects (ids are stable)."""
    from hippocampai.models.memory import Memory, MemoryType

    start = datetime(2026, 1, 12, 9, 0, tzinfo=timezone.utc)
    memories = []
    for key, day, mtype, importance, tags, text in _DEMO_MEMORIES:
        when = start + timedelta(days=day, hours=(day * 7) % 11)
        memories.append(
            Memory(
                id=f"demo-{key}",
                text=text,
                user_id=user_id,
                type=MemoryType(mtype),
                importance=importance,
                tags=tags,
                created_at=when,
                updated_at=when,
                access_count=(day * 3) % 17,
            )
        )
    return memories


def add_demo_links(graph: KnowledgeGraph) -> int:
    """Add the hand-made memory-to-memory links. Returns how many were added."""
    added = 0
    for src, dst, relation, weight in _DEMO_LINKS:
        if graph.add_relationship(
            f"demo-{src}",
            f"demo-{dst}",
            relation,
            weight=weight,
            metadata={"edge_type": "memory_memory"},
        ):
            added += 1
    return added
