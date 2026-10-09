"""Exercise source enforcement against real temporary stores, without inference."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ai.engine as engine
import ai.react as react
import ai.tools as tools
from ai.tool_result import ToolErrorCode
from core.business_records import BusinessRecordService
from core.file_security import validate_agent_path
from core.module_access import MODULE_ACCESS_NAMES, decide_module_access, parse_module_access
from core.module_access_context import bind_module_access, current_access, remember_output
from core.module_tool_access import enforce_tool_access, report_sources, tool_available
from core.operation_control import OperationCancelled, bind_control
from core.settings import Settings
from core.sqlite_store import connect


@pytest.fixture
def settings(tmp_path, monkeypatch):
    import core.settings as config

    value = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        inventory_file=tmp_path / "inventory.json",
        memorias_file=tmp_path / "memorias.json",
    )
    value.agent.explicit_module_access = True
    for module in (config, engine, react, tools):
        monkeypatch.setattr(module, "get_settings", lambda: value)
    return value


def access(*modules, attachments=()):
    return decide_module_access(
        parse_module_access("execute o pedido", selected_modules=modules),
        permitted_modules=MODULE_ACCESS_NAMES.keys(),
        scope="owner:conversation",
        attached_paths=attachments,
    )


@pytest.mark.parametrize(
    "tool,source,args",
    [
        ("listar_estoque", "inventory", {}),
        ("entrada_estoque", "inventory", {"item_id": "x", "quantidade": 2}),
        ("listar_clientes", "customers", {}),
        ("cadastrar_cliente", "customers", {"nome": "Teste"}),
        ("listar_fornecedores", "suppliers", {}),
        ("listar_produtos_servicos", "products_services", {}),
        ("listar_orcamentos", "quotes", {}),
        ("listar_processos_prazos", "cases_deadlines", {}),
        ("listar_agenda", "agenda", {}),
        ("buscar_memoria", "memory", {"query": "nome"}),
        ("salvar_memoria", "memory", {"texto": "teste"}),
        ("listar_documentos_rag", "knowledge", {}),
        ("remover_documento", "knowledge", {"nome_doc": "x"}),
    ],
)
def test_denied_before_approval_validation_or_execution(settings, monkeypatch, tool, source, args):
    function = Mock(side_effect=AssertionError("tool executed without permission"))
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: SimpleNamespace(funcao=function))
    approval = Mock(side_effect=AssertionError("approval cannot confer source access"))
    monkeypatch.setattr(tools, "get_tool_approval_store", approval)
    with bind_module_access(access()):
        result = tools.executar_ferramenta(tool, args, require_approval=True, force_approval=True)
    assert not result.ok and result.error.code == ToolErrorCode.PERMISSION
    assert MODULE_ACCESS_NAMES[source] in str(result)
    function.assert_not_called()
    approval.assert_not_called()


def test_registered_callable_cannot_bypass_dispatcher(settings):
    with bind_module_access(access("inventory")), pytest.raises(PermissionError, match="CLIENTES"):
        tools.obter_ferramenta("listar_clientes").funcao()


def test_missing_context_and_unknown_tools_fail_closed(settings):
    assert current_access() is None
    with pytest.raises(PermissionError, match="sem contexto"):
        enforce_tool_access("listar_estoque", {}, settings=settings)
    with bind_module_access(access(*MODULE_ACCESS_NAMES)):
        with pytest.raises(PermissionError, match="sem política"):
            enforce_tool_access("nova_ferramenta", {}, settings=settings)
        assert not tool_available("nova_ferramenta")


def test_code_execution_blocked_even_with_all_sources(settings, monkeypatch):
    code = Mock(side_effect=AssertionError("private files must stay isolated"))
    monkeypatch.setattr(tools, "_tool_executar_codigo", code)
    with bind_module_access(access(*MODULE_ACCESS_NAMES)):
        result = tools.executar_ferramenta("executar_codigo", {"codigo": "print(1)"})
    assert result.error.code == ToolErrorCode.PERMISSION
    assert "isolamento" in str(result)
    code.assert_not_called()


@pytest.mark.parametrize(
    "source,expected",
    [
        ("Estoque", {"inventory"}),
        ("Operacional", {"inventory"}),
        ("Clientes", {"customers"}),
        ("Fornecedores", {"suppliers"}),
        ("Orçamentos e vendas", {"quotes"}),
        ("Processos e Prazos", {"cases_deadlines"}),
        ("Executivo", {"inventory", "customers", "suppliers", "quotes", "cases_deadlines"}),
    ],
)
def test_report_uses_actual_sources(settings, source, expected):
    assert report_sources(source) == expected
    with bind_module_access(access("reports")), pytest.raises(PermissionError):
        enforce_tool_access("gerar_relatorio_local", {"fonte": source}, settings=settings)
    with bind_module_access(access(*expected)):
        enforce_tool_access("gerar_relatorio_local", {"fonte": source}, settings=settings)


def test_executive_and_implicit_default_require_all_sources(settings):
    with bind_module_access(access("inventory")):
        for args in ({}, {"fonte": "Executivo"}, {"fonte": "fonte desconhecida"}):
            with pytest.raises(PermissionError):
                enforce_tool_access("gerar_relatorio_local", args, settings=settings)


@pytest.mark.parametrize(
    "relative",
    [
        "inventory.json",
        "inventory.db",
        "inventory.json.bak",
        "memorias.json",
        "memorias.embeddings_cache.npy",
        "data/business_records.json",
        "data/business_records.db",
        "data/suppliers.json",
        "data/rag_vectors.sqlite3",
        "data/customer_profile.json",
        "data/celsius_settings.json",
        ".env",
        "keys/token.json",
        "logs/request.log",
        "data/backups/store.db",
        "data/conversations/conversation.json",
        ".git/config",
        "data/chat_outputs/output.db-wal",
    ],
)
def test_private_files_are_blocked_even_with_all_modules_and_attachment(settings, relative):
    target = (settings.base_dir / relative).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("SECRET", encoding="utf-8")
    with bind_module_access(access(*MODULE_ACCESS_NAMES, attachments=(str(target),))):
        for write in (False, True):
            with pytest.raises(PermissionError):
                validate_agent_path(target, settings=settings, write=write)


def test_attachment_grants_exact_file_only_and_does_not_persist(settings, tmp_path):
    selected = tmp_path.parent / f"{tmp_path.name}-selected.docx"
    try:
        selected.write_bytes(b"example")
        with bind_module_access(access(attachments=(str(selected.resolve()),))):
            assert validate_agent_path(selected, settings=settings) == selected.resolve()
            with pytest.raises(PermissionError):
                validate_agent_path(selected.parent / "neighbor.docx", settings=settings)
        with bind_module_access(access()), pytest.raises(PermissionError):
            validate_agent_path(selected, settings=settings)
    finally:
        selected.unlink(missing_ok=True)


def test_output_read_capability_is_local_to_turn(settings):
    target = settings.base_dir / "generated.md"
    with bind_module_access(access()):
        assert validate_agent_path(target, settings=settings, write=True) == target
        target.write_text("public result", encoding="utf-8")
        with pytest.raises(PermissionError):
            validate_agent_path(target, settings=settings)
        remember_output(target)
        assert validate_agent_path(target, settings=settings) == target
    with bind_module_access(access()), pytest.raises(PermissionError):
        validate_agent_path(target, settings=settings)


def test_listing_filters_private_children(settings):
    (settings.base_dir / "README.md").write_text("public")
    (settings.base_dir / ".env").write_text("SECRET")
    (settings.base_dir / "inventory.json").write_text("SECRET")
    (settings.base_dir / "data").mkdir()
    with bind_module_access(access("knowledge")):
        result = tools.executar_ferramenta("listar_arquivos", {"diretorio": str(settings.base_dir)})
    assert result.ok and "README.md" in str(result)
    assert ".env" not in str(result) and "inventory.json" not in str(result)
    assert "[DIR] data" not in str(result)


def test_selective_records_do_not_deserialize_unrelated_payload(settings):
    records = BusinessRecordService(settings=settings)
    customer = records.save_record("customers", "PRIVATE CUSTOMER", {})
    event = records.save_record("agenda", "Public permitted event", {})
    with connect(records.data_file) as connection:
        connection.execute(
            "UPDATE business_records SET payload = 'not-json' WHERE id = ?", (customer.id,)
        )
    with bind_module_access(access("agenda")):
        assert records.list_by_module("agenda")[0].id == event.id
        assert records.get(customer.id) is None
        assert not records.delete(customer.id)
        with pytest.raises(PermissionError, match="CLIENTES"):
            records.list_by_module("customers")
        with pytest.raises(ValueError, match="autorizadas"):
            records.save_record("agenda", "overwrite", {}, customer.id)
        records.save_record("agenda", "Another event", {})


def test_legacy_migration_preserves_json_and_never_reads_all_sources_in_chat(settings, monkeypatch):
    path = settings.data_dir / "business_records.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    original = json.dumps(
        {
            "records": [
                {"id": "c1", "module_id": "customers", "title": "Client", "fields": {}},
                {"id": "a1", "module_id": "agenda", "title": "Event", "fields": {}},
            ]
        }
    ).encode()
    path.write_bytes(original)
    with (
        bind_module_access(access("agenda")),
        pytest.raises(PermissionError, match="preparada fora do chat"),
    ):
        BusinessRecordService(settings=settings)
    records = BusinessRecordService(settings=settings)
    assert len(records.list_by_module("customers")) == 1
    assert path.read_bytes() == original
    with bind_module_access(access("agenda")), monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", Mock(side_effect=AssertionError("legacy full read")))
        reloaded = BusinessRecordService(settings=settings)
        assert reloaded.get("a1").title == "Event"
        reloaded.save_record("agenda", "More", {})
    assert path.read_bytes() == original


def test_migration_rolls_back_bad_records(settings):
    path = settings.data_dir / "business_records.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    original = '{"records":[{"id":"ok","module_id":"customers","title":"Kept"},{}]}'
    path.write_text(original)
    with pytest.raises(TypeError):
        BusinessRecordService(settings=settings)
    with connect(path) as connection:
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name LIKE 'business_records%'"
            ).fetchall()
            == []
        )
    assert path.read_text() == original


def test_cached_inventory_checks_before_refresh(settings, monkeypatch):
    from core.inventory import InventoryService

    inventory = InventoryService(settings=settings)
    refresh = Mock(side_effect=AssertionError("must not refresh private store"))
    monkeypatch.setattr(inventory, "_refresh_if_changed", refresh)
    with bind_module_access(access("customers")), pytest.raises(PermissionError, match="ESTOQUE"):
        inventory.get_all_items()
    refresh.assert_not_called()


@pytest.mark.parametrize(
    "module,cls,source",
    [
        ("core.inventory", "InventoryService", "inventory"),
        ("core.memory", "MemoryService", "memory"),
        ("core.suppliers", "SupplierService", "suppliers"),
        ("core.agenda", "AgendaService", "agenda"),
        ("core.documents", "DocumentLibraryService", "knowledge"),
        ("ai.rag", "RAGService", "knowledge"),
    ],
)
def test_service_constructor_denies_before_loading(settings, module, cls, source):
    import importlib

    service = getattr(importlib.import_module(module), cls)
    with (
        bind_module_access(access()),
        pytest.raises(PermissionError, match=MODULE_ACCESS_NAMES[source]),
    ):
        service()


def test_catalog_does_not_initialize_inventory(settings, monkeypatch):
    import core.operations as operations

    records = BusinessRecordService(settings=settings)
    records.save_record("products_services", "Allowed catalog item", {})
    forbidden = Mock(side_effect=AssertionError("inventory loaded for catalog"))
    monkeypatch.setattr(operations, "get_inventory_service", forbidden)
    with bind_module_access(access("products_services")):
        service = operations.BusinessOperationsService(settings=settings, record_service=records)
        assert service.list_products()[0]["name"] == "Allowed catalog item"
    forbidden.assert_not_called()


def test_customers_do_not_initialize_suppliers(settings, monkeypatch):
    import core.relationships as relationships

    records = BusinessRecordService(settings=settings)
    records.save_record("customers", "Allowed customer", {})
    forbidden = Mock(side_effect=AssertionError("supplier loaded for customer"))
    monkeypatch.setattr(relationships, "get_supplier_service", forbidden)
    with bind_module_access(access("customers")):
        service = relationships.RelationshipService(settings=settings, record_service=records)
        assert service.list_customers()[0]["name"] == "Allowed customer"
    forbidden.assert_not_called()


def test_stock_grant_generates_real_report_without_reading_reports_or_customers(settings):
    from core.inventory import InventoryService
    from core.operations import BusinessOperationsService
    from core.workflows import BusinessWorkflowService

    records = BusinessRecordService(settings=settings)
    inventory = InventoryService(settings=settings)
    inventory.adicionar_item("Measured test item", "Geral", 3, 0, 0)
    operations = BusinessOperationsService(
        settings=settings,
        record_service=records,
        inventory_service=inventory,
    )
    relationships = Mock(side_effect=AssertionError("unrelated data loaded"))
    workflow = BusinessWorkflowService(
        settings=settings,
        record_service=records,
        operations_service=operations,
        relationship_service=relationships,
    )
    with bind_module_access(access("inventory")):
        result = workflow.generate_report(
            {"titulo": "Stock granted", "fonte_dados": "Estoque", "formato": "md"}
        )
        output = validate_agent_path(result["file_path"], settings=settings)
        assert "Measured test item: 3" in output.read_text()
        with pytest.raises(PermissionError, match="RELATÓRIOS"):
            workflow.list_reports()
        with pytest.raises(PermissionError, match="CLIENTES"):
            workflow.generate_report(
                {"titulo": "Denied", "fonte_dados": "Executivo", "formato": "md"}
            )
    assert records.get(result["id"]).module_id == "reports"
    relationships.list_customers.assert_not_called()


@pytest.mark.parametrize("output_format", ["pdf", "docx", "xlsx", "md"])
def test_report_write_denied_before_reading_source_or_creating_file(settings, output_format):
    from core.resource_access import Principal, bind_principal
    from core.workflows import BusinessWorkflowService

    operations = Mock()
    operations.list_inventory.return_value = []
    records = Mock()
    workflow = BusinessWorkflowService(
        settings=settings, record_service=records, operations_service=operations
    )
    principal = Principal("reader", "user", (("inventory", ("read",)), ("reports", ())))
    with (
        bind_principal(principal),
        bind_module_access(access("inventory")),
        pytest.raises(PermissionError, match="reports"),
    ):
        workflow.generate_report(
            {"titulo": "Denied output", "fonte_dados": "Estoque", "formato": output_format}
        )
    assert not workflow.reports_dir.exists()
    operations.list_inventory.assert_not_called()
    records.save_generated_report.assert_not_called()


def test_same_second_report_requests_preserve_both_outputs(settings, monkeypatch):
    from datetime import datetime

    from core.workflows import BusinessWorkflowService

    class FixedDatetime(datetime):
        @classmethod
        def now(cls):
            return cls(2026, 10, 8, 10, 0, 0)

    monkeypatch.setattr("core.workflows.datetime", FixedDatetime)
    records = BusinessRecordService(settings=settings)
    operations = Mock()
    operations.list_inventory.return_value = []
    workflow = BusinessWorkflowService(
        settings=settings, record_service=records, operations_service=operations
    )
    with bind_module_access(access("inventory")):
        first = workflow.generate_report(
            {
                "titulo": "Same title",
                "fonte_dados": "Estoque",
                "formato": "md",
                "observacoes": "First requested output",
            }
        )
        first_path = Path(first["file_path"])
        first_content = first_path.read_bytes()
        second = workflow.generate_report(
            {
                "titulo": "Same title",
                "fonte_dados": "Estoque",
                "formato": "md",
                "observacoes": "Second requested output",
            }
        )
    assert first["file_path"] != second["file_path"]
    assert first_path.read_bytes() == first_content
    assert "Second requested output" in Path(second["file_path"]).read_text()


def test_semantic_retrieval_receives_only_eligible_tools(settings, monkeypatch):
    seen = []

    def score(question, candidates):
        seen.extend(tool.nome for tool in candidates)
        return {"listar_clientes": 0.99, "listar_estoque": 0.98}

    monkeypatch.setattr(react.tool_retrieval, "score_tools", score)
    with bind_module_access(access("inventory")):
        selected = react._expandir_ferramentas_por_semantica(
            "Analise os meus dados locais", {"listar_clientes", "listar_estoque"}
        )
    assert "listar_estoque" in seen and "listar_clientes" not in seen
    assert "listar_clientes" not in selected


def test_direct_react_entry_denies_before_model_and_restores_context(settings, monkeypatch):
    model = Mock(side_effect=AssertionError("model loaded"))
    monkeypatch.setattr(react, "get_multi_model_manager", model)
    response, steps = react.loop_react({"pergunta": "Olá, consulte meu estoque"})
    assert "Sem permissão" in response and steps == []
    assert current_access() is None
    model.assert_not_called()


def test_inventory_context_denies_before_getter(settings, monkeypatch):
    reader = Mock(side_effect=AssertionError("stock context must stay empty"))
    monkeypatch.setattr(engine, "get_inventory_service", reader)
    with bind_module_access(access()):
        assert engine._obter_contexto_estoque("estoque") == ""
    reader.assert_not_called()


def test_control_checked_before_tools_and_no_permission_outlives_failure(settings):
    with (
        bind_module_access(access("inventory")),
        bind_control(should_cancel=lambda: True),
        pytest.raises(OperationCancelled),
    ):
        tools.executar_ferramenta("listar_estoque", {})
    assert current_access() is None


@pytest.mark.parametrize(
    "url",
    [
        "file:///C:/private.txt",
        "http://localhost:8790",
        "javascript:alert(1)",
        "http://192.168.0.1/api/inventory",
        "http://user:password@example.test",
    ],
)
def test_navigation_is_not_private_file_or_local_api_bypass(settings, url):
    with bind_module_access(access("knowledge")), pytest.raises(PermissionError):
        enforce_tool_access("navegar_web", {"url": url}, settings=settings)


def test_all_registered_tools_have_explicit_policy(settings):
    with bind_module_access(access(*MODULE_ACCESS_NAMES)):
        for tool in tools.REGISTRO_FERRAMENTAS:
            assert tool_available(tool.nome) or tool.nome == "executar_codigo", tool.nome


def test_legacy_file_changed_by_old_version_does_not_replace_sqlite_records(settings):
    records = BusinessRecordService(settings=settings)
    saved = records.save_record("customers", "Kept in SQLite", {})
    records.data_file.write_text('{"records": []}', encoding="utf-8")
    for operation in (
        lambda: records.list_by_module("customers"),
        lambda: records.save_record("customers", "must not overwrite", {}),
        lambda: BusinessRecordService(settings=settings),
    ):
        with pytest.raises(RuntimeError, match="legado.*mudou"):
            operation()
    with connect(records.data_file) as connection:
        payload = connection.execute(
            "SELECT payload FROM business_records WHERE id = ?", (saved.id,)
        ).fetchone()[0]
    assert json.loads(payload)["title"] == "Kept in SQLite"


def test_parallel_legacy_migration_imports_each_record_once(settings):
    from concurrent.futures import ThreadPoolExecutor

    path = settings.data_dir / "business_records.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "records": [
                    {"id": "one", "module_id": "customers", "title": "Kept", "fields": {}},
                ]
            }
        )
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        services = list(pool.map(lambda _: BusinessRecordService(settings=settings), range(2)))
    assert [len(service.list_by_module("customers")) for service in services] == [1, 1]


def test_attachment_cannot_present_private_database_as_document(settings):
    from core.module_access_context import AttachmentConsent, prepare_ingress

    path = settings.memorias_file
    path.write_text("PRIVATE", encoding="utf-8")
    with pytest.raises(PermissionError, match="infraestrutura"):
        prepare_ingress(
            {
                "pergunta": "Resuma o anexo",
                "anexos": [(str(path), path.name)],
                "_attachment_consent": AttachmentConsent((str(path),)),
            },
            settings,
        )
    assert current_access() is None


def test_child_attachment_cannot_expand_parent_paths(settings):
    from core.module_access_context import prepare_ingress

    original = settings.base_dir / "original.txt"
    injected = settings.base_dir / "injected.txt"
    original.write_text("Selected by user")
    injected.write_text("Not selected")
    with (
        bind_module_access(access(attachments=(str(original),))),
        pytest.raises(PermissionError, match="DOCUMENTOS"),
    ):
        prepare_ingress(
            {"pergunta": "Resuma", "documentos_anexados": [{"caminho": str(injected)}]}, settings
        )


def test_document_background_job_preserves_current_grant(settings, monkeypatch):
    import threading

    from core.documents import DocumentLibraryService

    records = BusinessRecordService(settings=settings)
    library = DocumentLibraryService(settings=settings, record_service=records)
    finished = threading.Event()
    seen = []

    def observe(job_id):
        seen.append(current_access())
        finished.set()

    monkeypatch.setattr(library, "_run_job", observe)
    decision = access("knowledge")
    try:
        with bind_module_access(decision):
            library.submit_upload("selected.txt", b"text for indexing")
        assert finished.wait(2)
        assert seen == [decision]
        assert current_access() is None
    finally:
        library.shutdown()


def test_source_authorization_does_not_remove_write_confirmation(settings, monkeypatch):
    pending = SimpleNamespace(code="ABCD", tool="entrada_estoque", arguments={}, scope="scope")
    approval = Mock()
    approval.request.return_value = pending
    monkeypatch.setattr(tools, "get_tool_approval_store", lambda: approval)
    monkeypatch.setattr(tools, "approval_message", lambda _: "AUTORIZAR ABCD")
    with bind_module_access(access("inventory")):
        result = tools.executar_ferramenta(
            "entrada_estoque",
            {"item_id": "x", "quantidade": 1},
            require_approval=True,
            force_approval=True,
            approval_scope="scope",
        )
    assert result.error.code == ToolErrorCode.APPROVAL_REQUIRED
    approval.request.assert_called_once()


def test_cancellation_during_tool_is_not_reported_as_success(settings, monkeypatch):
    cancelled = False

    def operation():
        nonlocal cancelled
        cancelled = True
        return "finished tool result"

    fake = SimpleNamespace(funcao=operation, schema={"properties": {}, "required": []})
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: fake)
    with (
        bind_module_access(access()),
        bind_control(should_cancel=lambda: cancelled),
        pytest.raises(OperationCancelled),
    ):
        tools.executar_ferramenta("informacoes_sistema", {})
    assert current_access() is None


@pytest.mark.parametrize("folder", ["agent_workspaces/old", "chat_outputs"])
def test_document_grant_cannot_read_old_task_outputs(settings, folder):
    path = settings.data_dir / folder / "stock-private.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("private stock from previous turn")
    with (
        bind_module_access(access("knowledge")),
        pytest.raises(PermissionError, match="outra tarefa"),
    ):
        validate_agent_path(path, settings=settings)


def test_open_browser_rechecks_dns_without_opening_private_target(settings, monkeypatch):
    import webbrowser

    from core.network_security import UnsafeNetworkTargetError

    opener = Mock()
    monkeypatch.setattr(webbrowser, "open", opener)
    monkeypatch.setattr(
        "core.network_security.validate_public_http_url",
        Mock(side_effect=UnsafeNetworkTargetError("private DNS result")),
    )
    with bind_module_access(access()), pytest.raises(PermissionError, match="private DNS"):
        tools._abrir_url("https://public-looking.example.test")
    opener.assert_not_called()


def test_document_tool_supports_configured_data_root_outside_project(settings, tmp_path):
    settings.base_dir = tmp_path / "project"
    path = settings.data_dir / "documents" / "files" / "allowed.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("Explicit document source", encoding="utf-8")
    with bind_module_access(access("knowledge")):
        result = tools.executar_ferramenta("ler_arquivo", {"caminho": str(path)})
    assert result.ok and "Explicit document source" in str(result)
