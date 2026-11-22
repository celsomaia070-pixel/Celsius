"""Regressions for the real enterprise rehearsal, using isolated synthetic records."""

import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from core.attachment_context import bind_attachment_names, resolve_attachment_name
from core.local_analytics import analytics_action, csv_totals, customer_totals, quote_totals
from core.module_access import ModuleAccessDecision, ModuleAccessGrant, parse_module_access
from core.module_access_context import bind_module_access
from core.settings import Settings


@pytest.fixture
def configured(tmp_path, monkeypatch):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    monkeypatch.setattr("core.settings._settings", settings)
    return settings


def decision(*paths, modules=()):
    return ModuleAccessDecision(
        parse_module_access("Consulte os arquivos anexados"),
        ModuleAccessGrant("test", frozenset(modules), frozenset(str(p) for p in paths)),
        frozenset(),
        frozenset(),
    )


def prompt(path, name="vendas.csv"):
    return {"documentos_anexados": [{"nome": name, "caminho": str(path)}]}


def test_friendly_name_reaches_actual_upload_before_tool_permission_check(configured):
    from ai.tools import executar_ferramenta

    path = configured.data_dir / "web_uploads" / "random.txt"
    path.parent.mkdir(parents=True)
    path.write_text("CONTEUDO FICTICIO", encoding="utf-8")
    with bind_module_access(decision(path)), bind_attachment_names(prompt(path, "manual.txt")):
        result = executar_ferramenta(
            "ler_arquivo", {"caminho": "manual.txt"}, require_approval=True
        )
        assert result.ok and "CONTEUDO FICTICIO" in str(result)
        assert resolve_attachment_name("../manual.txt") == "../manual.txt"
        assert resolve_attachment_name("outro.txt") == "outro.txt"
    assert resolve_attachment_name("manual.txt") == "manual.txt"


def test_duplicate_names_fail_and_context_is_isolated(configured):
    first, second = configured.base_dir / "first.csv", configured.base_dir / "second.csv"
    first.write_text("a;b\n1;2", encoding="utf-8")
    second.write_text("a;b\n3;4", encoding="utf-8")
    both = {
        "documentos_anexados": prompt(first)["documentos_anexados"]
        + prompt(second)["documentos_anexados"]
    }
    with (
        bind_module_access(decision(first, second)),
        bind_attachment_names(both),
        pytest.raises(ValueError, match="ambíguo"),
    ):
        resolve_attachment_name("vendas.csv")

    def lookup(path):
        with bind_module_access(decision(path)), bind_attachment_names(prompt(path)):
            return resolve_attachment_name("vendas.csv")

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(lookup, [first, second])) == [str(first), str(second)]


def test_alias_cannot_grant_unattached_file(configured):
    attached, secret = configured.base_dir / "a.csv", configured.base_dir / "secret.csv"
    attached.write_text("a;b\n1;2", encoding="utf-8")
    secret.write_text("a;b\n3;4", encoding="utf-8")
    with (
        bind_module_access(decision(attached)),
        pytest.raises(PermissionError),
        bind_attachment_names(prompt(secret)),
    ):
        pass


def test_customer_count_is_full_snapshot_not_first_page(configured, monkeypatch):
    from core.business_records import BusinessRecord, BusinessRecordService
    from core.sqlite_store import connect

    service = BusinessRecordService(settings=configured)
    with connect(service.data_file) as connection:
        for index in range(137):
            service._insert(
                connection,
                BusinessRecord(
                    str(index),
                    "customers",
                    f"Cliente {index}",
                    {"status": "Ativo" if index % 2 == 0 else "Inativo"},
                ),
            )
    monkeypatch.setattr("core.business_records.get_business_record_service", lambda: service)
    with bind_module_access(decision(modules=("customers",))):
        result = customer_totals()
    assert "137" in result and "69" in result and "68" in result
    with bind_module_access(decision(modules=("quotes",))), pytest.raises(PermissionError):
        customer_totals()


def test_quote_sum_uses_all_rows_and_exact_cents(configured, monkeypatch):
    from core.business_records import BusinessRecord, BusinessRecordService
    from core.sqlite_store import connect

    service = BusinessRecordService(settings=configured)
    with connect(service.data_file) as connection:
        for index in range(137):
            service._insert(
                connection, BusinessRecord(str(index), "quotes", "Proposta", {"valor": "0,10"})
            )
    monkeypatch.setattr("core.business_records.get_business_record_service", lambda: service)
    with bind_module_access(decision(modules=("quotes",))):
        assert "R$ 13,70" in quote_totals()
    with connect(service.data_file) as connection:
        service._insert(
            connection, BusinessRecord("invalid", "quotes", "Inválido", {"valor": "NaN"})
        )
    with bind_module_access(decision(modules=("quotes",))), pytest.raises(ValueError):
        quote_totals()


def test_csv_exact_streaming_totals_beyond_preview(configured):
    path = configured.base_dir / "original.csv"
    path.write_text(
        "pedido;unidades;valor_centavos\n"
        + "".join(f"{i};{1 + i % 5};{1000 + 17 * i}\n" for i in range(1000)),
        encoding="utf-8",
    )
    question = "Calcule o total de pedidos, a soma de unidades e a soma exata de valor_centavos."
    with bind_module_access(decision(path)), bind_attachment_names(prompt(path)):
        result = json.loads(csv_totals(pergunta=question))
    assert result["linhas_de_dados"] == 1000
    assert result["totais"] == {"unidades": "3000", "valor_centavos": "9491500"}


@pytest.mark.parametrize("bad", ["NaN", "", "1.5.3", "Infinity", "texto", "=1+1"])
def test_csv_invalid_numeric_data_never_becomes_zero(configured, bad):
    path = configured.base_dir / "invalid.csv"
    path.write_text(f"item;valor\nprimeiro;0,10\nsegundo;{bad}\n", encoding="utf-8")
    with (
        bind_module_access(decision(path)),
        bind_attachment_names(prompt(path)),
        pytest.raises(ValueError),
    ):
        csv_totals(colunas=["valor"])


@pytest.mark.parametrize(
    "question,attached",
    [
        ("Quantos clientes de São Paulo estão ativos?", False),
        ("Conte clientes e exclua inativos", False),
        ("Some orçamentos aprovados deste mês", False),
        ("Analise CSV e some valor apenas onde status aprovado", True),
        ("Leia primeira e última página do PDF", True),
        ("Leia última página do PDF e envie por email", True),
        ("Leia última página do PDF e consulte o estoque", True),
        ("Analise CSV, some valores e escreva um email", True),
    ],
)
def test_compound_actions_and_unsupported_filters_are_not_shortcut(question, attached):
    assert analytics_action(question, has_attachment=attached) is None


def test_unclosed_reasoning_is_never_emitted():
    from ai.react import _ReasoningStreamFilter

    stream = _ReasoningStreamFilter(assume_reasoning=True)
    assert stream.feed("PRIVATE reasoning without any opening tag") == ""
    assert stream.finish() == ""
    partial = _ReasoningStreamFilter()
    assert partial.feed("<thi") == partial.finish() == ""


def test_reduced_pdf_preview_preserves_last_page_without_full_read_claim():
    from ai.general_response import document_excerpt

    text = "PDF amostrado\n" + "\n".join(
        f"Pagina {i}/24\nCODIGO-{i:02d} " + "informação " * 100 for i in range(1, 25)
    )
    reduced = document_excerpt(text)
    assert len(reduced) <= 5000
    assert all(f"CODIGO-{i:02d}" in reduced for i in range(1, 25))


def test_rag_index_cpu_batches_preserve_all_vectors(configured, monkeypatch):
    from ai.rag import RAGService

    calls = []

    class Encoder:
        device = "cpu"

        def encode(self, texts, **kwargs):
            calls.append(list(texts))
            return np.array([[len(text), 1] for text in texts], dtype=float)

    service = RAGService(settings=configured)
    monkeypatch.setattr(service, "_get_model", lambda: Encoder())
    monkeypatch.setattr(
        service, "_chunk_text_semantic", lambda _: [f"chunk-{i}" for i in range(13)]
    )
    try:
        assert service.index_document("fictício", "documento") == 13
        assert list(map(len, calls)) == [4, 4, 4, 1]
        assert len(service.collection.get()["ids"]) == 13
    finally:
        service.close()


def test_pdf_last_page_read_uses_original_without_model(configured, monkeypatch):
    from ai import engine
    from core.turn_metrics import TurnMetrics, bind_metrics
    from scripts.benchmark_enterprise_firetest import create_pdf

    path = configured.base_dir / "upload.pdf"
    truth = create_pdf(path, 53, 817)
    request = prompt(path, "Manual da empresa.pdf")
    request.update(
        pergunta="No PDF anexado, leia a última página e informe o código de encerramento.",
        documento="Prévia incompleta da primeira página.",
    )
    monkeypatch.setattr(
        engine, "loop_react", lambda *a, **kw: pytest.fail("Leitura chamou o modelo")
    )
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        result = engine.gerar_resposta(request)
    assert truth["end"] in result
    assert truth["begin"] not in result
    assert "53/53" in result
    assert metrics.model_state == "not_used"
    assert metrics.response_state == "complete"


def test_rag_cancel_between_cpu_batches_preserves_previous_index(configured, monkeypatch):
    from ai.rag import RAGService
    from core.operation_control import OperationCancelled, bind_control

    cancelled = False

    class Encoder:
        device = "cpu"

        def encode(self, texts, **kwargs):
            nonlocal cancelled
            if texts[0].startswith("new"):
                cancelled = True
            return np.array([[len(text), 1] for text in texts], dtype=float)

    service = RAGService(settings=configured)
    monkeypatch.setattr(service, "_get_model", lambda: Encoder())
    monkeypatch.setattr(service, "_chunk_text_semantic", lambda _: ["old complete"])
    try:
        service.index_document("old", "documento")
        previous = service.collection.get()["documents"]
        monkeypatch.setattr(
            service, "_chunk_text_semantic", lambda _: [f"new-{i}" for i in range(13)]
        )
        with bind_control(lambda: cancelled), pytest.raises(OperationCancelled):
            service.index_document("new", "documento")
        assert service.collection.get()["documents"] == previous
    finally:
        service.close()


def test_csv_large_decimal_totals_are_exact(configured):
    path = configured.base_dir / "large.csv"
    path.write_text("item;valor\n" + "a;9999999999999999999999999\n" * 2000, encoding="utf-8")
    with bind_module_access(decision(path)), bind_attachment_names(prompt(path)):
        totals = json.loads(csv_totals(colunas=["valor"]))["totais"]
    assert totals["valor"] == str(9999999999999999999999999 * 2000)


def test_csv_cannot_bypass_file_roots_when_module_policy_is_disabled(configured, tmp_path_factory):
    path = tmp_path_factory.mktemp("outside") / "data.csv"
    path.write_text("item;valor\na;10", encoding="utf-8")
    with bind_module_access(None), pytest.raises(PermissionError, match="pastas autorizadas"):
        csv_totals(caminho=str(path), colunas=["valor"])


def test_known_stock_movement_asks_approval_before_semantic_selection(configured, monkeypatch):
    from types import SimpleNamespace

    from ai import react
    from ai.tool_result import ToolErrorCode, ToolResult

    item = SimpleNamespace(id="fictitious-item", nome="Valvula Orion", quantidade=120)
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: SimpleNamespace(get_all_items=lambda: [item]),
    )
    monkeypatch.setattr(
        react,
        "_filtrar_ferramentas",
        lambda *a, **kw: pytest.fail("Seleção semântica desnecessária"),
    )
    calls = []

    def execute(name, arguments, **options):
        calls.append((name, arguments, options))
        assert options["require_approval"] is True
        return ToolResult.failure(
            name,
            ToolErrorCode.APPROVAL_REQUIRED,
            "__CELSIUS_APPROVAL_REQUIRED__ AUTORIZAR CODIGO-FICTICIO",
        )

    monkeypatch.setattr(react, "executar_ferramenta", execute)
    response, _ = react.loop_react(
        {
            "pergunta": "acesse estoque. Dê baixa em 7 unidades de Valvula Orion.",
            "agent_mode": "estoque",
            "approval_scope": "synthetic-conversation",
        }
    )
    assert "__CELSIUS_APPROVAL_REQUIRED__" in response
    assert calls[0][:2] == ("saida_estoque", {"item_id": item.id, "quantidade": 7})
    assert calls[0][2]["approval_scope"] == "synthetic-conversation"
    assert item.quantidade == 120
