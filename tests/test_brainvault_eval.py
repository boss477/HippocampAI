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
