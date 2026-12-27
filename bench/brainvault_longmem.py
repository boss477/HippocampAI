"""Evaluate labeled turn retrieval on LongMemEval Oracle, without an LLM."""

from __future__ import annotations

import argparse
import json
import runpy
import time
from pathlib import Path

from demo_brainvault import _tokenize, local_recall

# Load the repository implementation without initializing optional model providers.
BM25 = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "src/hippocampai/retrieval/bm25.py")
)["BM25Retriever"]


fuse = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "src/hippocampai/retrieval/rrf.py")
)["reciprocal_rank_fusion"]


def retrieve(rows, query, mode, encoder=None):
    if mode == "none":
        return []
    if mode in ("bm25", "hybrid"):
        index = BM25([row["text"] for row in rows], tokenizer=lambda x: sorted(_tokenize(x)))
        sparse = [(i, s) for i, s in index.search(query, 60) if s > 0]
        if mode == "bm25":
            return [i for i, _ in sparse[:3]]
        if encoder is None:
            raise ValueError("Hybrid mode needs a sentence encoder")
        vectors = encoder.encode(
            [query] + [row["text"] for row in rows],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        scores = vectors[1:] @ vectors[0]
        dense = sorted(enumerate(scores), key=lambda pair: -pair[1])
        return [i for i, _ in fuse([sparse, dense])[:3]]
    return [h["memory"]["id"] for h in local_recall(rows, query)]


def measure(cases, mode, encoder=None):
    hits = count = tokens = elapsed = skipped = 0
    for case in cases:
        turns = [t for session in case["haystack_sessions"] for t in session]
        relevant = {i for i, t in enumerate(turns) if t.get("has_answer")}
        if not relevant or case["question_id"].endswith("_abs"):
            skipped += 1
            continue
        rows = [{"id": i, "text": t["content"]} for i, t in enumerate(turns)]
        start = time.perf_counter()
        ids = retrieve(rows, case["question"], mode, encoder)
        elapsed += time.perf_counter() - start
        hits += bool(relevant.intersection(ids))
        count += 1
        tokens += sum(len(rows[i]["text"].split()) for i in ids)
    if not count:
        raise ValueError("No eligible questions with labeled evidence")
    return {
        "mode": mode,
        "questions": count,
        "excluded": skipped,
        "hits_at_3": hits,
        "mean_ms": round(elapsed * 1000 / count, 3),
        "mean_context_words": round(tokens / count, 1),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument(
        "--encoder", help="Local sentence-transformers directory for hybrid retrieval"
    )
    parser.add_argument("--limit", type=int, help="Evaluate the first N questions")
    args = parser.parse_args()
    cases = json.loads(args.dataset.read_text("utf8"))
    cases = cases[: args.limit]
    for mode in ["none", "demo", "bm25"]:
        print(json.dumps(measure(cases, mode)))
    if args.encoder:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(str(Path(args.encoder).resolve()))
        print(json.dumps(measure(cases, "hybrid", model)))
