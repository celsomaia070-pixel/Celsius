"""P2 regression: direct business reads must never start the local LLM.

These checks use no real records. The browser integration test separately
checks actual data, a real UI, authorization and displayed output.
"""

import pytest

from core.module_access import decide_module_access, parse_module_access
from core.turn_routing import plan_turn


@pytest.mark.parametrize(
    "message,tool,module",
    [
        ("acesse estoque e liste o estoque", "listar_estoque", "inventory"),
        ("acesse estoque e liste os itens", "listar_estoque", "inventory"),
        ("acesse estoque e mostre o meu estoque", "listar_estoque", "inventory"),
        ("acesse estoque e consulte o inventario", "listar_estoque", "inventory"),
        ("acesse agenda e liste meus compromissos", "listar_agenda", "agenda"),
    ],
)
def test_explicit_business_read_uses_local_tool_not_llm(message, tool, module):
    request = parse_module_access(message)
    decision = decide_module_access(
        request,
        permitted_modules={module},
        scope="p2-synthetic",
    )
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert plan.path == "read"
    assert plan.source == module
    assert plan.tool == tool
    mode = "estoque" if module == "inventory" else "executor"
    assert plan.skips_model(mode)


@pytest.mark.parametrize(
    "message",
    [
        "acesse estoque e liste o estoque e apague todos",
        "acesse estoque e liste o estoque e de baixa em 2 unidades",
        "acesse agenda e liste meus compromissos e cancele tudo",
    ],
)
def test_compound_business_write_is_not_shortcut_as_read(message):
    request = parse_module_access(message)
    decision = decide_module_access(
        request, permitted_modules={"inventory", "agenda"}, scope="p2-synthetic"
    )
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert plan.path != "read"


@pytest.mark.parametrize(
    "message,source",
    [
        ("liste o estoque", "inventory"),
        ("liste meus compromissos", "agenda"),
    ],
)
def test_business_read_denied_without_explicit_module_permission(message, source):
    request = parse_module_access(message)
    decision = decide_module_access(request, permitted_modules={source}, scope="p2-synthetic")
    assert decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert plan.tool == ""
    assert plan.path == "model"
