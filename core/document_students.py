"""Identificação verificável de alunos, sem inferir nomes pelo modelo ou pelo arquivo."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from core.message_intent import normalize_text
from core.operation_control import OperationTimeoutError, check_control

_LABEL = re.compile(
    r"(?:(?:nome(?: completo)?)(?: do| da| de)(?: o| a)? )?"
    r"(?:aluno(?: a)?|aluna(?: o)?|estudante|educando|educanda|crianca)"
)
_HEADERS = {
    "turma",
    "serie",
    "ano",
    "matricula",
    "ra",
    "curso",
    "turno",
    "periodo",
    "data de nascimento",
    "idade",
    "sala",
    "escola",
    "responsavel",
    "situacao",
    "status",
}
_EMPTY = {
    "nome",
    "nome completo",
    "nao informado",
    "nao preenchido",
    "a preencher",
    "turma",
    "serie",
    "ano",
    "sem nome",
    "aluno",
    "aluna",
    "crianca",
    "estudante",
    "responsavel",
    "professor",
    "professora",
    "data de nascimento",
    "escola",
    "total",
} | _HEADERS


def student_label(value: str) -> bool:
    return bool(_LABEL.fullmatch(re.sub(r"^\d+ ", "", normalize_text(value))))


def student_name(value: str) -> str | None:
    value = " ".join(str(value).split())
    value = re.split(
        r"\s+(?:data|nascimento|idade|turma|s[eé]rie|matr[ií]cula|professora?|escola)\s*:",
        value,
        maxsplit=1,
        flags=re.I,
    )[0].strip(" :;.,")
    if (
        not 2 <= len(value) <= 120
        or not 1 <= len(value.split()) <= 12
        or normalize_text(value) in _EMPTY
        or student_label(value)
        or not re.fullmatch(
            r"[^\W\d_]+(?:[-'’][^\W\d_]+)*(?:\s+[^\W\d_]+(?:[-'’][^\W\d_]+)*)*", value
        )
    ):
        return None
    return value


def _table_names(rows, prefix):
    column = None
    for ri, row in enumerate(rows):
        check_control()
        labels = [ci for ci, cell in enumerate(row) if student_label(cell)]
        if labels:
            ci = labels[0]
            column = (
                ci
                if any(normalize_text(c) in _HEADERS for j, c in enumerate(row) if j != ci)
                else None
            )
            if ci + 1 < len(row) and (name := student_name(row[ci + 1])):
                yield name, f"{prefix}/row:{ri}/cell:{ci + 1}"
                column = None
        elif column is not None and column < len(row) and (name := student_name(row[column])):
            yield name, f"{prefix}/row:{ri}/cell:{column}"


def student_evidence(path: Path) -> list[tuple[str, str]]:
    """Nomes precisam de rótulo ou coluna explícita de aluno; título não é evidência."""
    from core.document_intake import extract_source_values

    hits = []
    if path.suffix.lower() == ".odt":
        from odf import teletype
        from odf.opendocument import load
        from odf.table import Table, TableCell, TableRow
        from odf.text import P

        document = load(str(path))
        for i, paragraph in enumerate(document.getElementsByType(P)):
            check_control()
            line = teletype.extractText(paragraph)
            if ":" in line:
                label, value = line.split(":", 1)
                if student_label(label) and (name := student_name(value)):
                    hits.append((name, f"paragraph:{i}"))
        for ti, table in enumerate(document.getElementsByType(Table)):
            rows = [
                [teletype.extractText(cell) for cell in row.getElementsByType(TableCell)]
                for row in table.getElementsByType(TableRow)
            ]
            hits.extend(_table_names(rows, f"table:{ti}"))
        return hits
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        if len(PdfReader(path).pages) > 200:
            raise ValueError("PDF acima de 200 páginas; consulta precisa ser dividida.")
    result = extract_source_values(path)
    for hit in result["evidence"]:
        check_control()
        if student_label(hit["label"]) and (name := student_name(hit["value"])):
            location = f"página {hit['page']}" if hit.get("page") else str(hit["location"])
            hits.append((name, location))
    if path.suffix.lower() == ".docx":
        from docx import Document

        for ti, table in enumerate(Document(str(path)).tables):
            hits.extend(
                _table_names([[c.text for c in r.cells] for r in table.rows], f"table:{ti}")
            )
    elif path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            for sheet in workbook.worksheets:
                if sheet.max_column > 256 or sheet.max_row > 50_000:
                    raise ValueError("Planilha acima do limite de leitura.")
                sheet_rows = (
                    [str(c or "") for c in row] for row in sheet.iter_rows(values_only=True)
                )
                hits.extend(_table_names(sheet_rows, f"sheet:{sheet.title}"))
        finally:
            workbook.close()
    return hits


def collect_library_students(library, *, detail_reader=None) -> dict:
    """Reúne evidências da conta; detalhes só são aceitos após revalidar o arquivo."""
    from core.file_security import validate_agent_path
    from core.file_validation import validate_file_content
    from core.module_tool_access import require_sources
    from core.rag_source_provenance import sha256

    require_sources("knowledge")
    records = [
        r for r in library.record_service.list_by_module("knowledge") if library._owns_record(r)
    ]
    people: dict[str, dict[str, Any]] = {}
    documents = []
    checked, without_fields = 0, 0
    pending = []
    for index, record in enumerate(records):
        check_control()
        if index >= 200:
            pending.append(f"{len(records) - index} arquivos excedem o limite de 200 por consulta")
            break
        filename = record.fields.get("nome_arquivo", record.title)
        label = filename.replace("`", "'").replace("\n", " ")
        try:
            path, _ = library.resolve_file(record.id)
            path = validate_agent_path(path, settings=library.settings)
            if path.stat().st_size > min(library.max_bytes_for(filename), 32 * 1024 * 1024):
                raise ValueError("arquivo acima do limite de leitura")
            before = path.read_bytes()
            validate_file_content(filename, before)
            digest = sha256(before)
            hits = student_evidence(path)
            details = detail_reader(path) if detail_reader is not None and hits else None
            check_control()
            # Revalida propriedade/revogação e a revisão antes de aceitar os nomes.
            confirmed_path, _ = library.resolve_file(record.id)
            if confirmed_path.resolve() != path.resolve():
                raise ValueError("origem alterada durante a leitura")
            if sha256(path.read_bytes()) != digest:
                raise ValueError("arquivo alterado durante a leitura")
            checked += 1
            if not hits:
                without_fields += 1
            for name, location in hits:
                person = people.setdefault(normalize_text(name), {"name": name, "sources": set()})
                person["sources"].add((label, location))
            if hits:
                documents.append(
                    {"source": label, "names": {n for n, _ in hits}, "details": details}
                )
        except OperationTimeoutError:
            raise
        except Exception as exc:
            # O erro não inclui o conteúdo do arquivo nem tenta outra conta.
            pending.append(f"`{label}`: não foi possível verificar ({type(exc).__name__})")
    require_sources("knowledge")
    return {
        "people": people,
        "documents": documents,
        "checked": checked,
        "total": len(records),
        "without_fields": without_fields,
        "pending": pending,
    }


def list_library_students(library) -> str:
    result = collect_library_students(library)
    people = result["people"]
    checked, total = result["checked"], result["total"]
    without_fields, pending = result["without_fields"], result["pending"]
    if people:
        lines = [f"**Alunos identificados nos documentos ({len(people)})**", ""]
        for person in sorted(people.values(), key=lambda p: normalize_text(p["name"])):
            sources = sorted({source for source, _ in person["sources"]})
            lines.append(f"- **{person['name']}** — fonte: " + ", ".join(f"`{s}`" for s in sources))
    else:
        lines = [
            "Não identifiquei nomes de alunos em campos ou colunas explícitos nos arquivos consultados."
        ]
    lines += [
        "",
        f"Verificados: {checked} de {total} arquivos disponíveis na biblioteca desta conta.",
    ]
    if without_fields:
        lines.append(
            f"{without_fields} arquivo(s) sem identificação explícita de aluno. "
            "Isso não comprova ausência de alunos: nomes em texto livre ou imagens podem exigir revisão."
        )
    if pending:
        lines += ["", "**Consulta parcial — pendências:**", *[f"- {p}" for p in pending]]
    lines.append(
        "A lista reúne os nomes comprovados nos arquivos originais; não é um cadastro escolar externo."
    )
    return "\n".join(lines)
