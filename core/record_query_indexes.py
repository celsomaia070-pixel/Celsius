"""Opt-in E7.3 indexing strategy for legacy JSON business records.

Do not install automatically in the live service. Both indexes are needed:
the valid-row sort index accelerates pagination without parsing malformed
payloads during writes; the invalid-row index allows an inexpensive
fail-closed check before any indexed result is returned.
"""

from __future__ import annotations

import sqlite3

from core.query_page import RECORD_SORT_EXPRESSION

VALID_SORT_INDEX = "business_records_valid_sort_e73"
INVALID_INDEX = "business_records_invalid_json_e73"

_VALID_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS "
    + VALID_SORT_INDEX
    + " ON business_records(module_id, "
    + RECORD_SORT_EXPRESSION
    + " DESC) WHERE json_valid(payload)"
)
_INVALID_INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS "
    + INVALID_INDEX
    + " ON business_records(module_id) WHERE NOT json_valid(payload)"
)


def create_staged_indexes(connection: sqlite3.Connection) -> None:
    """Build both indexes only on a caller-authorized database/copy.

    A savepoint atomically creates the pair. The caller still owns the outer
    connection transaction. Never called by normal service startup or web API.
    """
    # SQLite DDL can auto-commit outside an explicit transaction. Savepoint
    # keeps the pair atomic even if the second index fails to build.
    connection.execute("SAVEPOINT celsius_e73_indexes")
    try:
        connection.execute(_VALID_INDEX_SQL)
        connection.execute(_INVALID_INDEX_SQL)
    except BaseException:
        connection.execute("ROLLBACK TO SAVEPOINT celsius_e73_indexes")
        connection.execute("RELEASE SAVEPOINT celsius_e73_indexes")
        raise
    connection.execute("RELEASE SAVEPOINT celsius_e73_indexes")


def drop_staged_indexes(connection: sqlite3.Connection) -> None:
    """Atomically roll back the opt-in indexes; never called on startup.

    The caller must authorize this schema change and own the connection.
    Does not delete, rewrite, or reorder business records.
    """
    connection.execute("SAVEPOINT celsius_e74_index_rollback")
    try:
        connection.execute("DROP INDEX IF EXISTS " + VALID_SORT_INDEX)
        connection.execute("DROP INDEX IF EXISTS " + INVALID_INDEX)
    except BaseException:
        connection.execute("ROLLBACK TO SAVEPOINT celsius_e74_index_rollback")
        connection.execute("RELEASE SAVEPOINT celsius_e74_index_rollback")
        raise
    connection.execute("RELEASE SAVEPOINT celsius_e74_index_rollback")


def ready(connection: sqlite3.Connection) -> bool:
    """Fail closed to legacy SQL if the paired indexes are not installed."""
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='index' AND name IN (?, ?)",
        (VALID_SORT_INDEX, INVALID_INDEX),
    )
    return {row[0] for row in rows} == {VALID_SORT_INDEX, INVALID_INDEX}


def require_valid_records(connection: sqlite3.Connection, module_id: str) -> None:
    """Refuse indexed result if any row in the requested module is invalid.

    The partial invalid-row index prevents scanning valid records to check.
    Existing unindexed ORDER BY already fails with malformed JSON in that case.
    """
    if connection.execute(
        "SELECT 1 FROM business_records WHERE module_id = ? AND NOT json_valid(payload) LIMIT 1",
        (module_id,),
    ).fetchone():
        raise sqlite3.OperationalError("malformed JSON")
