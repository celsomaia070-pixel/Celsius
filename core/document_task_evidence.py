"""E5.5: deterministic, bounded evidence gate for PDF-based ten-question exams.

This is a *structural* gate, not a model-based claim that answers are correct.
Only successful tool actions and files with verified bytes can complete the task.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from core.message_intent import normalize_text

_MAX_SOURCE_BYTES = 64 * 1024 * 1024
_MAX_SOURCE_PAGES = 150
_MAX_OUTPUT_BYTES = 16 * 1024 * 1024
_QUESTION = re.compile(r"(?im)^\s*(?:(?:quest[aã]o|pergunta)\s+)?0*([1-9][0-9]?)\s*[:.)\-]\s*\S")
_STOP = frozenset(
    [
        "como",
        "qual",
        "quais",
        "quem",
        "onde",
        "quando",
        "pelo",
        "pela",
        "para",
        "sobre",
        "entre",
        "cada",
        "uma",
        "umas",
        "um",
        "uns",
        "com",
        "dos",
        "das",
        "nos",
        "nas",
        "aos",
        "ser",
        "estar",
        "essa",
        "esse",
        "esta",
        "questao",
        "questoes",
        "pergunta",
        "perguntas",
        "prova",
        "avalie",
        "responda",
        "explique",
        "considere",
        "assinale",
        "alternativa",
        "alternativas",
        "marque",
        "correto",
        "correta",
        "universitario",
        "universidade",
        "estudante",
        "celsius",
        "documento",
        "matematica",
        "discreta",
    ]
)


def requests_pdf_exam(task: dict) -> bool:
    objective = normalize_text(str(task.get("objective") or ""))
    return bool(
        not re.search(r"\b(?:sem|nao (?:use|quero|inclua))\s+(?:um |o )?pdf\b", objective)
        and "pdf" in objective.split()
        and re.search(r"\b(?:prova|avaliacao|questionario)\b", objective)
        and re.search(r"\b(?:10|dez)\s+(?:questoes|perguntas)\b", objective)
        and re.search(r"\b(?:gere|gerar|crie|criar|elabore|monte|prepare|produza)\b", objective)
    )


def read_document_output(path: Path) -> str:
    if path.suffix.lower() == ".docx":
        from docx import Document

        document = Document(str(path))
        lines = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                lines.extend(cell.text for cell in row.cells)
        return "\n".join(lines)
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        return "\n".join((page.extract_text() or "") for page in reader.pages[:150])
    return ""


def _source_text(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader

    reader = PdfReader(path)
    count = len(reader.pages)
    if count == 0 or count > _MAX_SOURCE_PAGES:
        raise ValueError("PDF vazio ou acima do limite de 150 paginas para este verificador.")
    return "\n".join(page.extract_text() or "" for page in reader.pages), count


def _terms(text: str) -> set[str]:
    return {
        token
        for token in normalize_text(text).split()
        if len(token) >= 4 and not token.isdigit() and token not in _STOP
    }


def validate_pdf_exam(task: dict, verification: dict, *, settings=None) -> dict:
    """Require one readable PDF and one valid ten-question deliverable.

    A completed status here proves which bytes were read and structural/lexical
    relation, **not** that every question is pedagogically or factually correct.
    """
    report: dict = {
        "checked": True,
        "passed": False,
        "source": None,
        "output": None,
        "question_count": 0,
        "limitations": "Sem validacao semantica das 10 questoes por modelo real.",
        "problems": [],
    }
    problems = report["problems"]
    auth = task.get("authorization")
    if auth and "knowledge" not in auth.get("modules", ()):
        problems.append("Faltou autorizacao de documentos para esta tarefa.")
        return report
    pdf_reads = []
    for step in task.get("steps", []):
        if step.get("status") != "succeeded" or step.get("tool") not in {
            "ler_arquivo",
            "processar_arquivo",
        }:
            continue
        args = step.get("arguments") or {}
        raw = args.get("caminho") if isinstance(args, dict) else None
        if not isinstance(raw, str) or not raw.lower().endswith(".pdf"):
            continue
        result = str(step.get("result") or "").strip()
        if not result or result.casefold().startswith(("erro", "falha")):
            continue
        pdf_reads.append((Path(raw), step))
    unique = {str(path): (path, step) for path, step in pdf_reads}
    if len(unique) != 1:
        problems.append(
            "A tarefa exige leitura confirmada de um unico PDF. "
            "Selecione explicitamente a fonte quando houver mais de um documento."
        )
        return report
    source, read_step = next(iter(unique.values()))
    try:
        from core.file_security import validate_agent_path

        source = validate_agent_path(source, settings=settings)
        if source.suffix.lower() != ".pdf" or source.stat().st_size > _MAX_SOURCE_BYTES:
            raise ValueError("PDF fora do formato/tamanho verificavel.")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        text, pages = _source_text(source)
        if not text.strip():
            raise ValueError("PDF sem texto extraivel; precisa de OCR/revisao humana.")
        if digest != hashlib.sha256(source.read_bytes()).hexdigest():
            raise ValueError("PDF alterado durante a leitura; evidencias invalidadas.")
        if auth:
            saved = [
                item.get("sha256")
                for item in auth.get("files", ())
                if isinstance(item, dict) and item.get("path") == str(source)
            ]
            if saved and (len(saved) != 1 or saved[0] != digest):
                raise ValueError("O PDF mudou desde a autorizacao registrada.")
        requested = read_step.get("requested_arguments") or {}
        if isinstance(requested, dict) and requested.get("caminho"):
            original = Path(str(requested["caminho"])).stem.replace("_", " ")
            ignored = {"arquivo", "documento", "material", "apostila", "aula", "pdf"}
            title = {
                token
                for token in normalize_text(original).split()
                if len(token) >= 4 and token not in ignored
            }
            objective_terms = set(normalize_text(str(task.get("objective") or "")).split())
            if title and not title <= objective_terms:
                raise ValueError("O nome do PDF resolvido nao corresponde ao pedido.")
    except Exception as exc:
        # Parser failures are not evidence; never declare an unreadable PDF verified.
        problems.append(f"Fonte PDF nao verificada: {type(exc).__name__}: {exc}")
        return report
    report["source"] = {"path": str(source), "sha256": digest, "pages": pages}

    outputs = []
    verified = {
        item.get("path"): item
        for item in verification.get("artifacts", [])
        if isinstance(item, dict)
    }
    for step in task.get("steps", []):
        if step.get("tool") != "gerar_documento_local" or step.get("status") != "succeeded":
            continue
        try:
            result, _ = json.JSONDecoder().raw_decode(str(step.get("result") or "").lstrip())
        except (TypeError, ValueError):
            continue
        if not isinstance(result, dict) or result.get("written") is not True:
            continue
        path = result.get("output")
        if isinstance(path, str) and path in verified:
            outputs.append((Path(path), verified[path]))
    if len(outputs) != 1:
        problems.append("Nenhum documento final unico e verificavel foi gerado para a prova.")
        return report
    output, artifact = outputs[0]
    try:
        if (
            not output.is_file()
            or output.stat().st_size > _MAX_OUTPUT_BYTES
            or output.suffix.lower() not in {".pdf", ".docx"}
            or artifact.get("sha256") != hashlib.sha256(output.read_bytes()).hexdigest()
        ):
            raise ValueError("Arquivo final invalido, muito grande ou alterado.")
        content = read_document_output(output)
        if artifact.get("sha256") != hashlib.sha256(output.read_bytes()).hexdigest():
            raise ValueError("Arquivo final alterado durante a verificacao.")
    except Exception as exc:
        problems.append(f"Nao foi possivel verificar a prova gerada: {type(exc).__name__}: {exc}")
        return report
    report["output"] = str(output)
    numbers = [int(item) for item in _QUESTION.findall(content)]
    report["question_count"] = len(numbers)
    if len(numbers) != 10 or sorted(numbers) != list(range(1, 11)):
        problems.append("A prova precisa ter exatamente 10 questoes numeradas de 1 a 10.")
    shared = _terms(text) & _terms(content)
    report["shared_source_terms"] = sorted(shared)[:20]
    generic = {
        "tabela",
        "tabelas",
        "verdade",
        "proposicao",
        "proposicoes",
        "proposicional",
        "raciocinio",
    }
    if len(shared) < 2 or not shared - generic:
        problems.append(
            "Nao foi encontrado vinculo textual suficiente entre a prova e o PDF "
            "consultado. Revise a fonte e as questoes."
        )
    report["passed"] = not problems
    return report


def verified_document_preview(task: dict, verification: dict, *, max_chars: int = 16_000) -> str:
    """Return a bounded preview only from the same verified bytes as the download.

    Tool prose and model claims are not used to construct the preview.
    """
    indexed = {
        str(item.get("path")): item
        for item in verification.get("artifacts", [])
        if isinstance(item, dict) and item.get("sha256") and item.get("size_bytes")
    }
    for step in reversed(task.get("steps", [])):
        if step.get("tool") != "gerar_documento_local" or step.get("status") != "succeeded":
            continue
        try:
            result, _ = json.JSONDecoder().raw_decode(str(step.get("result") or "").lstrip())
        except (ValueError, TypeError):
            continue
        if not isinstance(result, dict) or result.get("written") is not True:
            continue
        path = result.get("output")
        if not isinstance(path, str) or path not in indexed:
            continue
        source = Path(path)
        entry = indexed[path]
        try:
            if (
                source.suffix.lower() not in {".pdf", ".docx"}
                or source.stat().st_size > _MAX_OUTPUT_BYTES
                or hashlib.sha256(source.read_bytes()).hexdigest() != entry["sha256"]
            ):
                continue
            extracted = read_document_output(source).strip()
            if hashlib.sha256(source.read_bytes()).hexdigest() != entry["sha256"]:
                continue
        except Exception:
            continue
        if not extracted:
            return ""
        if len(extracted) > max_chars:
            extracted = (
                extracted[:max_chars].rstrip()
                + "\n\n[Prévia limitada. Consulte o arquivo integral.]"
            )
        return "\n\n### Conteúdo do documento gerado\n\n" + extracted
    return ""
