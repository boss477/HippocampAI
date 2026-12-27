"""Evaluate labeled turn retrieval on LongMemEval Oracle, without an LLM."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from demo_brainvault import local_recall


def retrieve(rows, query, mode):
    if mode == "none":
        return []
    return [h["memory"]["id"] for h in local_recall(rows,query)]


def measure(cases, mode):
    hits = count = tokens = elapsed = skipped = 0
    for case in cases:
        turns = [t for session in case["haystack_sessions"] for t in session]
        relevant = {i for i,t in enumerate(turns) if t.get("has_answer")}
        if not relevant or case["question_id"].endswith("_abs"):
            skipped += 1
            continue
        rows = [{"id":i,"text":t["content"]} for i,t in enumerate(turns)]
        start = time.perf_counter()
        ids = retrieve(rows,case["question"],mode)
        elapsed += time.perf_counter()-start
        hits += bool(relevant.intersection(ids))
        count += 1
        tokens += sum(len(rows[i]["text"].split()) for i in ids)
    if not count:
        raise ValueError("No eligible questions with labeled evidence")
    return {"mode":mode,"questions":count,"excluded":skipped,"hits_at_3":hits,
            "mean_ms":round(elapsed*1000/count,3),"mean_context_words":round(tokens/count,1)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset",type=Path)
    args = parser.parse_args()
    cases = json.loads(args.dataset.read_text("utf8"))
    for mode in ["none","demo"]:
        print(json.dumps(measure(cases,mode)))
