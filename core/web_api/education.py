"""Local, versioned records for the Celsius Educação web workspace."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from core.sqlite_store import connect

router = APIRouter(prefix="/education", tags=["education"])

KINDS = {"students", "cases", "plans", "sessions", "attendance", "reports", "documents"}
_SCHEMA = """
CREATE TABLE IF NOT EXISTS education_records (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    student_id TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS education_records_kind_updated
    ON education_records(kind, updated_at DESC);
CREATE INDEX IF NOT EXISTS education_records_student
    ON education_records(student_id, kind);
CREATE TABLE IF NOT EXISTS education_record_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    saved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS education_record_versions_record
    ON education_record_versions(record_id, id DESC);
"""


class EducationRecordCreate(BaseModel):
    kind: str = Field(min_length=1, max_length=30)
    student_id: str = Field(default="", max_length=64)
    title: str = Field(min_length=1, max_length=180)
    fields: dict[str, str] = Field(default_factory=dict)

    @field_validator("fields")
    @classmethod
    def validate_fields(cls, fields: dict[str, str]) -> dict[str, str]:
        if len(fields) > 40 or any(
            len(key) > 60 or len(value) > 8_000 for key, value in fields.items()
        ):
            raise ValueError("Os campos do registro excedem o limite permitido.")
        return fields


class EducationRecordUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    student_id: str | None = Field(default=None, max_length=64)
    fields: dict[str, str] | None = None

    @field_validator("fields")
    @classmethod
    def validate_fields(cls, fields: dict[str, str] | None) -> dict[str, str] | None:
        if fields is not None and (
            len(fields) > 40
            or any(len(key) > 60 or len(value) > 8_000 for key, value in fields.items())
        ):
            raise ValueError("Os campos do registro excedem o limite permitido.")
        return fields


def _owner(request: Request) -> tuple[str, bool]:
    user = getattr(request.state, "current_user", None)
    if user is None:
        return "local", True
    role = getattr(user, "role", "")
    role_value = getattr(role, "value", role)
    return str(getattr(user, "id", "local")), str(role_value).casefold() == "admin"


def _database(request: Request):
    settings = request.app.state.settings
    return settings.data_dir / "education_records.db"


def _init(connection) -> None:
    connection.executescript(_SCHEMA)


def _decode(row) -> dict:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "student_id": row["student_id"],
        "title": row["title"],
        "fields": json.loads(row["payload"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _get(connection, record_id: str, owner_id: str, is_admin: bool):
    sql = "SELECT * FROM education_records WHERE id = ?"
    args: tuple = (record_id,)
    if not is_admin:
        sql += " AND owner_id = ?"
        args += (owner_id,)
    return connection.execute(sql, args).fetchone()


def _validate_student(connection, student_id: str, owner_id: str, is_admin: bool) -> None:
    if not student_id:
        return
    row = _get(connection, student_id, owner_id, is_admin)
    if row is None or row["kind"] != "students":
        raise HTTPException(
            status_code=422, detail="Selecione um estudante cadastrado neste espaço."
        )


@router.get("/records")
def list_records(
    request: Request,
    kind: str = Query(default="", max_length=30),
    student_id: str = Query(default="", max_length=64),
    search: str = Query(default="", max_length=120),
):
    if kind and kind not in KINDS:
        raise HTTPException(status_code=422, detail="Módulo educacional inválido.")
    owner_id, is_admin = _owner(request)
    with connect(_database(request), exact_path=True) as connection:
        _init(connection)
        sql = "SELECT * FROM education_records WHERE 1 = 1"
        args: list[str] = []
        if not is_admin:
            sql += " AND owner_id = ?"
            args.append(owner_id)
        if kind:
            sql += " AND kind = ?"
            args.append(kind)
        if student_id:
            sql += " AND student_id = ?"
            args.append(student_id)
        rows = connection.execute(sql + " ORDER BY updated_at DESC", args).fetchall()
        items = [_decode(row) for row in rows]
        needle = search.strip().casefold()
        if needle:
            items = [
                item for item in items if needle in json.dumps(item, ensure_ascii=False).casefold()
            ]
        counts = {
            row["record_id"]: row["count"]
            for row in connection.execute(
                "SELECT record_id, COUNT(*) AS count FROM education_record_versions GROUP BY record_id"
            ).fetchall()
        }
        for item in items:
            item["version_count"] = counts.get(item["id"], 0)
    return {"ok": True, "items": items}


@router.post("/records", status_code=201)
def create_record(payload: EducationRecordCreate, request: Request):
    if payload.kind not in KINDS:
        raise HTTPException(status_code=422, detail="Módulo educacional inválido.")
    if payload.kind == "students" and payload.student_id:
        raise HTTPException(
            status_code=422, detail="O cadastro de estudante não pode depender de outro estudante."
        )
    if payload.kind != "students" and not payload.student_id:
        raise HTTPException(status_code=422, detail="Vincule o registro a um estudante.")
    owner_id, is_admin = _owner(request)
    record_id = uuid.uuid4().hex
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    fields = {key.strip(): value.strip() for key, value in payload.fields.items()}
    with connect(_database(request), exact_path=True) as connection:
        _init(connection)
        _validate_student(connection, payload.student_id, owner_id, is_admin)
        connection.execute(
            "INSERT INTO education_records "
            "(id, owner_id, kind, student_id, title, payload, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record_id,
                owner_id,
                payload.kind,
                payload.student_id,
                payload.title.strip(),
                json.dumps(fields, ensure_ascii=False),
                now,
                now,
            ),
        )
        row = _get(connection, record_id, owner_id, is_admin)
    return {"ok": True, "item": _decode(row)}


@router.patch("/records/{record_id}")
def update_record(record_id: str, payload: EducationRecordUpdate, request: Request):
    owner_id, is_admin = _owner(request)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect(_database(request), exact_path=True) as connection:
        _init(connection)
        row = _get(connection, record_id, owner_id, is_admin)
        if row is None:
            raise HTTPException(status_code=404, detail="Registro não encontrado.")
        fields = json.loads(row["payload"])
        connection.execute(
            "INSERT INTO education_record_versions (record_id, owner_id, payload, saved_at) "
            "VALUES (?, ?, ?, ?)",
            (
                record_id,
                row["owner_id"],
                json.dumps(
                    {
                        "title": row["title"],
                        "student_id": row["student_id"],
                        "fields": fields,
                    },
                    ensure_ascii=False,
                ),
                now,
            ),
        )
        changed_fields = (
            fields
            if payload.fields is None
            else {**fields, **{key.strip(): value.strip() for key, value in payload.fields.items()}}
        )
        student_id = payload.student_id if payload.student_id is not None else row["student_id"]
        if row["kind"] != "students" and not student_id:
            raise HTTPException(status_code=422, detail="Vincule o registro a um estudante.")
        _validate_student(connection, student_id, owner_id, is_admin)
        connection.execute(
            "UPDATE education_records SET student_id = ?, title = ?, payload = ?, updated_at = ? WHERE id = ?",
            (
                student_id,
                (payload.title or row["title"]).strip(),
                json.dumps(changed_fields, ensure_ascii=False),
                now,
                record_id,
            ),
        )
        updated = _get(connection, record_id, owner_id, is_admin)
    return {"ok": True, "item": _decode(updated)}


@router.get("/records/{record_id}/versions")
def record_versions(record_id: str, request: Request):
    owner_id, is_admin = _owner(request)
    with connect(_database(request), exact_path=True) as connection:
        _init(connection)
        if _get(connection, record_id, owner_id, is_admin) is None:
            raise HTTPException(status_code=404, detail="Registro não encontrado.")
        sql = "SELECT payload, saved_at FROM education_record_versions WHERE record_id = ?"
        args: tuple = (record_id,)
        if not is_admin:
            sql += " AND owner_id = ?"
            args += (owner_id,)
        rows = connection.execute(sql + " ORDER BY id DESC", args).fetchall()
    return {
        "ok": True,
        "items": [{**json.loads(row["payload"]), "saved_at": row["saved_at"]} for row in rows],
    }
