"""Fail-closed policy for explicit *public research* network operations.

The user's "local/offline obrigatório" preference is a hard restriction for
public research, not permission to expose private module contents when online.
Other outbound features (delivery/voice/auth) retain their distinct policies.
"""

from __future__ import annotations

from typing import Any

from core.settings import get_settings

OFFLINE_RESEARCH_MESSAGE = (
    "Pesquisa externa indisponível: o modo local/offline obrigatório está ativo. "
    "Para consultar fontes públicas na internet, altere essa preferência nas "
    "Configurações do Celsius. Não foram consultadas fontes externas."
)


class ResearchOfflineError(PermissionError):
    """An outbound public research request is prohibited by local policy."""


def public_research_allowed(settings: Any = None) -> bool:
    settings = settings if settings is not None else get_settings()
    return not bool(getattr(settings.customer, "local_offline_required", True))


def require_public_research(settings: Any = None) -> None:
    if not public_research_allowed(settings):
        raise ResearchOfflineError(OFFLINE_RESEARCH_MESSAGE)
