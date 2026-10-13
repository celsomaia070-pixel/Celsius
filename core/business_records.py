import json
import logging
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from core.json_persistence import locked_path
from core.legacy_storage import legacy_signature, require_unchanged_legacy
from core.module_access_context import current_access
from core.module_tool_access import require_sources
from core.modules import get_module_definition
from core.settings import get_settings
from core.sqlite_store import connect, db_path_for
from core.store_audit import record_write

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


@dataclass
class BusinessRecord:
    id: str
    module_id: str
    title: str
    fields: dict[str, str] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        now = _now()
        if not self.created_at:
            self.created_at = now
        if not self.updated_at:
            self.updated_at = now

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "BusinessRecord":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


class BusinessRecordService:
    """Cadastro local simples para registros empresariais por módulo."""

    def __init__(self, data_file: Path | None = None, settings: Any | None = None):
        require_sources()
        decision = current_access()
        if decision is not None and not (decision.grant.modules - {"memory"}):
            raise PermissionError("Sem permissão para consultar cadastros empresariais.")
        self.settings = settings or get_settings()
        self.data_file = (
            Path(data_file) if data_file else self.settings.data_dir / "business_records.json"
        )
        self._lock = threading.RLock()
        self._db_path = db_path_for(self.data_file)
        self._load()

    def _load(self) -> None:
        with self._lock, locked_path(self._db_path), connect(self.data_file) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS business_records "
                "(id TEXT PRIMARY KEY, module_id TEXT NOT NULL, payload TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS business_records_module ON business_records(module_id)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS business_records_meta "
                "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            imported = connection.execute(
                "SELECT value FROM business_records_meta WHERE key = 'legacy_imported'"
            ).fetchone()
            if imported:
                signature = connection.execute(
                    "SELECT value FROM business_records_meta WHERE key = 'legacy_signature'"
                ).fetchone()
                if signature is None:
                    # Bases migradas por uma versão intermediária que registrava
                    # apenas 'legacy_imported' não têm assinatura. Adota a atual
                    # como referência em vez de bloquear a abertura: o SQLite já
                    # contém os registros e o JSON foi preservado.
                    self._legacy_signature = self._signature()
                    logger.warning(
                        "Assinatura de cadastros legados ausente; adotada referência atual. "
                        "Alterações anteriores não puderam ser verificadas."
                    )
                    connection.execute(
                        "INSERT OR IGNORE INTO business_records_meta VALUES "
                        "('legacy_signature', ?)",
                        (json.dumps(self._legacy_signature),),
                    )
                else:
                    self._legacy_signature = json.loads(signature["value"])
                    self._check_legacy_signature()
                return
            if self.data_file.exists():
                if current_access() is not None:
                    raise PermissionError(
                        "A base de cadastros precisa ser preparada fora do chat antes "
                        "do acesso seletivo. O arquivo original foi preservado."
                    )
                signature_before = self._signature()
                raw = json.loads(self.data_file.read_text(encoding="utf-8"))
                if not isinstance(raw, dict) or not isinstance(raw.get("records"), list):
                    raise ValueError("Base de cadastros legada inválida; migração cancelada.")
                for values in raw["records"]:
                    record = BusinessRecord.from_dict(values)
                    self._insert(connection, record)
                require_unchanged_legacy(self.data_file, signature_before)
            connection.execute("INSERT INTO business_records_meta VALUES ('legacy_imported', '1')")
            self._legacy_signature = self._signature()
            connection.execute(
                "INSERT INTO business_records_meta VALUES ('legacy_signature', ?)",
                (json.dumps(self._legacy_signature),),
            )

    def _signature(self) -> list[int] | None:
        return legacy_signature(self.data_file)

    def _check_legacy_signature(self) -> None:
        require_unchanged_legacy(self.data_file, self._legacy_signature)

    @staticmethod
    def _insert(connection, record: BusinessRecord) -> None:
        connection.execute(
            "INSERT INTO business_records (id, module_id, payload) VALUES (?, ?, ?)",
            (record.id, record.module_id, json.dumps(record.to_dict(), ensure_ascii=False)),
        )

    @staticmethod
    def _scope_filter() -> tuple[str, tuple[str, ...]]:
        from core.module_access import MODULE_ACCESS_NAMES
        from core.resource_access import current_principal

        decision = current_access()
        principal = current_principal()
        if decision is None and principal.id == "local":
            return "", ()
        require_sources()
        allowed = {source for source in MODULE_ACCESS_NAMES if principal.allows(source)}
        if decision is not None:
            allowed &= decision.grant.modules
        modules = tuple(sorted(allowed))
        if not modules:
            raise PermissionError("Sem permissão para consultar cadastros empresariais.")
        return " AND module_id IN (" + ",".join("?" for _ in modules) + ")", modules

    def _get(self, connection, record_id: str) -> BusinessRecord | None:
        clause, modules = self._scope_filter()
        row = connection.execute(
            "SELECT payload FROM business_records WHERE id = ?" + clause,  # nosec B608
            (record_id, *modules),
        ).fetchone()
        return BusinessRecord.from_dict(json.loads(row["payload"])) if row else None

    def save_generated_report(self, title: str, fields: dict[str, str]) -> BusinessRecord:
        """Insere a saída desta tarefa sem ler a coleção de relatórios."""
        from core.module_tool_access import report_sources

        sources = report_sources(fields.get("fonte_dados", ""))
        if not sources:
            raise PermissionError("Relatório sem fonte operacional definida.")
        require_sources(*sources)
        from core.resource_access import require_module

        require_module("reports", "write")
        record = BusinessRecord(
            id=str(uuid.uuid4())[:8],
            module_id="reports",
            title=title,
            fields=fields,
        )
        from core.transaction_audit import audit_operation

        with (
            self._lock,
            audit_operation("reports", "save_generated_report"),
            connect(self.data_file) as connection,
        ):
            self._check_legacy_signature()
            self._insert(connection, record)
        record_write(self.settings, "reports", "save_generated_report", "committed", value=record)
        return record

    def list_by_module(self, module_id: str) -> list[BusinessRecord]:
        from core.operation_control import cancellable_lock, check_control
        from core.query_page import RECORD_ORDER_SQL, controlled_query

        require_sources(module_id)
        self._check_legacy_signature()
        with (
            cancellable_lock(self._lock),
            connect(self.data_file) as connection,
            controlled_query(connection),
        ):
            rows = connection.execute(
                "SELECT payload FROM business_records WHERE module_id = ? ORDER BY "  # nosec B608
                + RECORD_ORDER_SQL,
                (module_id,),
            )
            records = []
            for row in rows:
                check_control()
                records.append(BusinessRecord.from_dict(json.loads(row["payload"])))
            check_control()
            return records

    def list_agenda_in_range(
        self, start: date, end: date, *, include_done: bool = False
    ) -> list[BusinessRecord]:
        """Filtra datas no SQLite; so desserializa compromissos do periodo.

        A funcao SQL usa o mesmo parser da agenda para preservar datas legadas,
        incluindo horas sem data que dependem do dia desta consulta.
        """
        from core.agenda import DONE_AGENDA_STATUSES, parse_agenda_datetime
        from core.operation_control import cancellable_lock, check_control
        from core.query_page import RECORD_ORDER_SQL, controlled_query

        if end < start:
            raise ValueError("A data final deve ser igual ou posterior à inicial.")
        require_sources("agenda")
        reference_day = date.today()

        def sql_datetime(raw):
            parsed = parse_agenda_datetime(raw if isinstance(raw, str) else "", today=reference_day)
            return parsed.isoformat(sep=" ") if parsed else None

        timestamp = "celsius_agenda_start(json_extract(payload, '$.fields.data_hora'))"
        where = "module_id = ? AND " + timestamp + " BETWEEN ? AND ?"
        arguments = [
            "agenda",
            start.isoformat() + " 00:00:00",
            end.isoformat() + " 23:59:59.999999",
        ]
        if not include_done:
            where += (
                " AND TRIM(COALESCE(json_extract(payload, '$.fields.status'), "
                "'Agendado')) NOT IN (?, ?)"
            )
            arguments.extend(sorted(DONE_AGENDA_STATUSES))
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy_signature()
            with controlled_query(connection):
                connection.create_function(
                    "celsius_agenda_start", 1, sql_datetime, deterministic=True
                )
                rows = connection.execute(
                    "SELECT payload FROM business_records WHERE "  # nosec B608
                    + where
                    + " ORDER BY "
                    + timestamp
                    + " ASC, "
                    + RECORD_ORDER_SQL,
                    arguments,
                )
                result = []
                for row in rows:
                    check_control()
                    result.append(BusinessRecord.from_dict(json.loads(row["payload"])))
                check_control()
                return result

    def read_agenda_page(
        self,
        *,
        search: str = "",
        status: str = "",
        start: date | None = None,
        end: date | None = None,
        include_done: bool = True,
        limit: int = 50,
        offset: int = 0,
        count_matches: bool = False,
    ):
        from core.agenda_pages import read_agenda_page
        from core.operation_control import cancellable_lock
        from core.query_page import controlled_query

        require_sources("agenda")
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy_signature()
            with controlled_query(connection):
                return read_agenda_page(
                    connection,
                    search=search,
                    status=status,
                    start=start,
                    end=end,
                    include_done=include_done,
                    limit=limit,
                    offset=offset,
                    count_matches=count_matches,
                )

    def list_due_agenda_records(self, now: datetime) -> list[BusinessRecord]:
        """Seleciona apenas avisos vencidos elegíveis, sem limitar quantidade."""
        from core.agenda_reminders import read_due_agenda_records
        from core.operation_control import cancellable_lock
        from core.query_page import controlled_query

        require_sources("agenda")
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy_signature()
            with controlled_query(connection):
                return read_due_agenda_records(connection, now=now)

    def get(self, record_id: str) -> BusinessRecord | None:
        self._scope_filter()
        self._check_legacy_signature()
        with self._lock, connect(self.data_file) as connection:
            return self._get(connection, record_id)

    def get_for_module(self, module_id: str, record_id: str) -> BusinessRecord | None:
        from core.operation_control import cancellable_lock
        from core.query_page import controlled_query

        require_sources(module_id)
        with (
            cancellable_lock(self._lock),
            connect(self.data_file) as connection,
            controlled_query(connection),
        ):
            self._check_legacy_signature()
            row = connection.execute(
                "SELECT payload FROM business_records WHERE module_id = ? AND id = ?",
                (module_id, record_id),
            ).fetchone()
            return BusinessRecord.from_dict(json.loads(row["payload"])) if row else None

    def save_record(
        self,
        module_id: str,
        title: str,
        fields: dict[str, str],
        record_id: str = "",
        *,
        expected_quote_revision: str | None = None,
    ) -> BusinessRecord:
        require_sources(module_id)
        from core.resource_access import require_module

        require_module(module_id, "write")
        self._check_legacy_signature()
        title = title.strip()
        if not title:
            raise ValueError("Titulo do registro e obrigatorio.")
        if get_module_definition(module_id) is None:
            raise ValueError("Modulo desconhecido.")

        from core.transaction_audit import audit_operation

        with (
            self._lock,
            audit_operation(module_id, "save_record"),
            connect(self.data_file) as connection,
        ):
            connection.execute("BEGIN IMMEDIATE")
            record = self._get(connection, record_id) if record_id else None
            if record_id and record is None:
                raise ValueError("Registro não encontrado nas fontes autorizadas.")
            if record is not None:
                if record.module_id != module_id:
                    raise ValueError("O registro pertence a outro módulo.")
                if expected_quote_revision is not None:
                    if module_id != "quotes":
                        raise ValueError("Versao condicional somente para orcamentos.")
                    if record.fields.get("versao", "0") != expected_quote_revision:
                        raise ValueError("Orcamento foi alterado por outra sessao; recarregue.")
                record.title = title
                record.fields = {key: value.strip() for key, value in fields.items()}
                record.updated_at = _now()
            else:
                record = BusinessRecord(
                    id=str(uuid.uuid4())[:8],
                    module_id=module_id,
                    title=title,
                    fields={key: value.strip() for key, value in fields.items()},
                )
                self._insert(connection, record)
            connection.execute(
                "UPDATE business_records SET payload = ? WHERE id = ? AND module_id = ?",
                (json.dumps(record.to_dict(), ensure_ascii=False), record.id, module_id),
            )
        record_write(self.settings, module_id, "save_record", "committed", value=record)
        return record

    def delete(self, record_id: str, *, expected_quote_revision: str | None = None) -> bool:
        from contextlib import ExitStack

        from core.transaction_audit import audit_operation, current_operation

        self._scope_filter()
        self._check_legacy_signature()
        with self._lock, ExitStack() as context, connect(self.data_file) as connection:
            connection.execute("BEGIN IMMEDIATE")
            record = self._get(connection, record_id)
            if record is None:
                return False
            require_sources(record.module_id)
            from core.resource_access import require_module

            require_module(record.module_id, "write")
            if expected_quote_revision is not None:
                if record.module_id != "quotes":
                    raise ValueError("Versao condicional somente para orcamentos.")
                if record.fields.get("versao", "0") != expected_quote_revision:
                    raise ValueError("Orcamento foi alterado por outra sessao; recarregue.")
            context.enter_context(audit_operation(record.module_id, "delete"))
            connection.set_audit_operation(current_operation())
            connection.execute("DELETE FROM business_records WHERE id = ?", (record_id,))
        record_write(self.settings, record.module_id, "delete", "committed", value=record)
        return True

    def search(self, module_id: str, term: str) -> list[BusinessRecord]:
        query = term.strip().lower()
        records = self.list_by_module(module_id)
        if not query:
            return records
        return [
            record
            for record in records
            if query in record.title.lower()
            or any(query in value.lower() for value in record.fields.values())
        ]

    def search_page(
        self,
        module_id: str,
        term: str = "",
        *,
        limit: int = 50,
        offset: int = 0,
        field_filters: dict[str, str] | None = None,
    ):
        from core.operation_control import cancellable_lock, check_control
        from core.query_page import RECORD_ORDER_SQL, QueryPage, controlled_query, page_bounds
        from core.record_query_indexes import ready, require_valid_records

        require_sources(module_id)
        limit, offset = page_bounds(limit, offset)
        query = term.strip().lower()
        clauses = ["module_id = ?"]
        arguments = [module_id]
        if query:
            clauses.append(
                "(instr(celsius_lower(json_extract(payload, '$.title')), ?) > 0 OR EXISTS "
                "(SELECT 1 FROM json_each(payload, '$.fields') "
                "WHERE instr(celsius_lower(value), ?) > 0))"
            )
            arguments.extend((query, query))
        for key, value in (field_filters or {}).items():
            if not value.strip():
                continue
            clauses.append(
                "celsius_lower(COALESCE((SELECT value FROM json_each(payload, '$.fields') "
                "WHERE key = ?), ?)) = ?"
            )
            defaults = {"status": "Ativo", "tipo": "Outro"} if module_id == "customers" else {}
            default = defaults.get(key, "")
            arguments.extend((key, default, value.strip().lower()))
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy_signature()
            with controlled_query(connection):
                # WAL snapshot: index readiness, corruption preflight and page
                # must observe the same committed state across processes.
                # BEGIN DEFERRED doesn't block concurrent SQLite writers.
                connection.execute("BEGIN")
                if ready(connection):
                    # The partial sort index excludes malformed rows. Preserve
                    # legacy fail-on-read behavior before returning any page.
                    require_valid_records(connection, module_id)
                    clauses.append("json_valid(payload)")
                rows = connection.execute(
                    "SELECT payload FROM business_records WHERE "  # nosec B608
                    + " AND ".join(clauses)
                    + " ORDER BY "
                    + RECORD_ORDER_SQL
                    + " LIMIT ? OFFSET ?",
                    (*arguments, limit + 1, offset),
                ).fetchall()
                items = [
                    BusinessRecord.from_dict(json.loads(row["payload"])) for row in rows[:limit]
                ]
                check_control()
        return QueryPage(items, offset, limit, len(rows) > limit)

    def search_customer_view(
        self, search="", *, status="", limit=50, offset=0, count_matches=False
    ):
        from core.operation_control import cancellable_lock
        from core.relationship_views import _read_view

        require_sources("customers")
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy_signature()
            return _read_view(
                connection,
                "customers",
                _now(),
                search=search,
                status=status,
                limit=limit,
                offset=offset,
                count_matches=count_matches,
            )


_business_record_service: BusinessRecordService | None = None


def get_business_record_service() -> BusinessRecordService:
    global _business_record_service
    if _business_record_service is None:
        _business_record_service = BusinessRecordService()
    return _business_record_service


def reset_business_record_service() -> None:
    global _business_record_service
    _business_record_service = None
