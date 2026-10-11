"""Itemização monetária opcional de orçamentos; contrato antigo permanece legível."""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

CENT = Decimal("0.01")
MAX_LINE_ITEMS = 100
MAX_UNIT_PRICE = Decimal("1000000000")
MAX_TOTAL = Decimal("1000000000000")
_PT_MONEY = re.compile(r"[1-9]\d{0,2}(?:\.\d{3})+(?:,\d{1,2})?")
_PLAIN_MONEY = re.compile(r"\d+(?:[.,]\d{1,2})?")
_QUANTITY = re.compile(r"\d+(?:[.,]\d{1,3})?")


class QuoteLinesError(ValueError):
    """Dados de orçamento que não podem ser somados com segurança."""


def _decimal_text(value: Any) -> str:
    if isinstance(value, (bool, float)) or value is None:
        raise QuoteLinesError("Informe valores monetarios como texto decimal.")
    return str(value).strip()


def parse_money(value: Any, *, label: str = "Valor", max_value: Decimal = MAX_TOTAL) -> Decimal:
    raw = _decimal_text(value).replace("R$", "").replace(" ", "").replace("\u00a0", "")
    if _PT_MONEY.fullmatch(raw):
        number = raw.replace(".", "").replace(",", ".")
    elif _PLAIN_MONEY.fullmatch(raw):
        number = raw.replace(",", ".")
    else:
        raise QuoteLinesError(f"{label} invalido; use valores com ate dois centavos.")
    try:
        amount = Decimal(number)
    except InvalidOperation as exc:
        raise QuoteLinesError(f"{label} invalido.") from exc
    if not amount.is_finite() or amount < 0 or amount > max_value:
        raise QuoteLinesError(f"{label} fora do limite permitido.")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_quantity(value: Any) -> Decimal:
    raw = _decimal_text(value)
    if not _QUANTITY.fullmatch(raw):
        raise QuoteLinesError("Quantidade invalida; use ate tres casas decimais.")
    number = Decimal(raw.replace(",", "."))
    if number <= 0 or number > Decimal("1000000"):
        raise QuoteLinesError("Quantidade deve ser positiva e limitada.")
    return number


def calculate_lines(values: list[dict[str, Any]]) -> tuple[list[dict[str, str]], str]:
    if not isinstance(values, list) or not 1 <= len(values) <= MAX_LINE_ITEMS:
        raise QuoteLinesError("Informe entre 1 e 100 itens no orcamento.")
    items = []
    total = Decimal("0.00")
    for index, item in enumerate(values, 1):
        if not isinstance(item, dict):
            raise QuoteLinesError(f"Item {index} invalido.")
        if set(item) - {"description", "quantity", "unit_price"}:
            raise QuoteLinesError(f"Item {index} contem campos nao suportados.")
        description = item.get("description", "")
        if not isinstance(description, str) or not 1 <= len(description.strip()) <= 180:
            raise QuoteLinesError(f"Descricao do item {index} e obrigatoria (ate 180 caracteres).")
        quantity = parse_quantity(item.get("quantity"))
        price = parse_money(
            item.get("unit_price"), label=f"Preco do item {index}", max_value=MAX_UNIT_PRICE
        )
        line_total = (quantity * price).quantize(CENT, rounding=ROUND_HALF_UP)
        total += line_total
        if total > MAX_TOTAL:
            raise QuoteLinesError("Total do orcamento excede o limite permitido.")
        items.append(
            {
                "description": description.strip(),
                "quantity": format(quantity, "f"),
                "unit_price": format(price, ".2f"),
                "line_total": format(line_total, ".2f"),
            }
        )
    return items, format(total, ".2f")


def structured_quote_fields(line_items: list[dict[str, Any]], value: str = "") -> tuple[str, str]:
    normalized, total = calculate_lines(line_items)
    if value and parse_money(value) != Decimal(total):
        raise QuoteLinesError("Valor informado diverge da soma dos itens.")
    return json.dumps(normalized, ensure_ascii=False, separators=(",", ":")), total


def quote_snapshot(fields: dict[str, str]) -> tuple[list[dict[str, str]], str | None]:
    raw = fields.get("itens_estruturados", "")
    if not raw:
        return [], None
    try:
        data = json.loads(raw)
        if not isinstance(data, list):
            raise QuoteLinesError("Itens estruturados armazenados invalidos.")
        projected = [
            {key: entry[key] for key in ("description", "quantity", "unit_price")} for entry in data
        ]
        lines, total = calculate_lines(projected)
        if any(
            raw_item.get("line_total") != item["line_total"]
            for raw_item, item in zip(data, lines, strict=True)
        ):
            raise QuoteLinesError("Subtotal armazenado nao confere com os itens.")
    except (ValueError, TypeError, KeyError) as exc:
        raise QuoteLinesError("Itens estruturados armazenados invalidos.") from exc
    value = fields.get("valor", "")
    if not value or parse_money(value) != Decimal(total):
        raise QuoteLinesError("Total armazenado nao confere com os itens.")
    return lines, total
