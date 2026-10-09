"""Os verificadores não confundem texto ausente com qualidade nem exportam conteúdo."""

import pytest

from evals.detailed_answers import CASES, SIMPLE_CASES, sample_result
from scripts.benchmark_detailed_answers import run_benchmark


def test_corpus_is_general_and_correction_has_real_predecessor():
    from core.turn_routing import plan_turn

    assert all(plan_turn(case.question).general_answer for case in (*CASES, *SIMPLE_CASES))
    assert CASES[2].follows == CASES[0].id
    assert all(not any(case.check("").values()) for case in CASES)
    assert CASES[0].check("13 = 1101; um byte possui oito bits.") == {
        "conversion": True,
        "byte": True,
    }
    assert not CASES[0].check("Um byte possui 16 bits. Exemplo: 8.")["byte"]
    assert not any(CASES[1].check("215 unidades e 1800 minutos").values())


@pytest.mark.parametrize("status,state", [("failed", "complete"), ("completed", "incomplete")])
def test_failed_or_truncated_answers_are_not_quality_success(status, state):
    result = sample_result(
        CASES[1],
        {
            "status": status,
            "timings": {"response_state": state},
            "response": "SEGREDO 15 180",
            "conversation_id": "PRIVADO",
            "attachments": ["documento particular"],
        },
        [],
    )
    assert result["incomplete"] and all(result["content_checks"].values())
    assert "SEGREDO" not in str(result) and "PRIVADO" not in str(result)
    assert "documento particular" not in str(result)


@pytest.mark.parametrize("samples", [0, 11])
def test_sample_limit_checked_before_loading_model(samples):
    with pytest.raises(ValueError, match="samples"):
        run_benchmark(None, samples=samples)


def test_benchmark_restores_settings_if_private_initialization_fails(tmp_path, monkeypatch):
    import core.settings as configuration

    original = configuration.Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    monkeypatch.setattr(configuration, "_settings", original)
    monkeypatch.setattr("core.file_security._allowed_roots", [tmp_path])

    def fail(settings):
        assert settings.base_dir != original.base_dir
        assert not settings.mobile.enabled and not settings.features.memory
        assert settings.model == original.model
        raise RuntimeError("Inicialização sintética interrompida")

    monkeypatch.setattr(configuration.Settings, "initialize", fail)
    with pytest.raises(RuntimeError, match="sintética"):
        run_benchmark(original, samples=1)
    assert configuration._settings is original
