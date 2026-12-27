"""API routes for the interactive 3D memory knowledge graph.

* ``GET /graph3d`` serves the viewer page.
* ``GET /graph3d/vendor/3d-force-graph.min.js`` serves the bundled 3D library,
  so the page needs no internet access.
* ``GET /api/graph/view`` returns one user's graph view as JSON.
"""

import logging
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse

from hippocampai.api.deps import get_memory_client
from hippocampai.client import MemoryClient
from hippocampai.graph.indexing import build_graph_from_memories
from hippocampai.graph.view import (
    LIBRARY_PATH,
    LIBRARY_ROUTE,
    NODE_KINDS,
    build_graph_view,
    render_graph_page,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["graph"])

MAX_VIEW_NODES = 5000
MAX_VIEW_MEMORIES = 5000


def _check_caller_may_read(request: Request, user_id: str) -> None:
    """When an auth middleware set the caller's user, only allow their own graph."""
    caller = getattr(request.state, "user_id", None)
    if caller is None or getattr(request.state, "is_local_mode", False):
        return
    if getattr(request.state, "tier", None) == "admin":
        return
    if caller != user_id:
        raise HTTPException(status_code=403, detail="You can only view your own memory graph.")


@router.get("/api/graph/view")
def get_graph_view(
    request: Request,
    user_id: str = Query(..., min_length=1, description="Whose memories to show"),
    max_nodes: int = Query(1500, ge=1, le=MAX_VIEW_NODES),
    memory_limit: int = Query(1000, ge=1, le=MAX_VIEW_MEMORIES),
    kinds: Optional[str] = Query(
        None, description="Comma-separated node kinds to keep besides memories: entity,fact,topic"
    ),
    rebuild: bool = Query(
        False,
        description=(
            "Rebuild the graph from the user's stored memories instead of the live graph. "
            "Also happens automatically when the live graph has none of this user's memories."
        ),
    ),
    client: MemoryClient = Depends(get_memory_client),
) -> dict[str, Any]:
    """Return the user's memories, entities, facts and topics as a 3D graph view."""
    _check_caller_may_read(request, user_id)

    include_kinds = None
    if kinds:
        include_kinds = [k.strip() for k in kinds.split(",") if k.strip()]
        unknown = sorted(set(include_kinds) - set(NODE_KINDS))
        if unknown:
            raise HTTPException(status_code=400, detail=f"Unknown node kinds: {', '.join(unknown)}")

    try:
        memories = client.get_memories(user_id=user_id, limit=memory_limit)
    except Exception as exc:
        logger.error(f"Could not load memories for graph view: {exc}")
        raise HTTPException(status_code=503, detail="Could not load memories from storage.")

    graph = client.graph
    source = "live"
    if rebuild or not graph._user_graphs.get(user_id):
        # Fresh pattern-based extractors: no LLM calls per memory, and the
        # client's own entity store is left untouched.
        graph = build_graph_from_memories(memories)
        source = "rebuilt"

    view = build_graph_view(
        graph,
        user_id=user_id,
        memories=memories,
        max_nodes=max_nodes,
        include_kinds=include_kinds,
        only_given_memories=True,
    )
    view["source"] = source
    return view


@router.get("/graph3d", response_class=HTMLResponse, include_in_schema=False)
def graph3d_page() -> HTMLResponse:
    """The interactive 3D memory graph viewer."""
    return HTMLResponse(render_graph_page(None, library_src=LIBRARY_ROUTE))


@router.get(LIBRARY_ROUTE, include_in_schema=False)
def graph3d_library() -> FileResponse:
    """The bundled 3d-force-graph library (MIT), served locally."""
    return FileResponse(
        LIBRARY_PATH,
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=604800"},
    )
