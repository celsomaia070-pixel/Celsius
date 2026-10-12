"""Regression cases for business-safe handling of arbitrary ASR stock names."""

from types import SimpleNamespace as Item

import pytest

import ai.react as react
from ai.tool_result import ToolErrorCode, ToolResult
from core.stock_name_resolution import clean_spoken_stock_name, resolve_spoken_stock_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("do item. Marreta do Tor.", "marreta do tor"),
        ("de item Marreta do Thor", "marreta do thor"),
        ("do Arame em pó.", "do arame em po"),
        ("item. Furadeira de impacto", "furadeira de impacto"),
        ("produto Chave de fenda", "chave de fenda"),
    ],
)
def test_generic_speech_scaffolding_cleanup(raw, expected):
    assert clean_spoken_stock_name(raw) == expected


@pytest.mark.parametrize(
    ("transcription", "expected_type"),
    [
        ("do item. Marreta do Tor.", "fuzzy"),
        ("item Marreta do Thor", "exact"),
        ("do Arame em pó", "normalized"),
        ("item. Arruela Zincada", "exact"),
        ("produto Lixadeira orbital", "exact"),
    ],
)
def test_catalog_grounding_for_many_names(transcription, expected_type):
    catalog = [
        Item(id="m1", nome="Marreta do Thor"),
        Item(id="ar1", nome="Arame em pó"),
        Item(id="z1", nome="Arruela Zincada"),
        Item(id="l1", nome="Lixadeira orbital"),
    ]
    match = resolve_spoken_stock_name(transcription, catalog)
    assert match.item is not None
    assert match.match_type == expected_type


def test_exact_has_precedence_and_similarity_never_selects_an_ambiguous_item():
    exact = [
        Item(id="a", nome="Marreta do Tor"),
        Item(id="b", nome="Marreta do Thor"),
    ]
    match = resolve_spoken_stock_name("Marreta do Tor", exact)
    assert match.item.id == "a"
    assert match.match_type == "exact"
    duplicates = [Item(id="a", nome="Arame em pó"), Item(id="b", nome="Arame em pó")]
    assert resolve_spoken_stock_name("Arame em pó", duplicates).match_type == "ambiguous"


def test_similar_skus_and_unrelated_names_are_not_silently_approved():
    catalog = [Item(id="a", nome="Parafuso M8"), Item(id="b", nome="Parafuso M10")]
    assert resolve_spoken_stock_name("Parafuso M9", catalog).item is None
    assert resolve_spoken_stock_name("Teclado sem fio", catalog).item is None


@pytest.mark.parametrize(
    ("message", "tool", "item_id", "quantity"),
    [
        (
            "Acesse estoque de baixa em 3 unidades do item. Marreta do Tor.",
            "saida_estoque",
            "m1",
            3,
        ),
        ("Acesse estoque ID baixa em 3 unidades do item Marreta do Tor.", "saida_estoque", "m1", 3),
        ("Acesse estoque de baixa em 8 unidades do Arame em pó.", "saida_estoque", "a1", 8),
        ("Acesse estoque de entrada em 2 unidades do Arame em pó.", "entrada_estoque", "a1", 2),
    ],
)
def test_real_utterance_requires_approval_for_canonical_inventory_item(
    monkeypatch, message, tool, item_id, quantity
):
    items = [
        Item(id="m1", nome="Marreta do Thor"),
        Item(id="a1", nome="Arame em pó"),
    ]
    inventory = Item(get_all_items=lambda: items)
    monkeypatch.setattr("core.inventory.get_inventory_service", lambda: inventory)
    seen = []

    def fake_executor(name, arguments, **options):
        seen.append((name, arguments, options))
        return ToolResult.failure(
            name,
            ToolErrorCode.APPROVAL_REQUIRED,
            "__CELSIUS_APPROVAL_REQUIRED__\n"
            "Preciso da sua confirmação.\n"
            "Para executar exatamente esta acao, envie: AUTORIZAR ABC12345",
        )

    monkeypatch.setattr(react, "executar_ferramenta", fake_executor)
    response = react._try_direct_stock_movement(message, approval_scope="owner:conversa")
    assert len(seen) == 1
    assert seen[0] == (
        tool,
        {"item_id": item_id, "quantidade": quantity},
        {"require_approval": True, "approval_scope": "owner:conversa"},
    )
    assert "AUTORIZAR ABC12345" in response
    assert items[0 if item_id == "m1" else 1].nome in response
    assert "Revise antes de autorizar" in response


def test_ambiguous_or_nonexistent_item_never_calls_write_tool(monkeypatch):
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: Item(
            get_all_items=lambda: [
                Item(id="x", nome="Arame em pó"),
                Item(id="y", nome="Arame em pó"),
            ]
        ),
    )
    monkeypatch.setattr(
        react,
        "executar_ferramenta",
        lambda *args, **kwargs: pytest.fail("no write or approval may be initiated"),
    )
    reply = react._try_direct_stock_movement("Acesse estoque de baixa em 8 unidades do Arame em pó")
    assert "mais de um item" in reply
    reply = react._try_direct_stock_movement(
        "Acesse estoque de baixa em 8 unidades do parafuso inexistente"
    )
    assert "Nao encontrei" in reply


def test_access_prefix_stripped_still_understands_id_baixa_with_scoped_inventory_grant(
    monkeypatch,
):
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_context import bind_module_access

    item = Item(id="tool1", nome="Marreta do Thor")
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: Item(get_all_items=lambda: [item]),
    )
    captured = []

    def fake_execute(tool, args, **kwargs):
        captured.append((tool, args))
        return ToolResult.failure(
            tool,
            ToolErrorCode.APPROVAL_REQUIRED,
            "__CELSIUS_APPROVAL_REQUIRED__\n"
            "Para executar exatamente esta acao, envie: AUTORIZAR 11AABB22",
        )

    monkeypatch.setattr(react, "executar_ferramenta", fake_execute)
    decision = decide_module_access(
        parse_module_access("acesse ESTOQUE e ID baixa em 3 unidades do item. Marreta do Tor"),
        permitted_modules={"inventory"},
        scope="owner:conversation",
    )
    with bind_module_access(decision):
        result = react._try_direct_stock_movement(
            decision.request.command, approval_scope="owner:conversation"
        )
    assert captured == [("saida_estoque", {"item_id": "tool1", "quantidade": 3})]
    assert "Marreta do Thor" in result


def test_id_baixa_without_authorized_inventory_context_is_not_a_stock_command(
    monkeypatch,
):
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: pytest.fail("Never query inventory without stock intent"),
    )
    assert react._try_direct_stock_movement("ID baixa em 3 unidades do item Marreta do Tor") is None


def test_llm_stock_lookup_tool_uses_same_generic_catalog_grounding(monkeypatch):
    import ai.tools as tools

    catalog = [
        Item(
            id="t1",
            nome="Marreta do Thor",
            categoria="Ferramentas",
            quantidade=20,
            estoque_min=2,
            estoque_max=50,
        ),
        Item(
            id="a1",
            nome="Arame em pó",
            categoria="Insumos",
            quantidade=12,
            estoque_min=2,
            estoque_max=50,
        ),
    ]
    service = Item(
        buscar=lambda _query: [],
        get_all_items=lambda: catalog,
    )
    monkeypatch.setattr("core.inventory.get_inventory_service", lambda: service)
    result = tools._tool_buscar_item_estoque("Marreta do Tor")
    assert "Busca aproximada" in result
    assert "Marreta do Thor" in result
    assert "[t1]" in result
    assert "Arame em pó" not in result
