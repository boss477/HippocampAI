# 3D Memory Knowledge Graph

An interactive 3D view of everything HippocampAI knows about one user: their
memories, the people, places and things those memories mention, the facts
pulled out of them, and the topics (tags) that group them.

It runs fully offline. The 3D library ([3d-force-graph](https://github.com/vasturiano/3d-force-graph)
1.81.9, MIT) ships inside the package, so the page needs no CDN.

## Try it in 10 seconds

No Qdrant, Redis or LLM needed. This uses 25 fictional demo memories:

```bash
pip install -e .
hippocampai-graph3d --demo --open
```

That writes `memory-graph.html` (one file with the library and data inside)
and opens it in your browser. On Windows, if the command isn't on your PATH:

```bash
python -m hippocampai.graph.cli --demo --open
```

## Three ways to view a real user's graph

### 1. Live, from the API

```bash
pip install -e ".[saas]"   # once: the API server's dependencies
hippocampai-api            # serves on http://127.0.0.1:8000
```

Open <http://127.0.0.1:8000/graph3d?user_id=alice>, or open `/graph3d` and
type the user id.

* The page asks `GET /api/graph/view?user_id=alice` for the data.
* If the server's live graph has none of that user's memories (for example
  right after a restart), the route rebuilds the graph from their stored
  memories with the pattern-based extractors. Tick **Rebuild from stored
  memories** to force that.

### 2. A snapshot you can open anywhere

```bash
hippocampai-graph3d --api http://127.0.0.1:8000 --user alice -o alice-graph.html
```

### 3. From files, with no server running

```bash
# From a memories export (JSON list, {"memories": [...]}, or JSON Lines)
hippocampai-graph3d --memories alice-memories.jsonl --user alice -o alice.html

# From the knowledge graph the client auto-saves (graph_persistence_path),
# taking memory text and importance from an export
hippocampai-graph3d --graph-file data/knowledge_graph.json \
    --with-memories alice-memories.jsonl --user alice
```

Use `-o something.json` to write the raw view instead of a page. The viewer's
**Open file** button (or dropping the file on the page) loads it.

The HTML and JSON files contain memory text, the fact text and entity names
extracted from it, and each memory's tags. A `--graph-file` view made without `--with-memories`
leaves out the full memory text and each memory's own tag list, but still holds
those facts and names, and the topic nodes, which are named after tags.
Treat these files like the memories themselves.

A file that holds several users needs `--user ID`, or `--all-users` to put
everyone in one view on purpose. `.gz` exports and the JSONL files from
HippocampAI's own exporter both work.

## Using the viewer

| Control | What it does |
|---|---|
| Drag / scroll | Rotate and zoom. Right-drag pans. |
| Click a node | Flies to it, dims everything not connected, and shows its full text, importance, tags, dates and every connection. Click a connection to jump to it. |
| **Find** | Searches labels and memory text. Enter jumps to the first match. |
| **Show** / **Links** | Hide node kinds (memories, entities, facts, topics) or link types (`contradicts`, `supersedes`, `similar_to`, ...). |
| **Colour by** | Node kind, community (clusters found with Louvain), or memory type. |
| Timeline | Drag or press **Play** to replay how the memory grew, oldest first. Entities and topics appear with the first memory that mentions them. |
| **Save view** / **Screenshot** | Download the current view as JSON, or a PNG. |
| `F` / `Esc` | Fit everything in view / clear the selection. |

Red links are contradictions and purple links are newer memories that
supersede older ones; both have arrows.

## What a view contains

`build_graph_view()` returns this document. `GET /api/graph/view` returns the same
and adds `source` (`live` or `rebuilt`):

```json
{
  "version": 1,
  "user_id": "alice",
  "source": "live",
  "nodes": [
    {"id": "m1", "kind": "memory", "label": "I work at Google…", "text": "…",
     "memory_type": "fact", "importance": 8.0, "tags": ["work"],
     "created_at": "2026-03-01T00:00:00+00:00", "degree": 3, "community": 0, "val": 4.7},
    {"id": "entity_organization_google", "kind": "entity", "label": "Google",
     "entity_type": "organization", "mentions": 2, "degree": 2, "community": 0, "val": 2.8}
  ],
  "links": [
    {"source": "m1", "target": "entity_organization_google",
     "relation": "related_to", "edge_type": "memory_entity", "weight": 0.9}
  ],
  "stats": {"nodes": 2, "links": 1, "by_kind": {...}, "by_relation": {...},
            "communities": 1, "contradictions": 0, "top_entities": [...],
            "first_memory_at": "...", "last_memory_at": "...", "truncated": false}
}
```

Query parameters: `user_id` (required), `max_nodes` (default 1500, up to
5000), `memory_limit` (default 1000, up to 5000), `kinds` (for example
`entity,topic`), `rebuild`. The route only shows memories it just read from
storage, so a memory that was deleted never appears from the in-memory graph.

### Privacy between users

Entity, fact and topic nodes are shared by all users in the underlying graph.
A view for one user:

* includes only that user's memories and the nodes they link to;
* keeps an edge between two shared nodes (entity to entity, fact to entity)
  only when one of that user's own memories links to both ends;
* never copies attributes that can hold another user's text: entity-edge
  `context`, fact `source`, or global mention counts (`mentions` is
  recounted from this user's memories).

The route is registered in `hippocampai-api` (`hippocampai.api.app`), which has no
login, like the rest of that server: run it on a trusted machine. If you mount the
router behind HippocampAI's auth middleware, a non-admin API key can only read its
own user's graph.

## In Python

```python
from hippocampai.graph import build_graph_from_memories, build_graph_view, render_graph_page

view = build_graph_view(client.graph, user_id="alice", memories=client.get_memories("alice", limit=1000))
open("alice.html", "w", encoding="utf-8").write(render_graph_page(view, inline_library=True))
```

`build_graph_from_memories(memories)` builds a fresh graph with the same
indexing `remember()` uses (`hippocampai.graph.indexing.index_memory`).

## Notes

* The graph is only as rich as the extractors. With no LLM configured they are
  pattern-based, so some names are missed or typed wrongly (an organisation
  tagged as a person, for example). With an LLM provider set, `remember()`
  finds more.
* Fact ids are now a SHA-1 of the normalised fact text, so they stay the same
  across restarts. Graphs saved before this change keep their old fact ids;
  re-index (or use `--memories` / `rebuild`) to merge them.
* Large graphs: the default cap is 1500 nodes. Memories are kept by importance,
  then recency, and the stats say when the view was capped.
