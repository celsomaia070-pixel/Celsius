"""Listagem usa arquivos reais de teste e nunca infere pessoas pelo LLM."""

import io
from types import SimpleNamespace

import pytest

from core.document_students import student_evidence, student_name
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.module_access import decide_module_access, parse_module_access
from core.module_access_context import bind_module_access
from core.resource_access import Principal, bind_principal
from core.settings import Settings


def docx_bytes(*lines, roster=False):
    from docx import Document

    document = Document()
    for line in lines:
        document.add_paragraph(line)
    if roster:
        table = document.add_table(rows=3, cols=2)
        for row, values in zip(
            table.rows,
            [("Nome do aluno", "Turma"), ("Ana Exemplo", "A"), ("Beto Exemplo", "B")],
            strict=True,
        ):
            for cell, value in zip(row.cells, values, strict=True):
                cell.text = value
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


@pytest.fixture
def library(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.memory.auto_extract_facts = False
    monkeypatch.setattr("core.settings._settings", settings)
    records = BusinessRecordService(
        settings=settings, data_file=settings.data_dir / "business_records.json"
    )
    service = DocumentLibraryService(
        settings=settings, record_service=records, rag_service=SimpleNamespace()
    )
    yield service
    service.shutdown()


def access(module="DOCUMENTOS"):
    return decide_module_access(
        parse_module_access(f"ACESSE {module}: liste todos os alunos registrados"),
        permitted_modules=["knowledge", "agenda"],
        scope="test",
    )


def test_whole_library_deduplicates_and_keeps_sources_without_rag(library):
    library._create_pending_record(
        "primeiro.docx",
        docx_bytes("Nome da criança: Ana Exemplo", "Nome da professora: Maria Docente"),
    )
    library._create_pending_record("outro.docx", docx_bytes("Aluno: ANA EXEMPLO"))
    library._create_pending_record("ultimo.docx", docx_bytes(roster=True))
    with bind_module_access(access()):
        result = library.list_students()
    assert "(2)" in result and "Ana Exemplo" in result and "Beto Exemplo" in result
    assert "Maria Docente" not in result and "**Turma**" not in result
    assert all(name in result for name in ("primeiro.docx", "outro.docx", "ultimo.docx"))
    assert "Verificados: 3 de 3" in result
    assert "Consulta parcial" not in result


def test_missing_file_keeps_partial_coverage_and_does_not_invent_from_title(library):
    first = library._create_pending_record("relatorio.docx", docx_bytes("Aluno: Beto Exemplo"))
    missing = library._create_pending_record(
        "Nome Inventado.docx", docx_bytes("Aluno: Ana Exemplo")
    )
    library._record_path(missing).unlink()
    with bind_module_access(access()):
        result = library.list_students()
    assert "Beto Exemplo" in result and "**Ana Exemplo**" not in result
    assert "**Nome Inventado**" not in result
    assert "Verificados: 1 de 2" in result and "Consulta parcial" in result
    assert first.id


def test_blank_form_does_not_turn_other_labels_into_students(library):
    from docx import Document

    document = Document()
    table = document.add_table(rows=3, cols=2)
    for row, values in zip(
        table.rows,
        [
            ("Nome da criança", ""),
            ("Data de nascimento", "01/01/2015"),
            ("Responsável", "Maria Docente"),
        ],
        strict=True,
    ):
        for cell, value in zip(row.cells, values, strict=True):
            cell.text = value
    output = io.BytesIO()
    document.save(output)
    library._create_pending_record("modelo.docx", output.getvalue())
    with bind_module_access(access()):
        result = library.list_students()
    assert "Não identifiquei nomes" in result
    assert "**Maria Docente**" not in result and "**Data de nascimento**" not in result
    assert "não comprova ausência" in result


def test_account_and_module_isolation(library):
    with bind_principal(Principal(id="other", permissions=(("knowledge", ("read", "write")),))):
        library._create_pending_record("outra-conta.docx", docx_bytes("Aluno: Ana Exemplo"))
    with bind_module_access(access()):
        result = library.list_students()
        assert "Ana Exemplo" not in result and "outra-conta" not in result
        assert "Verificados: 0 de 0" in result
    denied = decide_module_access(
        parse_module_access("acesse AGENDA e liste os compromissos"),
        permitted_modules=["agenda"],
        scope="test",
    )
    with bind_module_access(denied), pytest.raises(PermissionError):
        library.list_students()


def test_real_pdf_and_odt_student_fields(tmp_path):
    from fpdf import FPDF
    from odf.opendocument import OpenDocumentText
    from odf.text import P

    pdf = tmp_path / "aluno.pdf"
    c = FPDF()
    c.add_page()
    c.set_font("Helvetica", size=12)
    c.text(10, 20, "Nome do aluno: Beto Exemplo")
    c.output(str(pdf))
    assert [n for n, _ in student_evidence(pdf)] == ["Beto Exemplo"]
    odt = tmp_path / "aluno.odt"
    document = OpenDocumentText()
    document.text.addElement(P(text="Nome da criança: Ana Exemplo"))
    document.text.addElement(P(text="Nome da professora: Maria Docente"))
    document.save(str(odt))
    assert [n for n, _ in student_evidence(odt)] == ["Ana Exemplo"]


@pytest.mark.parametrize(
    "value", ["_______", "Nome do aluno", "{{nome}}", "Turma", "01/01/2015", "<tool_call>"]
)
def test_placeholders_and_non_names_are_not_students(value):
    assert student_name(value) is None


def test_engine_exact_request_never_loads_model_or_embeddings(library, monkeypatch):
    import ai.engine as engine
    from core.turn_routing import plan_turn, resolve_turn_mode

    library._create_pending_record("aluno.docx", docx_bytes("Aluno: Beto Exemplo"))
    monkeypatch.setattr("core.documents.get_document_library_service", lambda: library)
    monkeypatch.setattr(engine, "get_settings", lambda: library.settings)
    monkeypatch.setattr(engine, "loop_react", lambda *_a, **_k: pytest.fail("ReAct"))
    monkeypatch.setattr(
        "ai.general_response.answer_general", lambda *_a, **_k: pytest.fail("Modelo")
    )
    decision = access()
    plan = plan_turn(decision.request.command, access=decision)
    assert plan.skips_model(resolve_turn_mode(plan))
    assert not plan.independent_read("documentos")
    with bind_module_access(decision):
        result = engine.gerar_resposta(
            {
                "pergunta": decision.request.command,
                "agent_mode": "documentos",
                "historico": [
                    {"role": "assistant", "content": "Não há alunos e não tenho acesso."}
                ],
            }
        )
    assert "Beto Exemplo" in result and "aluno.docx" in result


def test_query_without_access_is_denied_before_loading_model(library, monkeypatch):
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub

    def forbidden(*_a, **_k):
        pytest.fail("Faltou autorização para ler documentos")

    chat = ChatCoordinator(
        settings=library.settings,
        event_hub=EventHub(),
        responder=forbidden,
        ensure_model_ready=forbidden,
    )
    try:
        result = chat.submit(message="liste todos os alunos registrados")
        assert "Sem permissão" in result["response"] and "DOCUMENTOS" in result["response"]
    finally:
        chat.shutdown()


def test_xlsx_roster_reads_all_students_and_never_lists_headers(tmp_path):
    from openpyxl import Workbook

    path = tmp_path / "alunos.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Nome do aluno", "Matrícula"])
    sheet.append(["Ana Exemplo", "123"])
    sheet.append(["Beto Exemplo", "456"])
    workbook.save(path)
    workbook.close()
    assert {name for name, _ in student_evidence(path)} == {"Ana Exemplo", "Beto Exemplo"}


def test_cancel_during_extraction_does_not_publish_partial_list(library, monkeypatch):
    import threading
    import core.document_students as students
    from core.operation_control import OperationCancelled, bind_control

    library._create_pending_record("aluno.docx", docx_bytes("Aluno: Ana Exemplo"))
    cancelled = threading.Event()
    original = students.student_evidence

    def extract(path):
        result = original(path)
        cancelled.set()
        return result

    monkeypatch.setattr(students, "student_evidence", extract)
    with (
        bind_module_access(access()),
        bind_control(cancelled.is_set),
        pytest.raises(OperationCancelled),
    ):
        library.list_students()


def test_changing_source_during_read_discards_unverified_names(library, monkeypatch):
    import core.document_students as students

    library._create_pending_record("aluno.docx", docx_bytes("Aluno: Ana Exemplo"))

    def replace(path):
        path.write_bytes(docx_bytes("Aluno: Beto Exemplo"))
        return [("Ana Exemplo", "paragraph:0")]

    monkeypatch.setattr(students, "student_evidence", replace)
    with bind_module_access(access()):
        result = library.list_students()
    assert "**Ana Exemplo**" not in result and "**Beto Exemplo**" not in result
    assert "Consulta parcial" in result and "Verificados: 0 de 1" in result


@pytest.mark.parametrize(
    "question,format_",
    [
        ("faça um relatorio com as informações de cada aluno", "docx"),
        ("TAREFA: Gere um relatório em PDF dos alunos registrados.", "pdf"),
        ("Crie um relatório sobre todos os alunos em Word", "docx"),
    ],
)
def test_student_report_routes_new_artifact_without_template(question, format_):
    from core.direct_actions import student_report_arguments
    from core.turn_routing import plan_turn, resolve_turn_mode

    assert student_report_arguments(question) == {"formato": format_}
    denied = decide_module_access(
        parse_module_access(question), permitted_modules=["knowledge"], scope="same-chat"
    )
    assert denied.missing_modules == {"knowledge"}
    assert "ACESSE DOCUMENTOS:" in denied.denial
    allowed = decide_module_access(
        parse_module_access(f"ACESSE DOCUMENTOS: {question}"),
        permitted_modules=["knowledge"],
        scope="same-chat",
    )
    assert not allowed.denial
    plan = plan_turn(allowed.request.command, access=allowed)
    assert plan.path == "student_report"
    assert plan.arguments == {"formato": format_}
    assert plan.skips_model(resolve_turn_mode(plan))
    assert not plan.independent_read("documentos")


@pytest.mark.parametrize(
    "question",
    [
        "Como gerar um relatório de alunos?",
        "Crie um relatório fictício sobre alunos",
        "Gere um relatório dos alunos e envie por email",
        "Faça um relatório dos alunos do segundo ano",
        "Preencha o modelo de relatório dos alunos",
        "Gere um relatório do aluno Pedro",
    ],
)
def test_student_shortcut_never_drops_filters_or_compound_actions(question):
    from core.direct_actions import student_report_arguments

    assert student_report_arguments(question) is None


def test_followup_does_not_reuse_previous_turn_permission(library):
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub

    def forbidden(*_args, **_kwargs):
        pytest.fail("Nova leitura não autorizada ou carregamento do modelo")

    chat = ChatCoordinator(
        settings=library.settings,
        event_hub=EventHub(),
        responder=forbidden,
        ensure_model_ready=forbidden,
    )
    try:
        with bind_module_access(access()):
            result = chat.submit(message="faça um relatorio com as informações de cada aluno")
        response = result["response"]
        assert "Sem permissão" in response and "ACESSE DOCUMENTOS:" in response
        assert "formulario" not in response.lower() and "caminho" not in response.lower()
    finally:
        chat.shutdown()


@pytest.mark.parametrize("format_", ["docx", "pdf"])
def test_authorized_report_is_real_download_with_sources_and_no_model(
    library, monkeypatch, format_
):
    import ai.engine as engine
    from core.chat_outputs import OutputAttachmentStore, collect_outputs
    from core.document_task_evidence import read_document_output

    library._create_pending_record(
        "fonte-ana.docx",
        docx_bytes("Aluno: Ana Exemplo", "Turma: Primeiro B", "Evolução: Avanço em leitura"),
    )
    library._create_pending_record(
        "fonte-beto.docx",
        docx_bytes("Aluno: Beto Exemplo", "Turma: Segundo A", "Objetivo: Trabalhar frações"),
    )
    with bind_principal(Principal(id="other", permissions=(("knowledge", ("read", "write")),))):
        library._create_pending_record("segredo.docx", docx_bytes("Aluno: Outro Estudante"))
    monkeypatch.setattr("core.documents.get_document_library_service", lambda: library)
    monkeypatch.setattr(engine, "loop_react", lambda *_a, **_k: pytest.fail("ReAct/modelo"))
    store = OutputAttachmentStore(
        library.settings.data_dir / "test_outputs", {".docx", ".pdf"}, 5_000_000
    )
    decision = decide_module_access(
        parse_module_access(
            f"ACESSE DOCUMENTOS: faça um relatório com as informações de cada aluno em {format_}"
        ),
        permitted_modules=["knowledge"],
        scope="test",
    )
    reader = Principal(id="local", role="operator", permissions=(("knowledge", ("read",)),))
    with bind_principal(reader), bind_module_access(decision), collect_outputs(store) as outputs:
        reply = engine.gerar_resposta(
            {"pergunta": decision.request.command, "agent_mode": "documentos"}
        )
    assert "2 aluno(s)" in reply and "Arquivo para download" in reply
    assert "written" not in reply and "formulario" not in reply
    assert len(outputs) == 1
    artifact = store.get(outputs[0]["id"])
    text = read_document_output(artifact.path)
    assert all(
        x in text
        for x in (
            "Ana Exemplo",
            "Beto Exemplo",
            "Primeiro B",
            "Segundo A",
            "fonte-ana.docx",
            "fonte-beto.docx",
        )
    )
    assert "Outro Estudante" not in text and "segredo" not in text
    assert artifact.path.suffix == f".{format_}"


def test_report_preserves_source_divergences_and_keeps_roster_data_shared(library):
    from core.document_student_report import build_student_report

    library._create_pending_record(
        "Beto Exemplo.docx", docx_bytes("Aluno: Ana Exemplo", "Idade: 10")
    )
    library._create_pending_record(
        "outra-epoca.docx", docx_bytes("Aluno: Ana Exemplo", "Idade: 11")
    )
    library._create_pending_record(
        "turma.docx", docx_bytes("Observação: Texto coletivo", roster=True)
    )
    with bind_module_access(access()):
        text, count, partial = build_student_report(library)
    assert count == 2 and not partial
    assert "Idade: 10" in text and "Idade: 11" in text
    assert text.index("## Ana Exemplo") < text.index("### Fonte: Beto Exemplo.docx")
    assert text.index("## Fontes com vários alunos") < text.index("Observação: Texto coletivo")
    assert "atribuídos automaticamente" in text


def test_report_empty_or_cancelled_never_calls_generator(library, monkeypatch):
    from ai.tools import _tool_gerar_relatorio_alunos_documentos
    from core.operation_control import OperationCancelled, bind_control

    monkeypatch.setattr("core.documents.get_document_library_service", lambda: library)
    monkeypatch.setattr(
        "ai.tools._tool_gerar_documento_local", lambda *_a: pytest.fail("Não deve criar arquivo")
    )
    with bind_module_access(access()), pytest.raises(ValueError, match="Nenhum relatório"):
        _tool_gerar_relatorio_alunos_documentos()
    with (
        bind_module_access(access()),
        bind_control(lambda: True),
        pytest.raises(OperationCancelled),
    ):
        _tool_gerar_relatorio_alunos_documentos()


def test_report_limit_is_explicit_instead_of_silent_truncation(library, monkeypatch):
    from core.document_student_report import build_student_report

    library._create_pending_record("extenso.docx", docx_bytes("Aluno: Ana Exemplo"))
    monkeypatch.setattr("core.document_student_report._source_text", lambda _: "x" * 65_000)
    with bind_module_access(access()):
        text, count, partial = build_student_report(library)
    assert count == 1 and partial
    assert "texto não incluído" in text and "divida o relatório por aluno" in text
