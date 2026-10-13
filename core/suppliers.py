import json
import sqlite3
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from core.file_security import validate_managed_path
from core.json_persistence import locked_path, read_json
from core.legacy_storage import legacy_signature, require_unchanged_legacy
from core.module_tool_access import protect_service, protect_source
from core.operation_control import cancellable_lock, check_control
from core.settings import get_settings
from core.sqlite_store import connect, db_path_for


def _now() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")


@dataclass
class Supplier:
    id: str
    nome: str
    contato: str = ""
    telefone: str = ""
    email: str = ""
    categoria: str = ""
    documento: str = ""
    produtos: str = ""
    prazo_pagamento: str = ""
    lead_time_dias: str = ""
    status: str = "Ativo"
    observacoes: str = ""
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
    def from_dict(cls, data: dict) -> "Supplier":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@protect_service("suppliers")
class SupplierService:
    def __init__(self, data_file: Path | None = None, settings: Any | None = None):
        self.settings = settings or get_settings()
        self.data_file = Path(data_file) if data_file else self.settings.data_dir / "suppliers.json"
        self.data_file = validate_managed_path(self.data_file, data_root=self.data_file.parent)
        self._db_path = validate_managed_path(
            db_path_for(self.data_file), data_root=self.data_file.parent
        )
        self._lock = threading.RLock()
        self._load()

    def _load(self) -> None:
        with self._lock, locked_path(self._db_path), connect(self.data_file) as connection:
            check_control()
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS suppliers (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS suppliers_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            imported = connection.execute(
                "SELECT value FROM suppliers_meta WHERE key = 'legacy_imported'"
            ).fetchone()
            if imported:
                row = connection.execute(
                    "SELECT value FROM suppliers_meta WHERE key = 'legacy_signature'"
                ).fetchone()
                if row is None:
                    raise RuntimeError("Migração de fornecedores sem assinatura; verificar a base.")
                self._legacy_signature = json.loads(row["value"])
                self._check_legacy()
                return

            signature = legacy_signature(self.data_file)
            raw = read_json(self.data_file, {"suppliers": []})
            if not isinstance(raw, dict) or not isinstance(raw.get("suppliers"), list):
                raise ValueError("Base de fornecedores legada inválida; migração cancelada.")
            for values in raw["suppliers"]:
                check_control()
                if not isinstance(values, dict):
                    raise ValueError("Fornecedor legado inválido; esperado um objeto.")
                if any(
                    not isinstance(value, str)
                    for key, value in values.items()
                    if key in Supplier.__dataclass_fields__
                ):
                    raise ValueError("Fornecedor legado inválido; campos devem ser texto.")
                if not values.get("id", "").strip() or not values.get("nome", "").strip():
                    raise ValueError(
                        "Fornecedor legado inválido; identificação e nome obrigatórios."
                    )
                self._insert(connection, Supplier.from_dict(values))
            require_unchanged_legacy(self.data_file, signature)
            connection.execute("INSERT INTO suppliers_meta VALUES ('legacy_imported', '1')")
            connection.execute(
                "INSERT INTO suppliers_meta VALUES ('legacy_signature', ?)",
                (json.dumps(signature),),
            )
            check_control()
            self._legacy_signature = signature

    def _check_legacy(self) -> None:
        require_unchanged_legacy(self.data_file, self._legacy_signature)

    @staticmethod
    def _insert(connection: sqlite3.Connection, supplier: Supplier) -> None:
        connection.execute(
            "INSERT INTO suppliers VALUES (?, ?)",
            (supplier.id, json.dumps(supplier.to_dict(), ensure_ascii=False)),
        )

    @staticmethod
    def _get(connection: sqlite3.Connection, supplier_id: str) -> Supplier | None:
        row = connection.execute(
            "SELECT payload FROM suppliers WHERE id = ?", (supplier_id,)
        ).fetchone()
        return Supplier.from_dict(json.loads(row["payload"])) if row else None

    def list_all(self) -> list[Supplier]:
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy()
            suppliers = []
            for row in connection.execute("SELECT payload FROM suppliers"):
                check_control()
                suppliers.append(Supplier.from_dict(json.loads(row["payload"])))
            check_control()
            return sorted(suppliers, key=lambda supplier: supplier.nome.lower())

    def get(self, supplier_id: str) -> Supplier | None:
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy()
            supplier = self._get(connection, supplier_id)
            check_control()
            return supplier

    def add(
        self,
        nome: str,
        contato: str = "",
        telefone: str = "",
        email: str = "",
        categoria: str = "",
        documento: str = "",
        produtos: str = "",
        prazo_pagamento: str = "",
        lead_time_dias: str = "",
        status: str = "Ativo",
        observacoes: str = "",
    ) -> Supplier:
        nome = nome.strip()
        if not nome:
            raise ValueError("Nome do fornecedor e obrigatorio.")

        with self._lock, connect(self.data_file) as connection:
            check_control()
            connection.execute("BEGIN IMMEDIATE")
            self._check_legacy()
            supplier = Supplier(
                id=str(uuid.uuid4())[:8],
                nome=nome,
                contato=contato.strip(),
                telefone=telefone.strip(),
                email=email.strip(),
                categoria=categoria.strip(),
                documento=documento.strip(),
                produtos=produtos.strip(),
                prazo_pagamento=prazo_pagamento.strip(),
                lead_time_dias=lead_time_dias.strip(),
                status=status.strip() or "Ativo",
                observacoes=observacoes.strip(),
            )
            self._insert(connection, supplier)
            check_control()
            return supplier

    def update(
        self,
        supplier_id: str,
        nome: str,
        contato: str = "",
        telefone: str = "",
        email: str = "",
        categoria: str = "",
        documento: str = "",
        produtos: str = "",
        prazo_pagamento: str = "",
        lead_time_dias: str = "",
        status: str = "Ativo",
        observacoes: str = "",
    ) -> Supplier | None:
        nome = nome.strip()
        if not nome:
            raise ValueError("Nome do fornecedor e obrigatorio.")

        with self._lock, connect(self.data_file) as connection:
            check_control()
            connection.execute("BEGIN IMMEDIATE")
            self._check_legacy()
            supplier = self._get(connection, supplier_id)
            if supplier is None:
                return None

            supplier.nome = nome
            supplier.contato = contato.strip()
            supplier.telefone = telefone.strip()
            supplier.email = email.strip()
            supplier.categoria = categoria.strip()
            supplier.documento = documento.strip()
            supplier.produtos = produtos.strip()
            supplier.prazo_pagamento = prazo_pagamento.strip()
            supplier.lead_time_dias = lead_time_dias.strip()
            supplier.status = status.strip() or "Ativo"
            supplier.observacoes = observacoes.strip()
            supplier.updated_at = _now()
            connection.execute(
                "UPDATE suppliers SET payload = ? WHERE id = ?",
                (json.dumps(supplier.to_dict(), ensure_ascii=False), supplier.id),
            )
            check_control()
            return supplier

    def delete(self, supplier_id: str) -> bool:
        with self._lock, connect(self.data_file) as connection:
            check_control()
            connection.execute("BEGIN IMMEDIATE")
            self._check_legacy()
            result = connection.execute("DELETE FROM suppliers WHERE id = ?", (supplier_id,))
            check_control()
            return result.rowcount > 0

    def search(self, term: str) -> list[Supplier]:
        query = term.strip().lower()
        if not query:
            return self.list_all()

        with cancellable_lock(self._lock):
            return [
                supplier
                for supplier in self.list_all()
                if query in supplier.nome.lower()
                or query in supplier.contato.lower()
                or query in supplier.email.lower()
                or query in supplier.categoria.lower()
                or query in supplier.documento.lower()
                or query in supplier.produtos.lower()
                or query in supplier.status.lower()
            ]

    def search_page(
        self,
        term: str = "",
        *,
        limit: int = 50,
        offset: int = 0,
        status: str = "",
        category: str = "",
    ):
        from core.query_page import QueryPage, controlled_query, page_bounds

        limit, offset = page_bounds(limit, offset)
        query = term.strip().lower()
        clauses: list[str] = []
        arguments: list[str] = []
        if query:
            # São os mesmos campos pesquisáveis de search(), sem incluir chaves do JSON.
            fields = ("nome", "contato", "email", "categoria", "documento", "produtos", "status")
            clauses.append(
                "("
                + " OR ".join(
                    "instr(celsius_lower(json_extract(payload, ?)), ?) > 0" for _ in fields
                )
                + ")"
            )
            for name in fields:
                arguments.extend((f"$.{name}", query))
        for name, value, default in (("status", status, "Ativo"), ("categoria", category, "")):
            if value.strip():
                clauses.append("celsius_lower(COALESCE(json_extract(payload, ?), ?)) = ?")
                arguments.extend((f"$.{name}", default, value.strip().lower()))
        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy()
            with controlled_query(connection):
                where = " WHERE " + " AND ".join(clauses) if clauses else ""
                rows = connection.execute(
                    "SELECT payload FROM suppliers"  # nosec B608
                    + where
                    + " ORDER BY celsius_lower(json_extract(payload, '$.nome')), rowid ASC "
                    "LIMIT ? OFFSET ?",
                    (*arguments, limit + 1, offset),
                ).fetchall()
                items = [Supplier.from_dict(json.loads(row["payload"])) for row in rows[:limit]]
                check_control()
        return QueryPage(items, offset, limit, len(rows) > limit)

    def search_view(self, search="", *, status="", limit=50, offset=0, count_matches=False):
        from core.relationship_views import _read_view

        with cancellable_lock(self._lock), connect(self.data_file) as connection:
            self._check_legacy()
            return _read_view(
                connection,
                "suppliers",
                _now(),
                search=search,
                status=status,
                limit=limit,
                offset=offset,
                count_matches=count_matches,
            )


_supplier_service: SupplierService | None = None


@protect_source("suppliers")
def get_supplier_service() -> SupplierService:
    global _supplier_service
    if _supplier_service is None:
        _supplier_service = SupplierService()
    return _supplier_service


def reset_supplier_service() -> None:
    global _supplier_service
    _supplier_service = None
