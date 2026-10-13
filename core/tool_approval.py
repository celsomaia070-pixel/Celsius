"""One-time, user-mediated approvals for sensitive assistant tools."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

APPROVAL_REQUIRED_PREFIX = "__CELSIUS_APPROVAL_REQUIRED__"

# Every tool that crosses the local trust boundary or changes persisted data
# requires an explicit, one-time user confirmation.
SENSITIVE_TOOLS = frozenset(
    {
        "abrir_no_navegador",
        "adicionar_item_estoque",
        "cadastrar_cliente",
        "cadastrar_fornecedor",
        "cadastrar_orcamento",
        "cadastrar_processo_prazo",
        "cadastrar_produto_servico",
        "criar_compromisso_agenda",
        "criar_editar_arquivo",
        "entrada_estoque",
        "executar_codigo",
        "indexar_documento",
        "marcar_lembrete_agenda",
        "preencher_documento",
        "preencher_documento_com_fontes",
        "remover_documento",
        "saida_estoque",
        "salvar_memoria",
    }
)
_COMMAND = re.compile(r"^\s*(AUTORIZAR|CANCELAR)\s+([A-Z0-9]{6,12})\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class PendingToolApproval:
    code: str
    tool: str
    arguments: dict[str, Any]
    created_at: float
    scope: str = ""
    authorization: dict[str, Any] | None = None
    proposal_digest: str = ""
    expires_at: float = 0


class ToolApprovalStore:
    def __init__(self, ttl_seconds: int = 300, *, path: Path | None = None):
        self.ttl_seconds = ttl_seconds
        self._pending: dict[str, PendingToolApproval] = {}
        self._lock = threading.RLock()
        self.path = path
        if path is not None:
            from core.sqlite_store import connect

            with connect(path) as db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS tool_approvals ("
                    "code TEXT PRIMARY KEY, scope TEXT NOT NULL, expires REAL NOT NULL, "
                    "checkpoint TEXT NOT NULL)"
                )

    def request(
        self,
        tool: str,
        arguments: dict[str, Any],
        *,
        scope: str = "",
    ) -> PendingToolApproval:
        with self._lock:
            from core.module_access_checkpoint import access_scope, capture_access, digest_proposal
            from core.module_access_context import current_agent_mode

            self._purge()
            code = secrets.token_hex(4).upper()
            authorization = capture_access(mode=current_agent_mode())
            arguments = json.loads(json.dumps(arguments, ensure_ascii=False))
            request = PendingToolApproval(
                code,
                tool,
                arguments,
                time.time() if self.path is not None else time.monotonic(),
                access_scope(scope),
                authorization,
                digest_proposal(tool, arguments, authorization),
                time.time() + self.ttl_seconds,
            )
            if self.path is None:
                self._pending[code] = request
            else:
                from dataclasses import asdict

                from core.sqlite_store import connect

                with connect(self.path) as db:
                    db.execute(
                        "INSERT INTO tool_approvals VALUES (?, ?, ?, ?)",
                        (
                            code,
                            request.scope,
                            request.expires_at,
                            json.dumps(asdict(request), ensure_ascii=False),
                        ),
                    )
            return request

    def pending_for_scope(
        self, *, scope: str, tools: frozenset[str] = frozenset()
    ) -> tuple[PendingToolApproval, ...]:
        """Read-only scoped lookup; never grants consent or consumes approvals."""
        from core.module_access_checkpoint import access_scope, digest_proposal

        with self._lock:
            authorized_scope = access_scope(scope)
            self._purge()
            if self.path is not None:
                from core.sqlite_store import connect

                with connect(self.path) as db:
                    records = [
                        json.loads(row["checkpoint"])
                        for row in db.execute(
                            "SELECT checkpoint FROM tool_approvals WHERE scope=? AND expires>?",
                            (authorized_scope, time.time()),
                        )
                    ]
                pending = [PendingToolApproval(**record) for record in records]
            else:
                pending = [
                    item for item in self._pending.values() if item.scope == authorized_scope
                ]
            return tuple(
                item
                for item in pending
                if (not tools or item.tool in tools)
                and item.proposal_digest
                == digest_proposal(item.tool, item.arguments, item.authorization)
            )

    def parse_command(self, text: str) -> tuple[str, str] | None:
        match = _COMMAND.fullmatch(text or "")
        if not match:
            return None
        return match.group(1).upper(), match.group(2).upper()

    def consume(self, code: str, *, scope: str = "") -> PendingToolApproval | None:
        with self._lock:
            from core.module_access_checkpoint import access_scope, digest_proposal

            scope = access_scope(scope)
            self._purge()
            if self.path is not None:
                from core.sqlite_store import connect

                with connect(self.path) as db:
                    db.execute("BEGIN IMMEDIATE")
                    row = db.execute(
                        "SELECT checkpoint FROM tool_approvals WHERE code=? AND scope=? AND expires>?",
                        (code.upper(), scope, time.time()),
                    ).fetchone()
                    if row is None:
                        return None
                    pending: PendingToolApproval | None = PendingToolApproval(
                        **json.loads(row["checkpoint"])
                    )
                    db.execute("DELETE FROM tool_approvals WHERE code=?", (code.upper(),))
            else:
                pending = self._pending.get(code.upper())
            if pending is None:
                return None
            if pending.scope and pending.scope != scope:
                return None
            self._pending.pop(code.upper(), None)
            if pending.proposal_digest != digest_proposal(
                pending.tool, pending.arguments, pending.authorization
            ):
                return None
            return pending

    def cancel(self, code: str, *, scope: str = "") -> bool:
        return self.consume(code, scope=scope) is not None

    def _purge(self) -> None:
        if self.path is not None:
            from core.sqlite_store import connect

            with connect(self.path) as db:
                db.execute("DELETE FROM tool_approvals WHERE expires<=?", (time.time(),))
            return
        cutoff = time.monotonic() - self.ttl_seconds
        expired = [code for code, item in self._pending.items() if item.created_at < cutoff]
        for code in expired:
            self._pending.pop(code, None)


_ACTION_LABELS = {
    "abrir_no_navegador": "Abrir uma página no navegador",
    "adicionar_item_estoque": "Cadastrar um item no estoque",
    "cadastrar_cliente": "Cadastrar um cliente",
    "cadastrar_fornecedor": "Cadastrar um fornecedor",
    "cadastrar_orcamento": "Cadastrar um orçamento",
    "cadastrar_processo_prazo": "Cadastrar um processo ou prazo",
    "cadastrar_produto_servico": "Cadastrar um produto ou serviço",
    "criar_compromisso_agenda": "Criar um compromisso na agenda",
    "criar_editar_arquivo": "Criar ou editar um arquivo",
    "entrada_estoque": "Registrar uma entrada no estoque",
    "saida_estoque": "Registrar uma saída no estoque",
    "executar_codigo": "Executar o código solicitado",
    "indexar_documento": "Adicionar um documento à base de consulta",
    "marcar_lembrete_agenda": "Alterar um lembrete na agenda",
    "preencher_documento": "Preencher um documento",
    "preencher_documento_com_fontes": "Preencher um documento com as fontes autorizadas",
    "remover_documento": "Remover um documento da base",
    "salvar_memoria": "Salvar uma informação nas memórias",
    "listar_agenda": "Consultar os compromissos da agenda",
}
_ARGUMENT_LABELS = {
    "titulo": "Título",
    "data_hora": "Data e hora",
    "cliente": "Cliente",
    "responsavel": "Responsável",
    "local": "Local",
    "observacoes": "Observações",
    "lembrete_minutos": "Antecedência do lembrete (minutos)",
    "url": "Página",
    "item_id": "Item selecionado",
    "quantidade": "Quantidade",
    "nome": "Nome",
    "caminho": "Arquivo",
    "caminho_arquivo": "Arquivo",
    "codigo": "Código solicitado",
    "conteudo": "Conteúdo",
    "destinatario": "Destinatário",
    "mensagem": "Mensagem",
    "dias": "Período em dias",
    "todos": "Todos os compromissos",
}


def _approval_details(arguments: dict[str, Any], prefix: str = "") -> list[str]:
    lines = []
    for name, value in arguments.items():
        label = _ARGUMENT_LABELS.get(name, str(name).replace("_", " ").capitalize())
        label = prefix + label
        if re.search(r"senha|password|secret|token|credential|api_key", str(name), re.I):
            lines.append(f"- {label}: [informação protegida]")
        elif isinstance(value, dict):
            lines.extend(_approval_details(value, prefix=label + " / "))
        elif isinstance(value, list):
            for index, item in enumerate(value, 1):
                lines.extend(_approval_details({str(index): item}, prefix=label + " / "))
        else:
            text = ("Sim" if value else "Não") if isinstance(value, bool) else str(value)
            lines.append(f"- {label}: {text}")
    return lines


def approval_message(request: PendingToolApproval) -> str:
    action = _ACTION_LABELS.get(request.tool, "Executar a ação solicitada")
    preview = "\n".join(_approval_details(request.arguments))
    if len(preview) > 1800:
        preview = (
            f"{preview[:1800]}\n[Prévia incompleta. Revise o pedido original antes de autorizar.]"
        )
    return (
        f"{APPROVAL_REQUIRED_PREFIX}\n"
        f"Preciso da sua confirmação para: **{action}**.\n\n"
        f"{preview}\n\n"
        f"Para executar exatamente esta acao, envie: AUTORIZAR {request.code}\n"
        f"Para descartar, envie: CANCELAR {request.code}\n"
        "A autorizacao expira em 5 minutos."
    )


_STORE = ToolApprovalStore()
_PERSISTENT_STORES: dict[str, ToolApprovalStore] = {}
_STORES_LOCK = threading.RLock()


def get_tool_approval_store(settings=None) -> ToolApprovalStore:
    from core.module_access_context import access_policy_enabled
    from core.settings import get_settings

    settings = settings or get_settings()
    if access_policy_enabled(settings):
        path = Path(settings.data_dir).resolve() / "tool_approvals.db"
        with _STORES_LOCK:
            if str(path) not in _PERSISTENT_STORES:
                _PERSISTENT_STORES[str(path)] = ToolApprovalStore(path=path)
            return _PERSISTENT_STORES[str(path)]
    return _STORE
