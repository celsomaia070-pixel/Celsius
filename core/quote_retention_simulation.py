"""E4.4d.2: simulação versionada de retenção, sem comando de eliminação.

A seleção é apenas para triagem e não constitui autorização de descarte.
Nenhum artefato é movido, removido, sobrescrito ou gravado por este módulo.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
from typing import Any

_SIMULATION_VERSION = 2
_REVIEWABLE = frozenset({"stale_revision", "orphan_quote"})
_KNOWN_STATES = _REVIEWABLE | {
    "current",
    "stale_snapshot",
    "tampered",
    "missing_file",
    "invalid_manifest",
    "untracked_document",
    "unreadable_file",
    "unsafe_link",
    "unreconciled_source",
    "requires_manual_verification",
    "unsupported_policy",
}
_UNSAFE = frozenset(
    {
        "tampered",
        "missing_file",
        "invalid_manifest",
        "untracked_document",
        "unreadable_file",
        "unsafe_link",
        "unreconciled_source",
        "requires_manual_verification",
        "unsupported_policy",
        "stale_snapshot",
    }
)
_PREREQUISITES = (
    "prazo de guarda aprovado para a categoria documental",
    "verificacao juridica e contratual",
    "backup integral comprovado com hash e restauracao testada",
    "segunda aprovacao independente da pessoa solicitante",
    "bloqueio de concorrencia e verificacao antes da movimentacao",
    "janela de reversao e trilha de auditoria assinada",
    "teste fisico no ambiente do cliente",
)


def _date(value: Any) -> datetime | None:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        instant = datetime.fromisoformat(value)
        if instant.tzinfo is None:
            # Manifestos antigos usam datetime.now() local sem timezone.
            instant = instant.astimezone()
        return instant.astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def simulate_retention(
    inventory: dict,
    *,
    min_age_days: int,
    include_duplicate_review: bool = False,
    now: datetime | None = None,
) -> dict:
    """Analisa somente o lote auditado, sem afirmar completude da pasta."""
    if type(min_age_days) is not int or not 1 <= min_age_days <= 36500:
        raise ValueError("Informe um prazo hipotetico de 1 a 36500 dias.")
    if type(include_duplicate_review) is not bool:
        raise ValueError("Indicador de duplicatas invalido.")
    now = now or datetime.now(UTC)
    if now.tzinfo is None:
        raise ValueError("Data de referencia precisa de fuso horario.")
    now = now.astimezone(UTC)
    if not isinstance(inventory, dict) or not isinstance(inventory.get("items"), list):
        raise ValueError("Inventario nao disponivel.")

    candidates = []
    categories = {
        "review_retention": 0,
        "review_duplicate": 0,
        "hold": 0,
        "manual_investigation": 0,
    }
    for item in inventory["items"]:
        if not isinstance(item, dict):
            continue
        status = item.get("status", "")
        ref = item.get("export_id", "")
        timestamp = _date(item.get("created_at"))
        age_days = max((now - timestamp).days, 0) if timestamp is not None else None
        if status not in _KNOWN_STATES or status in _UNSAFE or timestamp is None:
            decision = "manual_investigation"
            reason = "Integridade, metadados ou tempo sem prova suficiente."
        elif timestamp > now:
            decision = "hold"
            reason = "Data futura; rever relogio da origem."
        elif status in _REVIEWABLE and (now - timestamp) >= timedelta(days=min_age_days):
            decision = "review_retention"
            reason = "Revisao antiga ou fonte excluida; apenas triagem."
        elif (
            include_duplicate_review
            and item.get("duplicate_of")
            and (now - timestamp) >= timedelta(days=min_age_days)
        ):
            decision = "review_duplicate"
            reason = "Conteudo identico; referencia original deve ser preservada."
        else:
            decision = "hold"
            reason = "Preservar (vigente, recente ou sem criterio de triagem)."
        categories[decision] += 1
        candidates.append(
            {
                "export_id": ref,
                "quote_id": item.get("quote_id"),
                "format": item.get("format"),
                "status": status,
                "age_days": age_days,
                "decision": decision,
                "reason": reason,
                "duplicate_of": item.get("duplicate_of"),
                "file_sha256": item.get("file_sha256"),
            }
        )
    # Snapshot não é token de aprovação; serve só para comparar simulações.
    payload = json.dumps(
        {
            "version": _SIMULATION_VERSION,
            "days": min_age_days,
            "duplicate": include_duplicate_review,
            "scanned": inventory.get("scanned"),
            "truncated": inventory.get("truncated"),
            "batch": candidates,
            # Metadados relevantes também participam do fingerprint,
            # mesmo quando uma data muda sem alterar age_days.
            "source_records": inventory["items"],
            "at_date": now.date().isoformat(),
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return {
        "version": _SIMULATION_VERSION,
        "mode": "simulation_only",
        "execution_enabled": False,
        "destructive_actions": [],
        "min_age_days_hypothetical": min_age_days,
        "include_duplicate_review": include_duplicate_review,
        "as_of": now.isoformat(),
        "preview_sha256": digest,
        "items": candidates,
        "counts": categories,
        "scanned": inventory.get("scanned", len(candidates)),
        "inventory_status_counts": inventory.get("status_counts", {}),
        "offset": inventory.get("offset", 0),
        "limit": inventory.get("limit", len(candidates)),
        "truncated": bool(inventory.get("truncated")) or inventory.get("next_offset") is not None,
        "next_offset": inventory.get("next_offset"),
        "can_apply": False,
        "missing_prerequisites": list(_PREREQUISITES),
        "message": "Somente simulacao. Nenhum documento foi excluido ou movido.",
    }
