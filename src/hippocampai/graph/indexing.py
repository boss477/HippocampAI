"""Index memories into a :class:`KnowledgeGraph`.

This is the single place that turns one stored memory into graph nodes and
edges: the memory itself, the entities and facts extracted from its text, the
relationships between those entities, and its tags as topics.

``MemoryClient`` calls :func:`index_memory` after every ``remember()``. The 3D
graph view and its CLI call it too, to rebuild a graph straight from a list of
memories (for example after a restart, when nothing was persisted).
"""

from __future__ import annotations

import hashlib
import logging
from typing import TYPE_CHECKING, Any, Iterable, Optional

from hippocampai.graph.knowledge_graph import KnowledgeGraph

if TYPE_CHECKING:  # pragma: no cover - typing only
    from hippocampai.models.memory import Memory

logger = logging.getLogger(__name__)


def stable_fact_id(fact_text: str) -> str:
    """Return an ID for a fact that is the same in every process.

    Python's built-in ``hash()`` of a string is salted per process, so IDs made
    with it change on every restart and a persisted graph stops deduplicating
    facts. A short SHA-1 digest of the normalised text does not.
    """
    normalised = " ".join(fact_text.lower().split())
    digest = hashlib.sha1(normalised.encode("utf-8"), usedforsecurity=False).hexdigest()
    return f"fact_{digest[:12]}"


def index_memory(
    graph: KnowledgeGraph,
    memory: "Memory",
    entity_recognizer: Any,
    fact_extractor: Any,
) -> dict[str, int]:
    """Add one memory, and what can be extracted from it, to ``graph``.

    Args:
        graph: The knowledge graph to update in place.
        memory: The stored memory.
        entity_recognizer: An ``EntityRecognizer`` (or anything with the same
            ``extract_entities`` / ``extract_relationships`` methods).
        fact_extractor: A ``FactExtractionPipeline`` (or anything with
            ``extract_facts``).

    Returns:
        Counts of what was added: ``entities``, ``relationships``, ``facts``,
        ``topics``.
    """
    created_at = getattr(memory, "created_at", None)
    metadata = {
        "node_type": "memory",
        "type": getattr(memory.type, "value", str(memory.type)),
        "created_at": created_at.isoformat() if created_at else None,
    }
    graph.add_memory(memory.id, memory.user_id, metadata)

    entities = entity_recognizer.extract_entities(memory.text)
    for entity in entities:
        graph.add_entity(entity)
        graph.link_memory_to_entity(memory.id, entity.entity_id, confidence=entity.confidence)

    relationships = entity_recognizer.extract_relationships(memory.text, entities)
    linked_relationships = 0
    for rel in relationships:
        if graph.link_entities(rel):
            linked_relationships += 1

    facts = fact_extractor.extract_facts(memory.text, memory.id)
    for fact in facts:
        fact_id = stable_fact_id(fact.fact)
        graph.add_fact(fact, fact_id=fact_id)
        graph.link_memory_to_fact(memory.id, fact_id, confidence=fact.confidence)
        for entity_name in getattr(fact, "entities", None) or []:
            for entity in entities:
                if entity.text.lower() == str(entity_name).lower():
                    graph.link_fact_to_entity(fact_id, entity.entity_id, confidence=fact.confidence)
                    break

    tags = list(getattr(memory, "tags", None) or [])
    for tag in tags:
        graph.link_memory_to_topic(memory.id, tag)

    return {
        "entities": len(entities),
        "relationships": linked_relationships,
        "facts": len(facts),
        "topics": len(tags),
    }


def build_graph_from_memories(
    memories: Iterable["Memory"],
    entity_recognizer: Optional[Any] = None,
    fact_extractor: Optional[Any] = None,
    graph: Optional[KnowledgeGraph] = None,
) -> KnowledgeGraph:
    """Build (or extend) a knowledge graph from memories.

    Uses the pattern-based recognizers when none are given, so it works with no
    LLM and no vector database.
    """
    if entity_recognizer is None:
        from hippocampai.pipeline.entity_recognition import EntityRecognizer

        entity_recognizer = EntityRecognizer()
    if fact_extractor is None:
        from hippocampai.pipeline.fact_extraction import FactExtractionPipeline

        fact_extractor = FactExtractionPipeline()

    graph = graph if graph is not None else KnowledgeGraph()
    for memory in memories:
        try:
            index_memory(graph, memory, entity_recognizer, fact_extractor)
        except Exception as exc:  # one bad memory must not stop the rest
            logger.warning(f"Could not index memory {getattr(memory, 'id', '?')}: {exc}")
    return graph
