import numpy as np

from bench.brainvault_longmem import measure, retrieve


class Encoder:
    def encode(self, texts, **kwargs):
        assert texts[0] == "vault"
        return np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [-1.0, 0.0], [0.0, -1.0]])


def test_fusion_keeps_exact_and_semantic_hits():
    rows = [
        {"id": i, "text": s} for i, s in enumerate(["vault", "encrypted archive", "blue", "yellow"])
    ]
    assert retrieve(rows, "vault", "bm25") == [0]
    result = retrieve(rows, "vault", "hybrid", Encoder())
    assert result[0] == 0 and 1 in result and len(set(result)) == 3


def test_exclusion_and_empty_baseline():
    case = {
        "question_id": "q",
        "question": "vault",
        "haystack_sessions": [[{"content": "vault", "has_answer": True}]],
    }
    report = measure([case, dict(case, question_id="q_abs")], "none")
    assert report["questions"] == report["excluded"] == 1
    assert report["hits_at_3"] == 0
