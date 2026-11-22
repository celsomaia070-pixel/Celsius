"""Deterministic PEI -> PAEE transfer with source-backed, non-clinical goals.

Only activates when BOTH documents contain the expected educational headings.
It never infers diagnoses, family history, AEE schedules or socioemotional facts.
"""

from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any


def _norm(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value or "")
    return re.sub(
        r"\s+", " ", "".join(c for c in folded if not unicodedata.combining(c)).casefold()
    ).strip()


def _is_pei(doc: Any) -> bool:
    opening = " ".join(p.text for p in doc.paragraphs[:24])
    return "plano de ensino individualizado" in _norm(opening)


def _is_paee(doc: Any) -> bool:
    opening = " ".join(p.text for p in doc.paragraphs[:15])
    return "plano de atendimento educacional especializado" in _norm(opening)


def _unique_cells(row: Any) -> list[Any]:
    seen: set[int] = set()
    result = []
    for cell in row.cells:
        identifier = id(cell._tc)
        if identifier not in seen:
            seen.add(identifier)
            result.append(cell)
    return result


def _objectives(source: Any, path: Path) -> list[dict[str, str]]:
    goals: list[dict[str, str]] = []
    for ti, table in enumerate(source.tables):
        if len(table.rows) < 3:
            continue
        heading = _norm(" ".join(cell.text for cell in _unique_cells(table.rows[0])))
        if "objetivos" not in heading or "estrategia" not in heading or "frequencia" not in heading:
            continue
        for row_index, row in enumerate(table.rows[2:], 2):
            cells = _unique_cells(row)
            if len(cells) < 4:
                continue
            objective, strategy, resources, frequency = (c.text.strip() for c in cells[:4])
            if not objective or not strategy or not resources:
                continue
            if len(objective) > 600 or any(len(x) > 1500 for x in (strategy, resources)):
                continue
            assessment = ""
            if len(cells) >= 7 and re.search(r"\bx\b", _norm(cells[5].text)):
                assessment = "Realiza com ajuda"
            elif len(cells) >= 7 and re.search(r"\bx\b", _norm(cells[4].text)):
                assessment = "Realiza sem ajuda"
            elif len(cells) >= 7 and re.search(r"\bx\b", _norm(cells[6].text)):
                assessment = "Não realiza"
            category = (
                "motoras"
                if re.search(
                    r"tracej|coordenacao|recort|grafomotor|motric",
                    _norm(objective + " " + strategy),
                )
                else "cognitivas"
            )
            goals.append(
                {
                    "objective": objective,
                    "strategy": strategy,
                    "resources": resources,
                    "frequency": frequency,
                    "assessment": assessment,
                    "category": category,
                    "source": str(path),
                    "location": f"table:{ti}/row:{row_index}",
                }
            )
        if goals:
            break
    return goals[:24]


def plan_educational_transfer(target: str | Path, sources: list[str | Path]) -> dict[str, Any]:
    """Extract backed goals/aliases, without writing or calling any model."""
    from docx import Document

    target_path = Path(target)
    if target_path.suffix.lower() != ".docx" or len(sources) != 1:
        return {}
    model = Document(str(target_path))
    if not _is_paee(model) or not model.tables:
        return {}
    source_path = Path(sources[0])
    if source_path.suffix.lower() != ".docx":
        return {}
    origin = Document(str(source_path))
    if not _is_pei(origin):
        return {}
    goals = _objectives(origin, source_path)
    if not goals:
        return {}
    return {"source": str(source_path), "goals": goals}


def _heading_row(table: Any, marker: str) -> int | None:
    for i, row in enumerate(table.rows):
        if marker in _norm(row.cells[0].text):
            return i
    return None


def _goal_slots(table: Any, heading: str) -> list[tuple[Any, Any]]:
    start = _heading_row(table, heading)
    if start is None:
        return []
    out: list[tuple[Any, Any]] = []
    for row in table.rows[start + 1 :]:
        texts = [_norm(c.text) for c in _unique_cells(row)]
        if any("competencias " in t or "articulacao com a classe" in t for t in texts):
            break
        if any(t.startswith("objetivos") for t in texts):
            continue
        cells = _unique_cells(row)
        if len(cells) != 2:
            continue
        out.append((cells[0], cells[1]))
    return out


def _insert_if_blank(cell: Any, text: str) -> bool:
    if not text.strip() or cell.text.strip():
        return False
    para = cell.paragraphs[0]
    run = para.add_run(text)
    try:
        from docx.shared import Pt

        run.font.size = Pt(9)
    except ImportError:
        pass
    return True


def apply_educational_transfer(path: str | Path, plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Add only PEI-backed goals to a newly created PAEE copy, atomically."""
    from docx import Document

    from core.file_security import restrict_private_file
    from core.file_validation import validate_file_content

    if not plan or not plan.get("goals"):
        return []
    output = Path(path)
    document = Document(str(output))
    if not _is_paee(document) or not document.tables:
        return []
    table = document.tables[0]
    applied: list[dict[str, Any]] = []
    for category, marker in (
        ("cognitivas", "competencias cognitivas"),
        ("motoras", "competencias motoras"),
    ):
        slots = _goal_slots(table, marker)
        goals = [goal for goal in plan["goals"] if goal["category"] == category]
        for goal, (left, right) in zip(goals, slots, strict=False):
            details = f"{goal['strategy']} Recursos do PEI: {goal['resources']}"
            if goal["frequency"]:
                details += f" Frequência das atividades no PEI: {goal['frequency']}"
            if goal["assessment"]:
                details += f" Avaliação no PEI: {goal['assessment']}."
            if not (left.text.strip() or right.text.strip()):
                _insert_if_blank(left, goal["objective"])
                _insert_if_blank(right, details)
                applied.append(
                    {
                        "field": f"{category}: {goal['objective'][:100]}",
                        "source": goal["source"],
                        "location": goal["location"],
                        "category": category,
                    }
                )
    # Monitoramento: describes only what was assessed in the source, not AEE progress.
    monitoring = _heading_row(table, "avaliacao e monitoramento")
    if monitoring is not None and monitoring + 1 < len(table.rows):
        row = table.rows[monitoring + 1]
        assessed = [goal for goal in plan["goals"] if goal["assessment"]]
        if assessed:
            note = (
                f"Subsídios do PEI: {len(assessed)} objetivos avaliados. "
                + "; ".join(f"{g['objective']} — {g['assessment']}" for g in assessed)
                + ". Não se trata de avaliação do atendimento de AEE."
            )
            if _insert_if_blank(row.cells[0], note):
                applied.append(
                    {
                        "field": "monitoramento",
                        "source": plan["source"],
                        "location": "tabela de objetivos do PEI",
                    }
                )
    if not applied:
        return []
    temp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".celsius-paee-", suffix=".docx", dir=output.parent, delete=False
        ) as handle:
            temp_path = Path(handle.name)
        document.save(str(temp_path))
        validate_file_content(temp_path.name, temp_path.read_bytes())
        restrict_private_file(temp_path)
        os.replace(temp_path, output)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return applied
