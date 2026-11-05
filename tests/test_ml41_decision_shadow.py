"""ML.4.1 static shadow audit: proposals never authorize or execute tools."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.benchmark_ml41_decision_shadow import replay, shadow_proposal


@pytest.mark.parametrize(
    "message",
    [
        "CANCELAR TAREFA 12345",
        "AUTORIZAR tarefa 12",
        "Olá",
        "Explique a relatividade especial.",
    ],
)
def test_nonoperational_turn_never_receives_shadow_candidate(message):
    decision = shadow_proposal(message, ["registrar_cliente", "remover_estoque"])
    assert decision["candidate_ids"] == []
    assert decision["effect_permitted"] is False
    assert decision["tool_executed"] is False
    assert decision["production_routing_changed"] is False


@pytest.mark.parametrize(
    "message",
    [
        "Liste os documentos da empresa",
        "TAREFA: crie um relatório a partir dos arquivos",
    ],
)
def test_operational_turn_only_proposes_not_executes(message):
    proposed = shadow_proposal(message, ["listar_arquivos", "listar_arquivos", "salvar_arquivo"])
    assert proposed["candidate_ids"] == ["listar_arquivos", "salvar_arquivo"]
    assert proposed["requires_policy_and_schema_validation"] is True
    assert proposed["effect_permitted"] is False
    assert proposed["tool_executed"] is False


@pytest.mark.parametrize(
    "message,offered,limit",
    [
        (None, [], 6),
        ("ok", "listar", 6),
        ("ok", [""], 6),
        ("ok", [123], 6),
        ("ok", [], 0),
        ("ok", [], 21),
    ],
)
def test_bad_shadow_inputs_fail_closed(message, offered, limit):
    with pytest.raises(ValueError):
        shadow_proposal(message, offered, max_candidates=limit)


def test_candidate_bounded_and_unique():
    props = shadow_proposal(
        "Liste meus documentos", ["ler_arquivo"] * 21 + [f"tool_{i}" for i in range(30)]
    )
    assert props["candidate_ids"][0] == "ler_arquivo"
    assert len(props["candidate_ids"]) == 6
    assert len(set(props["candidate_ids"])) == len(props["candidate_ids"])


def test_offline_report_uses_only_aggregate_metadata_and_no_actions():
    from evals.cases import CASES

    report = replay()
    assert report["status"] == "offline_shadow_audit_only"
    assert report["golden_set_cases"] == len(CASES)
    assert report["no_tool_expected_cases"] > 0
    assert sum(report["category_counts"].values()) == len(CASES)
    assert sum(report["intent_counts"].values()) == len(CASES)
    assert (
        report["positive_cases_with_matching_candidate"]
        + report["positive_cases_without_matching_candidate"]
        == report["labeled_positive_cases"]
    )
    assert report["tools_executed"] == 0
    assert report["effect_permitted"] is False
    assert report["auth_grants_created"] is False
    assert report["policy_and_schema_validation_performed"] is False
    assert report["production_routing_changed"] is False
    assert report["independent_acceptance_verified"] is False
    serialized = json.dumps(report, ensure_ascii=False)
    assert all(case.prompt not in serialized for case in CASES)
    assert not any(key in report for key in ("prompts", "messages", "answers", "tool_arguments"))


def test_cli_without_run_is_a_safe_noop():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts/benchmark_ml41_decision_shadow.py"
    result = subprocess.run(
        [sys.executable, str(script)], cwd=root, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0
    assert "No ML.4 decisions evaluated" in result.stdout
    assert not result.stderr


def test_replay_can_use_synthetic_only_inputs_without_accessing_private_files(monkeypatch):
    from evals import harness

    calls = []

    def fake_lexical(prompt):
        calls.append(prompt)
        return ["listar_arquivos", "remover_estoque"]

    monkeypatch.setattr(harness, "select_lexical_only", fake_lexical)
    result = replay()
    assert len(calls) == result["golden_set_cases"]
    assert result["tools_executed"] == 0
    assert result["effect_permitted"] is False
