"""Build a user-scoped view of the knowledge graph for the 3D graph viewer.

The viewer (``static/graph3d.html``) draws whatever :func:`build_graph_view`
returns: one JSON document with ``nodes``, ``links`` and ``stats``.

What a view contains, for one user:

* the user's memory nodes (ranked by importance, then recency, when capped);
* every entity, fact and topic node those memories link to;
* memory-to-memory edges between the user's own memories (``similar_to``,
  ``contradicts``, ``supersedes`` ...);
* edges between two non-memory nodes (entity-entity, fact-entity) only when
  the same memory of this user links to both ends, so nothing in the view is
  derived from another user's memories.

Entity, fact and topic nodes are shared between users in the underlying graph,
so the view never copies their global attributes that could reveal another
user's data (``context`` on entity edges, ``source`` on facts, global mention
counts). Mention counts are recomputed from this user's memories.
"""

from __future__ import annotations

import json
import logging
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable, Optional

import networkx as nx

if TYPE_CHECKING:  # pragma: no cover - typing only
    from hippocampai.graph.knowledge_graph import KnowledgeGraph
    from hippocampai.models.memory import Memory

logger = logging.getLogger(__name__)

VIEW_FORMAT_VERSION = 1
NODE_KINDS = ("memory", "entity", "fact", "topic")
STATIC_DIR = Path(__file__).parent / "static"
TEMPLATE_PATH = STATIC_DIR / "graph3d.html"
LIBRARY_PATH = STATIC_DIR / "3d-force-graph.min.js"
LIBRARY_ROUTE = "/graph3d/vendor/3d-force-graph.min.js"

_LABEL_LIMIT = 80


def _shorten(text: str, limit: int = _LABEL_LIMIT) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "\u2026"


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return str(value)


def _node_kind(attrs: dict[str, Any]) -> str:
    kind = attrs.get("node_type")
    if kind in NODE_KINDS:
        return str(kind)
    # Memory nodes added outside the client (add_memory without node_type)
    # still carry the owning user's id.
    if attrs.get("user_id") is not None:
        return "memory"
    return "entity"


def _timestamp(value: Any) -> float:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return 0.0
    else:
        return 0.0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _memory_sort_key(node_id: str, attrs: dict[str, Any], memory: Optional["Memory"]) -> tuple:
    """Most important first, then newest first, then by id for stable output."""
    importance = float(getattr(memory, "importance", attrs.get("importance", 5.0)) or 0.0)
    created = getattr(memory, "created_at", None) or attrs.get("created_at")
    return (-importance, -_timestamp(created), node_id)


def _communities(view_graph: nx.Graph) -> dict[str, int]:
    """Group nodes into communities, largest community first (index 0)."""
    if view_graph.number_of_nodes() == 0:
        return {}
    groups: list[set[str]]
    try:
        groups = [
            set(c) for c in nx.community.louvain_communities(view_graph, weight="weight", seed=7)
        ]
    except Exception:  # older networkx, or a degenerate graph
        groups = [set(c) for c in nx.connected_components(view_graph)]
    groups.sort(key=lambda c: (-len(c), min(c)))
    return {node: index for index, group in enumerate(groups) for node in group}


def build_graph_view(
    graph: "KnowledgeGraph",
    user_id: Optional[str] = None,
    memories: Optional[Iterable["Memory"]] = None,
    max_nodes: int = 1500,
    include_kinds: Optional[Iterable[str]] = None,
    only_given_memories: bool = False,
) -> dict[str, Any]:
    """Return a JSON-ready view of ``graph`` for the 3D viewer.

    Args:
        graph: The knowledge graph (``MemoryClient.graph`` or a loaded one).
        user_id: Only this user's memories and what they link to. ``None``
            means every memory node in the graph.
        memories: Optional ``Memory`` objects, used for text, importance,
            tags and dates. Memories missing from the graph are left out.
        max_nodes: Cap on the number of nodes. Memories are kept by
            importance then recency; their neighbours are added until the cap.
        include_kinds: Node kinds to keep besides memories
            (``entity``, ``fact``, ``topic``). Default: all.
        only_given_memories: Show only memories that are in ``memories``.
            Use it when ``memories`` comes from storage, so a memory deleted
            from storage but still in the in-memory graph is never shown.

    Returns:
        ``{"version", "generated_at", "user_id", "nodes", "links", "stats"}``.
    """
    G = graph.graph
    max_nodes = max(1, int(max_nodes))
    kinds = set(include_kinds) if include_kinds is not None else set(NODE_KINDS)
    kinds.add("memory")

    by_id: dict[str, "Memory"] = {}
    for memory in memories or []:
        if user_id is None or memory.user_id == user_id:
            by_id[memory.id] = memory

    if user_id is not None:
        # Check the owner on the node itself too, so a stale or reused index
        # entry can never pull in another user's memory.
        candidate_ids = {
            n
            for n in graph._user_graphs.get(user_id, set())
            if n in G and G.nodes[n].get("user_id", user_id) == user_id
        }
    else:
        candidate_ids = {n for n, a in G.nodes(data=True) if _node_kind(a) == "memory"}
    if only_given_memories:
        candidate_ids &= set(by_id)
    memory_ids = sorted(
        candidate_ids,
        key=lambda n: _memory_sort_key(n, G.nodes[n], by_id.get(n)),
    )

    included: list[str] = []
    included_set: set[str] = set()
    owners: dict[str, set[str]] = defaultdict(set)  # non-memory node -> user memories touching it
    truncated = False

    def _add(node: str) -> bool:
        if node in included_set:
            return True
        if len(included) >= max_nodes:
            return False
        included.append(node)
        included_set.add(node)
        return True

    # Pass 1: memories, so a cap never drops a memory in favour of a neighbour.
    for mid in memory_ids:
        if not _add(mid):
            truncated = True
            break
    kept_memories = [m for m in memory_ids if m in included_set]

    # Pass 2: what those memories link to, most important memory first.
    for mid in kept_memories:
        for neighbour in list(G.successors(mid)) + list(G.predecessors(mid)):
            kind = _node_kind(G.nodes[neighbour])
            if kind == "memory" or kind not in kinds:
                continue
            owners[neighbour].add(mid)
            if not _add(neighbour):
                truncated = True
    # Owners only count for nodes that made it in.
    owners = defaultdict(set, {n: s for n, s in owners.items() if n in included_set})

    # Edges.
    links: list[dict[str, Any]] = []
    for u, v, attrs in G.edges(data=True):
        if u not in included_set or v not in included_set:
            continue
        ku, kv = _node_kind(G.nodes[u]), _node_kind(G.nodes[v])
        if ku != "memory" and kv != "memory" and not (owners[u] & owners[v]):
            continue  # derived from no memory of this user
        links.append(
            {
                "source": u,
                "target": v,
                "relation": str(attrs.get("relation", "related_to")),
                "edge_type": str(attrs.get("edge_type", f"{ku}_{kv}")),
                "weight": round(float(attrs.get("weight", 1.0) or 0.0), 3),
            }
        )

    view_graph = nx.Graph()
    view_graph.add_nodes_from(included)
    for link in links:
        view_graph.add_edge(link["source"], link["target"], weight=max(link["weight"], 0.05))
    community = _communities(view_graph)
    degree = dict(view_graph.degree())

    nodes: list[dict[str, Any]] = []
    for node_id in included:
        attrs = G.nodes[node_id]
        kind = _node_kind(attrs)
        node: dict[str, Any] = {
            "id": node_id,
            "kind": kind,
            "degree": degree.get(node_id, 0),
            "community": community.get(node_id, 0),
        }
        if kind == "memory":
            memory = by_id.get(node_id)
            text = getattr(memory, "text", None)
            memory_type = getattr(getattr(memory, "type", None), "value", None) or attrs.get("type")
            importance = float(getattr(memory, "importance", attrs.get("importance", 5.0)) or 0.0)
            node.update(
                {
                    "label": _shorten(text) if text else f"{memory_type or 'memory'} memory",
                    "text": text,
                    "memory_type": memory_type,
                    "importance": round(importance, 2),
                    "confidence": getattr(memory, "confidence", None),
                    "tags": list(getattr(memory, "tags", None) or []),
                    "created_at": _iso(getattr(memory, "created_at", None))
                    or attrs.get("created_at"),
                    "access_count": getattr(memory, "access_count", None),
                    "val": round(1.5 + importance / 2.5, 2),
                }
            )
        else:
            mentions = len(owners.get(node_id, ()))
            node["mentions"] = mentions
            node["val"] = round(1.0 + 1.6 * math.log1p(mentions), 2)
            if kind == "entity":
                name = attrs.get("canonical_name") or attrs.get("text") or node_id
                node.update(
                    {
                        "label": _shorten(name),
                        "entity_type": attrs.get("entity_type"),
                        "confidence": attrs.get("confidence"),
                    }
                )
            elif kind == "fact":
                text = attrs.get("fact_text") or node_id
                node.update(
                    {
                        "label": _shorten(text),
                        "text": text,
                        "category": attrs.get("category"),
                        "confidence": attrs.get("confidence"),
                        "temporal": attrs.get("temporal"),
                    }
                )
            else:  # topic
                node["label"] = _shorten(attrs.get("topic") or node_id)
        nodes.append(node)

    kind_counts = Counter(n["kind"] for n in nodes)
    relation_counts = Counter(link["relation"] for link in links)
    top_entities = sorted(
        (n for n in nodes if n["kind"] == "entity"),
        key=lambda n: (-n.get("mentions", 0), n["label"]),
    )[:10]
    dates = sorted(
        (n["created_at"] for n in nodes if n["kind"] == "memory" and n.get("created_at")),
        key=_timestamp,
    )

    return {
        "version": VIEW_FORMAT_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "user_id": user_id,
        "nodes": nodes,
        "links": links,
        "stats": {
            "nodes": len(nodes),
            "links": len(links),
            "by_kind": {k: kind_counts.get(k, 0) for k in NODE_KINDS},
            "by_relation": dict(sorted(relation_counts.items())),
            "communities": len(set(community.values())),
            "contradictions": relation_counts.get("contradicts", 0),
            "top_entities": [
                {"id": n["id"], "label": n["label"], "mentions": n.get("mentions", 0)}
                for n in top_entities
            ],
            "first_memory_at": dates[0] if dates else None,
            "last_memory_at": dates[-1] if dates else None,
            "memories_in_graph": len(memory_ids),
            "truncated": truncated,
        },
    }


def _json_for_script(data: Any) -> str:
    """JSON that is safe inside an inline ``<script>`` element."""
    return (
        json.dumps(data, ensure_ascii=False, default=str)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_graph_page(
    view: Optional[dict[str, Any]] = None,
    *,
    inline_library: bool = False,
    library_src: str = LIBRARY_ROUTE,
    title: str = "HippocampAI memory graph",
) -> str:
    """Return the 3D viewer page as HTML.

    Args:
        view: A view from :func:`build_graph_view` to embed. ``None`` makes
            the page load its data from the API (``/api/graph/view``) or from a
            JSON file the user picks.
        inline_library: Put the 3D library inside the page, so the file works
            offline on its own (about 1.7 MB bigger).
        library_src: Where the page loads the library from when not inlined.
        title: The page title.
    """
    page = TEMPLATE_PATH.read_text(encoding="utf-8")
    # Fill the small placeholders first, so text inside the library or the
    # data can never be mistaken for one.
    page = page.replace("__PAGE_TITLE__", _escape_html(title))
    if inline_library:
        library = LIBRARY_PATH.read_text(encoding="utf-8").replace("</script", "<\\/script")
        library_tag = f"<script>{library}</script>"
    else:
        library_tag = f'<script src="{_escape_attr(library_src)}"></script>'
    data = _json_for_script(view) if view else "null"
    head, sep, tail = page.partition("/*__GRAPH_DATA__*/null")
    page = head + data + tail if sep else page
    head, sep, tail = page.partition("<!--FORCE_GRAPH_LIBRARY-->")
    return head + library_tag + tail if sep else page


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _escape_attr(text: str) -> str:
    return _escape_html(text).replace("'", "&#39;")
