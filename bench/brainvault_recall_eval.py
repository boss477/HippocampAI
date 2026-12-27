"""Small, offline retrieval regression check for the BrainVault demo.

This evaluates the demo's lexical retrieval, not the full HippocampAI engine.
"""

from __future__ import annotations

import json

from demo_brainvault import local_recall

MEMORIES = [
    {"id": "usb", "text": "BrainVault stores encrypted backups on a USB drive.", "importance": 8},
    {
        "id": "search",
        "text": "Qdrant stores vectors for semantic memory retrieval.",
        "importance": 8,
    },
    {"id": "chat", "text": "Redis stores recent chat turns for the assistant.", "importance": 7},
    {
        "id": "offline",
        "text": "Ollama runs the language model locally without internet.",
        "importance": 7,
    },
]

CASES = [
    {"query": "Where are encrypted backups stored?", "expected": "usb"},
    {"query": "Which database stores vectors?", "expected": "search"},
    {"query": "Where are recent chat turns stored?", "expected": "chat"},
    {"query": "Which model runs locally?", "expected": "offline"},
    {"query": "What is the user's favorite pizza?", "expected": None},
]


def evaluate() -> dict:
    results = []
    for case in CASES:
        hits = local_recall(MEMORIES, case["query"], top_k=3)
        ids = [hit["memory"]["id"] for hit in hits]
        expected = case["expected"]
        passed = (expected in ids) if expected is not None else not ids
        results.append({**case, "retrieved": ids, "passed": passed})
    return {
        "scope": "offline lexical demo only; synthetic examples, not LongMemEval",
        "cases": len(results),
        "passed": sum(result["passed"] for result in results),
        "results": results,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
