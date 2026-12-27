from bench.brainvault_recall_eval import CASES, evaluate


def test_evaluation_reports_each_case_and_does_not_hide_failures():
    report = evaluate()
    assert report["cases"] == len(CASES)
    assert len(report["results"]) == len(CASES)
    assert report["passed"] == sum(result["passed"] for result in report["results"])
    assert any(case["expected"] is None for case in report["results"])


def test_unrelated_query_does_not_match_only_common_words():
    report = evaluate()
    unknown = next(case for case in report["results"] if case["expected"] is None)
    assert unknown["retrieved"] == []


def test_candidate_selection_against_keyword_gate():
    from brainvault import classify_turn, should_store_memory

    cases = [
        ("I prefer offline inference", "store"),
        ("What AI model", "skip"),
        ("My USB password is private", "review"),
        ("It rained today", "skip"),
        ("We switched to SQLite", "store"),
        ("A project idea", "review"),
    ]
    assert all(classify_turn(text) == label for text, label in cases)
    assert any(should_store_memory(text) != (label == "store") for text, label in cases)
