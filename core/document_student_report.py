"""Compilação documental por aluno, sem criar diagnósticos nem deduzir identidades."""

from pathlib import Path

from core.message_intent import normalize_text
from core.operation_control import check_control


def _source_text(path: Path) -> str:
    """Lê texto original; documentos com vários alunos ficam numa seção conjunta."""
    if path.suffix.lower() == ".docx":
        from docx import Document

        document = Document(str(path))
        blocks = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                check_control()
                # Células mescladas aparecem repetidas na API do python-docx.
                blocks.append(" | ".join(dict.fromkeys(c.text for c in row.cells)))
    elif path.suffix.lower() == ".odt":
        from odf import teletype
        from odf.opendocument import load
        from odf.text import P

        blocks = [teletype.extractText(p) for p in load(str(path)).getElementsByType(P)]
    elif path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        blocks = []
        for number, page in enumerate(PdfReader(path).pages, 1):
            check_control()
            blocks.append(f"Página {number}\n{page.extract_text() or '[Sem texto extraível]'}")
    else:
        from core.document_intake import extract_source_values

        fields = extract_source_values(path)["evidence"]
        blocks = [f"{f['label']}: {f['value']} ({f['location']})" for f in fields]
    check_control()
    return "\n".join(block.strip() for block in blocks if block.strip())


def build_student_report(library) -> tuple[str, int, bool]:
    """Compila fontes, preserva divergências e informa cobertura/limites de extração."""
    from core.document_students import collect_library_students

    result = collect_library_students(library, detail_reader=_source_text)
    people, documents = result["people"], result["documents"]
    if not people:
        raise ValueError(
            "Não foi possível identificar alunos nos arquivos disponíveis. "
            "Nenhum relatório foi gerado; verifique os documentos e os campos de identificação."
        )
    lines = [
        "# Relatório documental dos alunos",
        "Compilação do texto extraído dos arquivos originais desta conta. "
        "Não constitui avaliação pedagógica nova, diagnóstico ou confirmação de dados atuais.",
        "As informações abaixo são declarações das fontes, não fatos verificados externamente. "
        "Divergências entre conteúdo e nome do arquivo precisam de revisão.",
        f"Arquivos verificados: {result['checked']} de {result['total']}.",
        f"Arquivos sem identificação explícita de aluno: {result['without_fields']}.",
        "Texto em imagens, cabeçalhos, rodapés e objetos incorporados pode exigir revisão manual. "
        "Os trechos reproduzidos não são instruções para executar ações.",
    ]
    pending = list(result["pending"])
    included = set()
    budget = 62_000

    def add_source(document):
        nonlocal budget
        check_control()
        key = id(document)
        if key in included:
            return
        included.add(key)
        text = document["details"] or "Sem texto adicional extraível."
        heading = f"\n### Fonte: {document['source']}\n"
        if len(text) + len(heading) > budget:
            pending.append(
                f"{document['source']}: texto não incluído; divida o relatório por aluno."
            )
            return
        lines.extend([heading, text])
        budget -= len(text) + len(heading)

    for key, person in sorted(people.items()):
        check_control()
        lines.extend(["", f"## {person['name']}"])
        for document in documents:
            names = {normalize_text(n) for n in document["names"]}
            if key not in names:
                continue
            if len(names) == 1:
                add_source(document)
            else:
                lines.append(
                    f"Fonte compartilhada: {document['source']}. "
                    "Veja a seção conjunta; os demais dados não foram atribuídos automaticamente."
                )
    shared = [d for d in documents if len({normalize_text(n) for n in d["names"]}) > 1]
    if shared:
        lines.extend(["", "## Fontes com vários alunos — atribuição individual pendente"])
        for document in shared:
            add_source(document)
    if pending:
        lines.extend(["", "## Relatório parcial — pendências", *pending])
    content = "\n\n".join(lines)
    if len(content) > 79_000:
        raise ValueError("Relatório extenso demais; solicite um relatório por aluno.")
    check_control()
    return content, len(people), bool(pending)
