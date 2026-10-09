"""Pedidos detalhados recebem margem sem mudar conversas simples ou autorizações."""

import pytest

from core.response_budget import available_output_tokens, general_response_budget
from core.settings import Settings


@pytest.mark.parametrize(
    "text,detailed",
    [
        ("Explique DETALHADAMENTE representação binária!", True),
        ("Explique em detalhes.", True),
        ("Explique passo a passo", True),
        ("Em uma frase, o que é byte?", False),
        ("Como funciona energia solar?", False),
        ("quem é voce?", False),
    ],
)
def test_pure_policy_does_not_change_global_settings(tmp_path, text, detailed):
    settings = Settings(_env_file=None, base_dir=tmp_path)
    before = settings.model_dump()
    budget = general_response_budget(text, settings)
    assert budget.kind == ("detailed" if detailed else "standard")
    assert budget.max_tokens == (3072 if detailed else 1536)
    assert budget.seconds == (240 if detailed else 120)
    assert settings.model_dump() == before


def test_explicit_output_limits_remain_effective(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path)
    settings.agent.chat_max_tokens = 512
    assert general_response_budget("Explique em detalhes", settings).max_tokens == 512
    settings.agent.detailed_chat_max_tokens = 2048
    settings.model.num_predict = 768
    assert general_response_budget("Explique em detalhes", settings).max_tokens == 768


@pytest.mark.parametrize(
    "context,prompt,wanted,expected",
    [
        (4096, 1000, 3072, 3032),
        (4096, 4000, 3072, 32),
        (1024, 2000, 1536, 0),
    ],
)
def test_output_fits_effective_context(context, prompt, wanted, expected):
    assert available_output_tokens(context, prompt, wanted) == expected


def test_detailed_deadline_keeps_earlier_callers_and_tasks(monkeypatch):
    import core.operation_control as control

    monkeypatch.setattr(control, "monotonic", lambda: 100)
    assert control.deadline_for_intent("general", question="Explique em detalhes") == 340
    assert control.deadline_for_intent("general", question="O que é um byte?") == 220
    assert control.deadline_for_intent("task", question="Explique em detalhes") == 3700
    with (
        control.bind_control(None, 99),
        control.bind_control(None, 340),
        pytest.raises(control.OperationTimeoutError),
    ):
        control.check_control()


@pytest.mark.parametrize(
    "text,simple",
    [
        ("O que é um byte?", True),
        ("Defina memória RAM.", True),
        ("O que é isso?", False),
        ("Qual é a capital de Portugal?", True),
        ("O que é um byte e como converter 13?", False),
        ("O que é relatividade? Explique detalhadamente.", False),
        ("Compare bit e byte.", False),
        ("Demonstre que esse cálculo é correto.", False),
    ],
)
def test_simple_reasoning_is_selective(tmp_path, text, simple):
    settings = Settings(_env_file=None, base_dir=tmp_path)
    policy = general_response_budget(text, settings)
    assert policy.allow_reasoning is not simple
