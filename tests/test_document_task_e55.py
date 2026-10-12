"""E5.5: acceptance and fail-closed cases for evidence-bound ten-question PDFs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ai.task_runtime import TaskSession
from core.agent_artifacts import verify_task
from core.agent_tasks import AgentTaskStore
from core.document_task_evidence import requests_pdf_exam, validate_pdf_exam
from core.settings import Settings

PROMPT = "TAREFA: Acesse documentos e gere uma prova de 10 questões do PDF de lógica."


def make_pdf(path: Path, *, topic: str = "conjuncao") -> Path:
    writer = PdfWriter()
    for start in (1, 6):
        page = writer.add_blank_page(width=595, height=842)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        lines = [f"Matematica: tabela verdade da {topic} proposicional."]
        lines += [
            f"Pergunta {i:02d}: {topic} logica e raciocinio." for i in range(start, start + 5)
        ]
        stream = DecodedStreamObject()
        stream.set_data(
            (
                "BT /F1 12 Tf 72 740 Td "
                + " ".join(f"({line}) Tj 0 -18 Td" for line in lines)
                + " ET"
            ).encode("ascii")
        )
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)
    return path


def make_exam(path: Path, count: int = 10, *, topic: str = "conjuncao") -> Path:
    doc = Document()
    for number in range(1, count + 1):
        doc.add_paragraph(f"Questão {number}: Explique a tabela verdade da {topic} proposicional.")
    doc.save(path)
    return path


@pytest.fixture
def case(tmp_path):
    settings = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        memorias_file=tmp_path / "memory.json",
    )
    settings.security.allowed_file_roots = [str(tmp_path)]
    store = AgentTaskStore(settings.data_dir / "tasks.db")
    task = store.create("test:documents", {"pergunta": PROMPT})
    source = make_pdf(tmp_path / "logic.pdf")
    output = make_exam(Path(task["workspace"]) / "exam.docx")
    task["steps"] = [
        {
            "tool": "ler_arquivo",
            "status": "succeeded",
            "arguments": {"caminho": str(source)},
            "result": "Matematica: tabela verdade da conjuncao",
        },
        {
            "tool": "gerar_documento_local",
            "status": "succeeded",
            "result": json.dumps({"written": True, "output": str(output), "format": "docx"}),
        },
    ]
    return settings, store, task, source, output


def validation(case):
    settings, _, task, _, _ = case
    report = verify_task(task, settings.data_dir)
    return validate_pdf_exam(task, report, settings=settings)


def test_ten_question_proof_includes_source_hash_and_two_pages(case):
    _, store, task, source, output = case
    report = validation(case)
    assert report["passed"] is True, report
    assert report["question_count"] == 10
    assert report["source"] == {
        "path": str(source.resolve()),
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "pages": 2,
    }
    assert report["output"] == str(output)
    assert "conjuncao" in report["shared_source_terms"]
    assert TaskSession(store, task, settings=case[0]).finish("Prova concluida") is True
    saved = store.get(task["id"], task["scope"])
    assert saved["verification"]["pdf_exam"]["passed"] is True


def test_missing_read_denies_completion_even_if_docx_exists(case):
    _, store, task, _, _ = case
    task["steps"] = task["steps"][1:]
    assert TaskSession(store, task, settings=case[0]).finish("Pronto") is False
    saved = store.get(task["id"], task["scope"])
    assert saved["status"] == "failed"
    assert saved["result"] == ""
    assert "leitura confirmada" in saved["error"]


@pytest.mark.parametrize("count", [0, 8, 9, 11])
def test_wrong_question_count_fails(case, count):
    _, store, task, _, output = case
    make_exam(output, count)
    assert TaskSession(store, task, settings=case[0]).finish("Pronto") is False
    assert "exatamente 10" in store.get(task["id"], task["scope"])["error"]


def test_duplicate_numbers_fail_even_when_there_are_ten(case):
    _, _, task, _, output = case
    doc = Document()
    for number in range(1, 11):
        doc.add_paragraph(
            f"Questão {1 if number == 10 else number}: Explique a tabela verdade da conjuncao."
        )
    doc.save(output)
    assert not validation(case)["passed"]


def test_multiple_sources_are_ambiguous(case, tmp_path):
    _, _, task, _, _ = case
    second = make_pdf(tmp_path / "different.pdf", topic="disjuncao")
    task["steps"].insert(
        1,
        {
            "tool": "processar_arquivo",
            "status": "succeeded",
            "arguments": {"caminho": str(second)},
            "result": "disjuncao proposicional",
        },
    )
    assert "unico PDF" in validation(case)["problems"][0]


def test_wrong_topic_or_empty_pdf_cannot_claim_evidence(case):
    _, _, task, source, _ = case
    make_pdf(source, topic="fotossintese")
    assert not validation(case)["passed"]
    assert "vinculo textual" in validation(case)["problems"][0]


def test_modified_authorized_pdf_is_rejected(case):
    _, _, task, source, _ = case
    task["authorization"] = {
        "version": 1,
        "scope": task["scope"],
        "modules": ["knowledge"],
        "files": [{"path": str(source.resolve()), "sha256": "0" * 64}],
    }
    assert "mudou" in validation(case)["problems"][0]


def test_no_permission_knowledge_rejects(case):
    _, _, task, _, _ = case
    task["authorization"] = {"modules": ["memory"], "files": []}
    assert "autorizacao" in validation(case)["problems"][0]


def test_lying_export_result_is_rejected(case):
    _, _, task, _, output = case
    task["steps"][1]["result"] = json.dumps({"written": False, "output": str(output)})
    assert "Nenhum documento final" in validation(case)["problems"][0]


def test_requested_filename_that_does_not_match_topic_is_rejected(case):
    _, _, task, _, _ = case
    task["steps"][0]["requested_arguments"] = {
        "caminho": str(Path(task["workspace"]) / "manual_de_quimica.pdf")
    }
    assert "nome do PDF" in validation(case)["problems"][0]


def test_other_objectives_do_not_trigger_strict_exam_gate():
    assert requests_pdf_exam({"objective": PROMPT})
    assert not requests_pdf_exam({"objective": "Resuma o PDF em dez linhas"})
    assert not requests_pdf_exam({"objective": "Gere um relatório em DOCX"})
    assert not requests_pdf_exam({"objective": "Gere uma prova de 10 questões sem PDF"})


def test_correct_resolved_source_filename_matches_requested_topic(case):
    _, _, task, _, _ = case
    task["steps"][0]["requested_arguments"] = {
        "caminho": str(Path(task["workspace"]) / "logica.pdf")
    }
    assert validation(case)["passed"] is True


def test_empty_scanned_pdf_cannot_satisfy_read_requirement(case):
    _, _, _, source, _ = case
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.write(source)
    report = validation(case)
    assert not report["passed"]
    assert "sem texto" in report["problems"][0]


def test_pdf_mutated_during_parsing_is_rejected(case, monkeypatch):
    import core.document_task_evidence as evidence

    _, _, _, source, _ = case
    original = evidence._source_text

    def mutate(path):
        result = original(path)
        path.write_bytes(path.read_bytes() + b"\n%changed during parsing")
        return result

    monkeypatch.setattr(evidence, "_source_text", mutate)
    assert "alterado durante a leitura" in validation(case)["problems"][0]


def test_successful_read_with_error_result_is_not_evidence(case):
    _, _, task, _, _ = case
    task["steps"][0]["result"] = "Erro ao abrir arquivo."
    assert "leitura confirmada" in validation(case)["problems"][0]


def test_output_changed_after_artifact_inventory_is_rejected(case):
    settings, _, task, _, output = case
    verified = verify_task(task, settings.data_dir)
    document = Document(output)
    document.add_paragraph("Novo conteudo apos verificacao.")
    document.save(output)
    report = validate_pdf_exam(task, verified, settings=settings)
    assert not report["passed"]
    assert "alterado" in report["problems"][0]


def test_numbered_questions_without_label_are_accepted(case):
    _, store, task, _, output = case
    doc = Document()
    for number in range(1, 11):
        doc.add_paragraph(f"{number}. Explique a tabela verdade da conjuncao proposicional.")
    doc.save(output)
    report = validation(case)
    assert report["passed"], report
    assert TaskSession(store, task, settings=case[0]).finish("Arquivo gerado") is True
    saved = store.get(task["id"], task["scope"])
    assert "### Conteúdo do documento gerado" in saved["result"]
    assert "10. Explique" in saved["result"]


def test_numbered_questions_duplicate_is_rejected(case):
    _, _, task, _, output = case
    doc = Document()
    for number in range(1, 11):
        doc.add_paragraph(
            f"{1 if number == 10 else number}. Explique a tabela verdade da conjuncao proposicional."
        )
    doc.save(output)
    assert not validation(case)["passed"]


def test_preview_refuses_unverified_tool_paths(case, tmp_path):
    from core.document_task_evidence import verified_document_preview

    settings, _, task, _, output = case
    verification = verify_task(task, settings.data_dir)
    assert "Questão 10" in verified_document_preview(task, verification)
    task["steps"][1]["result"] = json.dumps(
        {
            "written": True,
            "output": str(tmp_path / "fake.docx"),
        }
    )
    assert verified_document_preview(task, verification) == ""
    task["steps"][1]["result"] = json.dumps({"written": True, "output": str(output)})
    output.write_bytes(output.read_bytes() + b"\nchanged")
    assert verified_document_preview(task, verification) == ""
