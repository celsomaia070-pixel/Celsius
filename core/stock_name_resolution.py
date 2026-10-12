"""Safe matching of speech-to-text item names against the real inventory.

This module never changes stock and never authorizes a write. Non-exact
matches must be disclosed with the canonical item name before approval.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from core.message_intent import normalize_text


@dataclass(frozen=True)
class StockNameMatch:
    item: Any | None
    match_type: str
    candidates: tuple[str, ...] = ()


def clean_spoken_stock_name(value: str) -> str:
    """Discard command scaffolding, not meaningful parts of an item name."""
    text = normalize_text(value)
    text = re.sub(
        r"^(?:(?:de|do|da)\s+)?(?:item|produto|material)\s+",
        "",
        text,
    )
    text = re.sub(r"\s+(?:do|no|em meu|do meu)\s+(?:estoque|inventario)$", "", text)
    return text.strip()


def resolve_spoken_stock_name(query: str, items: Iterable[Any]) -> StockNameMatch:
    spoken = clean_spoken_stock_name(query)
    if not spoken:
        return StockNameMatch(None, "missing")
    catalog = [(item, normalize_text(str(item.nome))) for item in items]
    # A product can legitimately start with "Do"; try the exact spoken name
    # before removing conversational prepositions ("do Arame", "de ...").
    exact = [item for item, name in catalog if name == spoken]
    if len(exact) == 1:
        return StockNameMatch(exact[0], "exact")
    if len(exact) > 1:
        return StockNameMatch(None, "ambiguous", tuple(item.nome for item in exact[:5]))
    requested = re.sub(r"^(?:de|do|da|dos|das)\s+", "", spoken)
    exact = [item for item, name in catalog if name == requested]
    if len(exact) == 1:
        return StockNameMatch(exact[0], "normalized")
    if len(exact) > 1:
        return StockNameMatch(None, "ambiguous", tuple(item.nome for item in exact[:5]))

    contained = [
        item
        for item, name in catalog
        if len(requested) >= 5 and (requested in name or name in requested)
    ]
    if len(contained) == 1:
        return StockNameMatch(contained[0], "partial")
    if len(contained) > 1:
        return StockNameMatch(None, "ambiguous", tuple(item.nome for item in contained[:5]))

    # Only trivial speech/spelling deviations, never differing SKUs or amounts.
    if len(requested) < 6:
        return StockNameMatch(None, "not_found")
    numbers = re.findall(r"\d+", requested)
    scores = []
    for item, name in catalog:
        if len(name) < 6 or re.findall(r"\d+", name) != numbers:
            continue
        if requested.split()[0] != name.split()[0]:
            continue
        if abs(len(requested) - len(name)) > 3:
            continue
        score = SequenceMatcher(None, requested, name, autojunk=False).ratio()
        if score >= 0.88:
            scores.append((score, name, item))
    scores.sort(key=lambda pair: (-pair[0], pair[1]))
    if not scores:
        return StockNameMatch(None, "not_found")
    if scores[0][0] < 0.92 or (len(scores) > 1 and scores[0][0] - scores[1][0] < 0.08):
        return StockNameMatch(None, "ambiguous", tuple(item.nome for _, _, item in scores[:5]))
    return StockNameMatch(scores[0][2], "fuzzy")
