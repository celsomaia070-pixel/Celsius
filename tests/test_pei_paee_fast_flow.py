"""Regression tests for safe, model-free PEI/PAEE transfer and saved retries."""

from pathlib import Path
from types import SimpleNamespace

from docx import Document

from ai.task_runtime import _matching_paused_task
from core.agent_tasks import AgentTaskStore
from core.document_pipeline import _ask_llm, fill_from_sources


def _pei(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("ALUNO: Ana Exemplo")
    doc.add_paragraph("DATA NASC: 07/01/2017")
    doc.add_paragraph("TURMA: 4º ano A")
    doc.add_paragraph("PROF.: Beatriz")
    doc.add_paragraph("PEI PLANO DE ENSINO INDIVIDUALIZADO - 2026")
    table = doc.add_table(rows=4, cols=7)
    for col, text in enumerate(
        (
            "OBJETIVOS DE ENSINO",
            "ESTRATÉGIA",
            "RECURSO",
            "FREQUÊNCIA",
            "Realiza sem ajuda",
            "Realiza com ajuda",
            "Não realiza",
        )
    ):
        table.cell(0, col).text = text
    for col, text in enumerate(
        (
            "Objetivos",
            "Estratégia",
            "Recurso",
            "Frequência",
            "Realiza sem ajuda",
            "Realiza com ajuda",
            "Não realiza",
        )
    ):
        table.cell(1, col).text = text
    for row, objective, strategy, resource, frequency in (
        (2, "Identificar as vogais", "Consciência fonológica", "Letras móveis", "Diariamente"),
        (3, "Tracejar letras", "Coordenação motora", "Atividades impressas", "2x na semana"),
    ):
        for col, text in enumerate((objective, strategy, resource, frequency, "", "X", "")):
            table.cell(row, col).text = text
    doc.save(path)
    return path


def _paee(path: Path) -> Path:
    doc = Document()
    doc.add_paragraph("PLANO DE ATENDIMENTO EDUCACIONAL ESPECIALIZADO - PAEE")
    table = doc.add_table(rows=13, cols=2)
    labels = {
        0: "Nome da criança:",
        1: "Data de nascimento:",
        2: "Professor do Regular",
        3: "Laudo:",
        4: "Competências Cognitivas:",
        5: "Objetivos",
        8: "Competências Motoras:",
        9: "Objetivos",
        11: "Avaliação e Monitoramento:",
    }
    for index, text in labels.items():
        table.cell(index, 0).text = text
    doc.save(path)
    return path


def test_pei_to_paee_fills_explicit_information_without_llm(tmp_path):
    pei = _pei(tmp_path / "PEI.docx")
    paee = _paee(tmp_path / "PAEE.docx")
    result = fill_from_sources(paee, [pei], tmp_path / "saida.docx", use_llm=False)
    assert result["written"] is True
    assert result["educational_evidence"]
    assert "write" in result["timings_ms"]
    rows = Document(result["output"]).tables[0].rows
    assert "Ana Exemplo" in rows[0].cells[1].text
    assert "07/01/2017" in rows[1].cells[1].text
    assert "Beatriz" in rows[2].cells[1].text
    assert rows[3].cells[1].text == ""
    assert "Identificar as vogais" in rows[6].cells[0].text
    assert "Letras móveis" in rows[6].cells[1].text
    assert "Tracejar letras" in rows[10].cells[0].text
    assert "Realiza com ajuda" in rows[12].cells[0].text
    assert _paee is not None
    assert Document(paee).tables[0].rows[6].cells[0].text == ""


def test_no_transfer_to_non_paee_template(tmp_path):
    source = _pei(tmp_path / "pei.docx")
    other = tmp_path / "modelo.docx"
    doc = Document()
    doc.add_paragraph("Laudo escolar")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Nome da criança:"
    doc.save(other)
    result = fill_from_sources(other, [source], tmp_path / "saida.docx", use_llm=False)
    assert result["written"]
    assert result["educational_evidence"] == []
    assert not result["educational_transfer"]


def test_retry_reuses_only_same_paused_task_and_same_input_bytes(tmp_path):
    store = AgentTaskStore(tmp_path / "data" / "agent_tasks.db")
    original = _pei(tmp_path / "primeiro.docx")
    duplicate = tmp_path / "segundo.docx"
    duplicate.write_bytes(original.read_bytes())
    objective = "Preencha o PAEE"
    task = store.create(
        "owner:thread",
        {
            "pergunta": objective,
            "documentos_anexados": [{"nome": "PEI.docx", "caminho": str(original)}],
        },
        mode="documentos",
    )
    task["status"] = "paused"
    store.save(task)
    files = [{"nome": "PEI.docx", "caminho": str(duplicate)}]
    matched = _matching_paused_task(store, "owner:thread", objective, "documentos", files)
    assert matched and matched["id"] == task["id"]
    assert _matching_paused_task(store, "other:thread", objective, "documentos", files) is None
    duplicate.write_bytes(b"different")
    assert _matching_paused_task(store, "owner:thread", objective, "documentos", files) is None


def test_qwen_json_parser_accepts_fenced_object_with_extra_prose(monkeypatch):
    import core.model_router as router

    result = (
        "Resposta:\\n```json\\n"
        '{"mapeamentos":[{"destino":"Observações:",'
        '"origem":"anotacao","confianca":0.95}]}'
        "\\n```\\nFim."
    )
    model = SimpleNamespace(
        is_healthy=lambda: True,
        create_chat_completion=lambda **kwargs: {"choices": [{"message": {"content": result}}]},
    )
    monkeypatch.setattr(
        router,
        "get_multi_model_manager",
        lambda: SimpleNamespace(main_manager=model),
    )
    proposals, error = _ask_llm(
        [SimpleNamespace(label="Observações:", kind="text", options=())],
        {"anotacao": "Apoio visual"},
    )
    assert error == ""
    assert proposals["Observações:"]["origem"] == "anotacao"
