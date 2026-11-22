"""Bounded, exact local reads used instead of asking an LLM to count previews."""

from __future__ import annotations

import csv
import json
import re
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

from core.message_intent import normalize_text
from core.operation_control import cancellable_lock, check_control


def analytics_action(text: str, *, has_attachment: bool = False):
    words = normalize_text(text)
    if re.search(
        r"\b(cadastre|cadastrar|registre|registrar|altere|alterar|atualize|atualizar|"
        r"exclua|excluir|remova|remover|envie|enviar|salve|salvar|crie|criar|gere|gerar|"
        r"exporte|exportar|apague|apagar|execute|executar|escreva|escrever|redija|redigir)\b",
        words,
    ):
        return None
    if has_attachment:
        if re.search(
            r"\b(clientes|fornecedores|estoque|orcamentos|agenda|consulte|consultar|liste|listar|"
            r"pesquise|pesquisar|busque|buscar|compare|comparar)\b",
            words,
        ):
            return None
        if (
            re.fullmatch(r"(?:no pdf anexado |acesse documentos )?.*\bultima pagina\b.*", words)
            and "pdf" in words
            and not re.search(
                r"\b(primeir\w*|todas|penultima|resum\w*|sint\w*|calcule|some)\b", words
            )
        ):
            return "ler_ultima_pagina_pdf", {}, "knowledge"
        if (
            "csv" in words
            and re.search(r"\b(soma|some|calcule)\b", words)
            and not re.search(
                r"\b(somente|apenas|onde|quando|filtr\w*|agrupe|agrup\w*|por|entre|desde|ate)\b",
                words,
            )
        ):
            return "analisar_csv", {"pergunta": text}, "knowledge"
        return None
    customer_words = {
        "acesse",
        "clientes",
        "quantos",
        "existem",
        "existe",
        "ha",
        "ao",
        "todo",
        "na",
        "base",
        "e",
        "estao",
        "ativos",
        "inativos",
        "conte",
        "todos",
        "nao",
        "apenas",
        "uma",
        "pagina",
        "qual",
        "quantidade",
        "total",
        "de",
        "cadastrados",
        "cadastradas",
        "meus",
        "os",
        "as",
        "a",
        "o",
        "do",
        "da",
        "dos",
        "das",
        "informe",
        "numero",
        "por",
        "favor",
    }
    if (
        "clientes" in words.split()
        and re.search(r"\b(quantos|quantidade|total|conte|numero)\b", words)
        and set(words.split()) <= customer_words
    ):
        return "consultar_totais_clientes", {}, "customers"
    quote_words = {
        "acesse",
        "orcamentos",
        "some",
        "somar",
        "soma",
        "os",
        "valores",
        "valor",
        "de",
        "todos",
        "cadastrados",
        "e",
        "informe",
        "o",
        "total",
        "geral",
        "em",
        "reais",
        "nao",
        "considere",
        "apenas",
        "primeiros",
        "registros",
        "qual",
        "a",
        "dos",
        "das",
        "da",
        "do",
        "base",
        "por",
        "favor",
    }
    if (
        "orcamentos" in words.split()
        and re.search(r"\b(some|somar|soma|total)\b", words)
        and {word for word in words.split() if not word.isdigit()} <= quote_words
    ):
        return "consultar_totais_orcamentos", {}, "quotes"
    return None


def customer_totals() -> str:
    from core.business_records import get_business_record_service
    from core.module_tool_access import require_sources

    require_sources("customers")
    metrics = get_business_record_service().search_customer_view(limit=1).metrics
    require_sources("customers")
    return (
        f"Clientes na base completa: {metrics['total']}.\n"
        f"Ativos (critério do cadastro: status diferente de Inativo): {metrics['active']}.\n"
        f"Inativos: {metrics['total'] - metrics['active']}.\n"
        "Contagem de todos os registros, sem limite de página."
    )


def quote_totals() -> str:
    from core.business_records import get_business_record_service
    from core.module_tool_access import require_sources
    from core.query_page import controlled_query
    from core.quote_lines import parse_money, quote_snapshot
    from core.sqlite_store import connect

    require_sources("quotes")
    service = get_business_record_service()
    total, count = Decimal(0), 0
    with cancellable_lock(service._lock), connect(service.data_file) as connection:
        service._check_legacy_signature()
        with controlled_query(connection):
            rows = connection.execute(
                "SELECT payload FROM business_records WHERE module_id = ?", ("quotes",)
            )
            for row in rows:
                check_control()
                fields = json.loads(row["payload"])["fields"]
                _, snapshot_total = quote_snapshot(fields)
                value = snapshot_total if snapshot_total is not None else fields.get("valor", "")
                if not str(value).strip():
                    raise ValueError("Há orçamento sem valor; soma integral não calculada.")
                total += parse_money(value)
                count += 1
    require_sources("quotes")
    formatted = f"{total:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"Orçamentos considerados: {count} (base completa).\nTotal geral: R$ {formatted}."


def _source(caminho: str, suffix: str) -> Path:
    from core.attachment_context import resolve_attachment_name, single_attachment
    from core.file_security import validate_agent_path
    from core.module_access_context import current_access
    from core.settings import get_settings

    source = validate_agent_path(
        resolve_attachment_name(caminho) if caminho else single_attachment(suffix)
    )
    if current_access() is None:
        settings = get_settings()
        roots: list[str | Path] = [settings.base_dir, *settings.security.allowed_file_roots]
        if not any(source.is_relative_to(Path(root).expanduser().resolve()) for root in roots):
            raise PermissionError("Caminho fora das pastas autorizadas.")
    if source.suffix.casefold() != suffix or not source.is_file():
        raise ValueError(f"A consulta exige um arquivo {suffix} autorizado.")
    if source.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("Arquivo excede o limite de 100 MB desta consulta.")
    return source


def last_pdf_page(caminho: str = "") -> str:
    from pypdf import PdfReader

    from core.pdf_staged_read import read_pdf_page_batch

    source = _source(caminho, ".pdf")
    fingerprint = (source.stat().st_mtime_ns, source.stat().st_size)
    check_control()
    total = len(PdfReader(str(source)).pages)
    result = read_pdf_page_batch(source, start_page=total, pages=1)
    check_control()
    from core.file_security import validate_agent_path

    validate_agent_path(source)
    if fingerprint != (source.stat().st_mtime_ns, source.stat().st_size):
        raise ValueError("PDF alterado durante a leitura; repita a consulta.")
    if result.get("unreadable_pages") or result.get("truncated_pages"):
        from core.turn_metrics import current_metrics

        metrics = current_metrics()
        if metrics is not None:
            metrics.response_state = "incomplete"
    return json.dumps(result, ensure_ascii=False, indent=2)


def csv_totals(caminho: str = "", pergunta: str = "", colunas: list[str] | None = None) -> str:
    from core.file_security import validate_agent_path

    source = _source(caminho, ".csv")
    fingerprint = (source.stat().st_mtime_ns, source.stat().st_size)
    with localcontext() as decimal_context, source.open(encoding="utf-8-sig", newline="") as handle:
        decimal_context.prec = 50
        sample = handle.read(8192)
        handle.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        except csv.Error as exc:
            raise ValueError("Não foi possível determinar o separador do CSV.") from exc
        reader = csv.DictReader(handle, dialect=dialect)
        headers = reader.fieldnames or []
        if not headers or len(set(headers)) != len(headers) or any(not name for name in headers):
            raise ValueError("CSV sem cabeçalho válido ou com colunas duplicadas.")
        if colunas is None:
            sums = re.findall(
                r"\b(?:soma|some|somar)\s+(?:exata\s+)?(?:de|da|das|do|dos)\s+(.+?)(?=[.;]|$)",
                pergunta,
                re.I,
            )
            requested = normalize_text(" ".join(sums))
            colunas = [
                name
                for name in headers
                if re.search(rf"(?<!\w){re.escape(normalize_text(name))}(?!\w)", requested)
            ]
        if not colunas or len(set(colunas)) != len(colunas) or set(colunas) - set(headers):
            raise ValueError("Informe as colunas exatas a somar; nenhum total foi presumido.")
        totals = {name: Decimal(0) for name in colunas}
        count = 0
        for number, row in enumerate(reader, start=2):
            if count % 256 == 0:
                check_control()
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"CSV malformado na linha {number}; totais não concluídos.")
            for name in colunas:
                raw = str(row[name]).strip()
                # Decimal comma is unambiguous only in a non-comma-delimited CSV.
                if dialect.delimiter != "," and "," in raw:
                    raw = raw.replace(".", "").replace(",", ".")
                if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", raw) or len(raw) > 25:
                    raise ValueError(f"Valor inválido em {name}, linha {number}; soma cancelada.")
                try:
                    totals[name] += Decimal(raw)
                except InvalidOperation as exc:
                    raise ValueError(f"Valor inválido em {name}, linha {number}.") from exc
            count += 1
    check_control()
    validate_agent_path(source)
    if fingerprint != (source.stat().st_mtime_ns, source.stat().st_size):
        raise ValueError("CSV alterado durante a leitura; repita a consulta.")
    return json.dumps(
        {
            "linhas_de_dados": count,
            "totais": {name: format(value, "f") for name, value in totals.items()},
            "escopo": "Todas as linhas do CSV; sem filtros. Linhas não equivalem a IDs distintos.",
        },
        ensure_ascii=False,
        indent=2,
    )
