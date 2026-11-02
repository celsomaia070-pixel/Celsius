from copy import deepcopy

import pytest

from evals.ml330_evidence_cases import controls, corpus, oracle_predictions
from evals.rag_evidence import evaluate_predictions


def test_all_required_passages_are_needed_even_in_the_same_document():
    payload, scenarios = controls()
    report = evaluate_predictions(payload, scenarios["partial_passages"])
    row = next(r for r in report["cases"] if r["case_id"] == "cal-refund")
    assert row["required_passages"] == 2 and row["covered_passages"] == 1
    assert not row["fully_covered_answer"]
    assert row["answer_not_fully_covered"]
    assert report["splits"]["calibration"]["answers_not_fully_covered"] >= 1
    assert report["splits"]["test"]["fully_covered_answer_recall"] == 0


def test_synthetic_oracle_pass_is_not_independent_or_answer_truth_approval():
    payload = corpus()
    report = evaluate_predictions(payload, oracle_predictions(payload))
    assert all(s["numeric_gate_pass"] for s in report["splits"].values())
    assert not report["quality_gate_approved"]
    assert not report["semantic_entailment_verified"]
    assert not report["answer_text_evaluated"]
    assert report["splits"]["test"]["negative_categories"] == {
        "missing_fact": {"cases": 1, "abstentions": 1, "false_answers": 0},
        "no_source": {"cases": 1, "abstentions": 1, "false_answers": 0},
    }


def test_negative_category_reports_false_answers_separately():
    payload = corpus()
    predictions = oracle_predictions(payload)
    row = next(item for item in predictions if item["case_id"] == "test-missing")
    row["decision"] = "answer"
    report = evaluate_predictions(payload, predictions)
    assert report["splits"]["test"]["negative_categories"]["missing_fact"] == {
        "cases": 1,
        "abstentions": 0,
        "false_answers": 1,
    }
    assert report["splits"]["test"]["negative_categories"]["no_source"]["abstentions"] == 1


@pytest.mark.parametrize(
    "scenario,count_field",
    [
        ("foreign_citation", "foreign_citations"),
        ("forged_quote", "invalid_quotes"),
    ],
)
def test_fabricated_and_foreign_citations_rejected(scenario, count_field):
    payload, scenarios = controls()
    report = evaluate_predictions(payload, scenarios[scenario])
    assert report["cases"][0][count_field] == 1
    assert not report["cases"][0]["fully_covered_answer"]
    assert not report["splits"]["calibration"]["numeric_gate_pass"]


def test_reject_all_and_topic_only_both_fail_for_different_reasons():
    payload, scenarios = controls()
    for split in ("calibration", "test"):
        empty = evaluate_predictions(payload, scenarios["reject_all"])["splits"][split]
        topic = evaluate_predictions(payload, scenarios["topic_only_always_answer"])["splits"][
            split
        ]
        assert empty["false_answers_without_source"] == 0
        assert empty["fully_covered_answer_recall"] == 0
        assert empty["false_abstentions"] == empty["answerable"]
        assert empty["false_abstention_rate"] == 1
        assert empty["answers_not_fully_covered"] == 0
        assert empty["negative_abstentions"] == empty["unanswerable"]
        assert topic["false_answer_rate"] == 1
        assert not empty["numeric_gate_pass"] and not topic["numeric_gate_pass"]


@pytest.mark.parametrize("defect", ["missing", "duplicate", "unknown", "decision", "abstain_cites"])
def test_incomplete_or_ambiguous_predictions_rejected(defect):
    payload = corpus()
    predictions = oracle_predictions(payload)
    if defect == "missing":
        predictions.pop()
    elif defect == "duplicate":
        predictions[1] = deepcopy(predictions[0])
    elif defect == "unknown":
        predictions[0]["case_id"] = "unknown"
    elif defect == "decision":
        predictions[0]["decision"] = "probably"
    else:
        predictions[0]["decision"] = "abstain"
    with pytest.raises(ValueError):
        evaluate_predictions(payload, predictions)


def test_receipt_does_not_export_passage_or_question_text():
    payload = corpus()
    report = evaluate_predictions(payload, oracle_predictions(payload))
    assert "quote" not in report["cases"][0]
    assert "question" not in report["cases"][0]


def test_unknown_citation_does_not_count_as_support():
    payload = corpus()
    predictions = oracle_predictions(payload)
    predictions[0]["citations"].append({"document_id": "missing", "quote": "Invented."})
    row = evaluate_predictions(payload, predictions)["cases"][0]
    assert row["unknown_sources"] == 1
    assert not row["fully_covered_answer"]


def test_file_evaluation_preserves_inputs_and_limits_output(tmp_path, monkeypatch):
    from core.json_persistence import atomic_write_json, read_json
    from scripts import evaluate_rag_evidence as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/evaluate_rag_evidence.py"))
    root = tmp_path / ".tmp/ml330"
    source, predictions, output = (
        root / "corpus.json",
        root / "predictions.json",
        root / "receipt.json",
    )
    payload = corpus()
    atomic_write_json(source, payload)
    atomic_write_json(predictions, oracle_predictions(payload))
    before = source.read_bytes(), predictions.read_bytes()
    result = cli.evaluate_files(source, predictions, output)
    assert read_json(output, {}) == result
    assert not result["quality_gate_approved"]
    with pytest.raises(ValueError, match="overwrite"):
        cli.evaluate_files(source, predictions, predictions)
    with pytest.raises(PermissionError):
        cli.evaluate_files(source, predictions, tmp_path / "outside.json")
    assert before == (source.read_bytes(), predictions.read_bytes())
