"""``hippocampai-graph3d``: make a 3D memory graph page you can open offline.

Examples::

    # Try it with the built-in fictional memories
    hippocampai-graph3d --demo --open

    # Snapshot a user's graph from a running HippocampAI API
    hippocampai-graph3d --api http://127.0.0.1:8000 --user alice -o alice-graph.html

    # From the graph file the client auto-saves, with memory text from an export
    hippocampai-graph3d --graph-file data/knowledge_graph.json \
        --with-memories alice-memories.jsonl --user alice

    # Write the view as JSON instead (the viewer can open it with "Open file")
    hippocampai-graph3d --demo -o demo-graph.json

The HTML file holds the 3D library and the data, so it opens with no server and
no internet connection. It contains the memory text, so treat it like the
memories themselves.
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path
from typing import Any, Optional, Sequence


def _read_memories(path: Path, user_id: Optional[str]) -> list[Any]:
    """Read memories from a JSON list, a JSON object with "memories", or JSONL."""
    from hippocampai.models.memory import Memory

    if path.suffix.lower() == ".gz":
        import gzip

        with gzip.open(path, "rt", encoding="utf-8") as handle:
            raw = handle.read().strip()
    else:
        raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    records: list[Any]
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        # JSON Lines: one memory per line.
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    else:
        if isinstance(parsed, list):
            records = parsed
        elif isinstance(parsed, dict) and isinstance(parsed.get("memories"), list):
            records = parsed["memories"]
        else:
            records = [parsed]

    memories = []
    for record in records:
        # Skip anything that isn't a memory, such as the schema header line
        # that hippocampai's own JSONL exporter writes first.
        if not isinstance(record, dict) or not isinstance(record.get("text"), str):
            continue
        record = dict(record)
        record.pop("embedding", None)
        record.pop("vector", None)
        if user_id and not record.get("user_id"):
            record["user_id"] = user_id
        if "type" not in record:
            record["type"] = "fact"
        memories.append(Memory.model_validate(record))
    return memories


def _fetch_view(
    api: str, user_id: str, max_nodes: int, memory_limit: int, rebuild: bool
) -> dict[str, Any]:
    import httpx

    url = api.rstrip("/") + "/api/graph/view"
    params: dict[str, Any] = {
        "user_id": user_id,
        "max_nodes": max_nodes,
        "memory_limit": memory_limit,
    }
    if rebuild:
        params["rebuild"] = "true"
    response = httpx.get(url, params=params, timeout=60.0)
    response.raise_for_status()
    data: dict[str, Any] = response.json()
    return data


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hippocampai-graph3d",
        description="Make an interactive 3D page of a HippocampAI memory knowledge graph.",
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="use built-in fictional memories")
    source.add_argument(
        "--api", metavar="URL", help="a running HippocampAI API, e.g. http://127.0.0.1:8000"
    )
    source.add_argument(
        "--graph-file", type=Path, help="a saved knowledge graph (graph_persistence format)"
    )
    source.add_argument(
        "--memories", type=Path, help="memories as JSON or JSONL (rebuilds the graph)"
    )
    parser.add_argument(
        "--with-memories",
        type=Path,
        dest="text_from",
        help="with --graph-file: memories file to take text and importance from",
    )
    parser.add_argument("--user", help="whose memories to show (required with --api)")
    parser.add_argument(
        "-o",
        "--out",
        type=Path,
        default=Path("memory-graph.html"),
        help="output file; .html for the viewer, .json for the raw view",
    )
    parser.add_argument(
        "--all-users",
        action="store_true",
        help="with a multi-user file: put every user's memories in one view",
    )
    parser.add_argument("--max-nodes", type=int, default=1500, help="cap on nodes (default 1500)")
    parser.add_argument(
        "--memory-limit",
        type=int,
        default=5000,
        help="with --api: how many stored memories the server reads (default 5000, the most it allows)",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="with --api: rebuild from stored memories on the server",
    )
    parser.add_argument("--open", action="store_true", help="open the page in your browser")
    return parser


def _pick_user(args: argparse.Namespace, users: set[str]) -> Optional[str]:
    """Whose view to build. Never mixes users unless --all-users says so."""
    if args.user:
        return str(args.user)
    if len(users) <= 1:
        return next(iter(users), None)
    if args.all_users:
        return None
    raise SystemExit(
        f"This file holds memories of {len(users)} users. Pass --user ID to pick one, "
        "or --all-users to show them all in one view."
    )


def make_view(args: argparse.Namespace) -> dict[str, Any]:
    from hippocampai.graph.indexing import build_graph_from_memories
    from hippocampai.graph.view import build_graph_view

    if args.api:
        if not args.user:
            raise SystemExit("--api needs --user")
        return _fetch_view(args.api, args.user, args.max_nodes, args.memory_limit, args.rebuild)

    if args.demo:
        from hippocampai.graph.demo_data import DEMO_USER_ID, add_demo_links, demo_memories

        user_id = args.user or DEMO_USER_ID
        memories = demo_memories(user_id)
        graph = build_graph_from_memories(memories)
        add_demo_links(graph)
        return build_graph_view(graph, user_id=user_id, memories=memories, max_nodes=args.max_nodes)

    if args.memories:
        memories = _read_memories(args.memories, args.user)
        user_id = _pick_user(args, {m.user_id for m in memories})
        graph = build_graph_from_memories(
            m for m in memories if user_id is None or m.user_id == user_id
        )
        return build_graph_view(graph, user_id=user_id, memories=memories, max_nodes=args.max_nodes)

    from hippocampai.graph.graph_persistence import load

    graph = load(str(args.graph_file))
    memories = _read_memories(args.text_from, args.user) if args.text_from else []
    user_id = _pick_user(args, {u for u, ids in graph._user_graphs.items() if ids})
    return build_graph_view(graph, user_id=user_id, memories=memories, max_nodes=args.max_nodes)


def main(argv: Optional[Sequence[str]] = None) -> int:
    from hippocampai.graph.view import render_graph_page

    args = build_parser().parse_args(argv)
    view = make_view(args)
    out: Path = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == ".json":
        out.write_text(
            json.dumps(view, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
    else:
        title = f"Memory graph · {view.get('user_id')}" if view.get("user_id") else "Memory graph"
        out.write_text(render_graph_page(view, inline_library=True, title=title), encoding="utf-8")
    stats = view.get("stats", {})
    by_kind = stats.get("by_kind", {})
    print(
        f"Wrote {out} · {stats.get('nodes', 0)} nodes, {stats.get('links', 0)} links "
        f"({by_kind.get('memory', 0)} memories, {by_kind.get('entity', 0)} entities, "
        f"{by_kind.get('fact', 0)} facts, {by_kind.get('topic', 0)} topics, "
        f"{stats.get('communities', 0)} clusters)"
    )
    if args.open and out.suffix.lower() != ".json":
        webbrowser.open(out.resolve().as_uri())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
