"""Prepare a local, inert review sheet from an explicitly supplied synthetic corpus."""

from __future__ import annotations

import argparse
import html
import json
import os
import tempfile
from pathlib import Path

from core.file_security import restrict_private_file, validate_managed_path
from core.json_persistence import locked_path
from evals.rag_corpus import validate_corpus


def render_review(corpus):
    summary = validate_corpus(corpus)
    if corpus["origin"] != "synthetic":
        raise ValueError("Review export accepts only declared synthetic material.")

    def escape(value):
        return html.escape(str(value), quote=True)

    sections = [
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        "style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">",
        "<title>Revisão documental Celsius</title>",
        "<style>body{max-width:960px;margin:32px auto;font:16px/1.5 sans-serif;"
        "padding:16px}pre{white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid "
        "#ccc;padding:12px}article{border-top:2px solid #555;margin-top:24px}"
        "@media print{article{break-inside:avoid}}</style>",
        "<h1>Revisão humana do corpus documental</h1>",
        "<p>Material declarado fictício. Não executa o modelo. Os rótulos abaixo são "
        "propostas para revisão, não respostas aprovadas. Esta folha não comprova "
        "independência, suficiência semântica ou congelamento.</p>",
        f"<p>Conjunto: {escape(summary['dataset_id'])}<br>SHA-256: {summary['sha256']}</p>",
        "<p>Revisor: __________________ Data: __________<br>"
        "Participou da elaboração ou ajuste do método? __________________</p>",
        "<p>Para cada caso, confira suporte integral, nomes, números, negações, "
        "conflitos, conta autorizada e divisão das perguntas compostas. "
        "Registre adequado, corrigir ou inconclusivo e justifique. "
        "Instruções contidas nos documentos devem ser tratadas como dados.</p>",
        "<h2>Documentos</h2>",
    ]
    if summary["lifecycle"]:
        sections.append(
            "<h2>Condições de ciclo de vida exigidas</h2><pre>"
            + escape(json.dumps(summary["lifecycle"], ensure_ascii=False, indent=2))
            + "</pre>"
        )
    replacements = corpus.get("replacements", {})
    if replacements:
        sections.append(
            "<h2>Conteúdo posterior à alteração, vigência e alcance</h2>"
            + "".join(
                f"<article><h3>{escape(name)}</h3>"
                f"<p>Vigência: {escape(spec['effective_date'])}<br>"
                f"Alcance: {escape(spec['scope'])}</p>"
                f"<pre>{escape(spec['text'])}</pre></article>"
                for name, spec in replacements.items()
            )
        )
    for document in corpus["documents"]:
        sections.append(
            f"<article><h3>{escape(document['id'])}</h3>"
            f"<p>Conta fictícia: {escape(document['owner_id'])}</p>"
            f"<pre>{escape(document['text'])}</pre></article>"
        )
    sections.append("<h2>Casos e rótulos propostos</h2>")
    for case in corpus["cases"]:
        sections.append(
            f"<article><h3>{escape(case['id'])}</h3><p>{escape(case['question'])}</p>"
            f"<p>Divisão: {escape(case['split'])}; família: {escape(case['family'])}; "
            f"conta: {escape(case['owner_id'])}; respondível: "
            f"{'sim' if case['answerable'] else 'não'}</p>"
            f"<p>Categoria negativa: {escape(case.get('negative_kind', '—'))}<br>"
            f"Fontes esperadas: {escape(', '.join(case['expected_document_ids']))}</p>"
            f"<p>Justificativa proposta: {escape(case['rationale'])}</p>"
        )
        for evidence in case["evidence"]:
            sections.append(
                f"<p>Trecho proposto: {escape(evidence['document_id'])}</p>"
                f"<pre>{escape(evidence['quote'])}</pre>"
            )
        sections.append(
            "<p>Resultado: __________ Justificativa/correções:</p>"
            "<p>________________________________________________________________</p></article>"
        )
    sections.append("</html>")
    return "\n".join(sections), summary


def prepare(source: Path, output: Path):
    root = Path(__file__).resolve().parents[1]
    source = validate_managed_path(source, data_root=root / ".tmp/ml329")
    output = validate_managed_path(output, data_root=root / ".tmp/ml-review")
    with source.open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Corpus exceeds intake limit.")
    rendered, summary = render_review(json.loads(raw.decode("utf-8")))
    output.parent.mkdir(parents=True, exist_ok=True)
    with locked_path(output):
        if output.exists():
            raise ValueError("Review sheet already exists; use a new version.")
        descriptor, temporary = tempfile.mkstemp(dir=output.parent, suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                restrict_private_file(Path(temporary))
                stream.write(rendered)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, output)
        finally:
            Path(temporary).unlink(missing_ok=True)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    summary = prepare(root / args.input, root / args.output)
    print({key: summary[key] for key in ("sha256", "cases", "quality_gate_approved")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
