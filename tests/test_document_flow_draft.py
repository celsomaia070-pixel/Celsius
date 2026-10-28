import numpy as np

from scripts.evaluate_document_flow_draft import run


def test_draft_flow_keeps_accounts_separate_and_reports_cost_of_abstaining(tmp_path):
    class Encoder:
        def encode(self, values, **kwargs):
            return np.asarray([[1, 0] for _ in values], dtype=np.float32)

    result = run(tmp_path, encoder_factory=Encoder, available_ram=8 * 1024**3)
    assert result["status"] == "draft_measured"
    assert result["indexed_documents"] == 8
    assert len(result["cases"]) == 8
    assert result["foreign_sources_delivered"] == 0
    assert all("foreign" not in row["retrieved_sources"] for row in result["cases"])
    assert result["false_abstentions"] == 5
    assert result["splits"]["calibration"]["answerable_cases"] == 2
    assert result["splits"]["test"]["answerable_cases"] == 3
    assert not result["quality_gate_approved"]
    assert not result["all_abstain_is_accepted"]


def test_draft_flow_skips_without_sufficient_memory(tmp_path):
    result = run(tmp_path, encoder_factory=lambda: None, available_ram=0)
    assert result["status"] == "skipped_low_or_unknown_free_ram"
    assert not result["quality_gate_approved"]
