"""E7.3: opt-in partial indexes preserve corrupt-JSON recovery and exact pages."""

import json
import sqlite3
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.operation_control import OperationCancelled, bind_control
from core.query_page import RECORD_ORDER_SQL, controlled_query
from core.record_query_indexes import (
    INVALID_INDEX,
    VALID_SORT_INDEX,
    create_staged_indexes,
    ready,
)
from core.settings import Settings
from core.sqlite_store import connect


@pytest.fixture
def service(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    store = BusinessRecordService(settings=settings)
    rows = [
        ("recent", "customers", "13/10/2026 12:00", "Àrea", "Ativo"),
        ("old", "customers", "09/10/2026 12:00", "Marília", "Inativo"),
        ("iso", "customers", "2026-10-11T12:00:00", "Água", "Ativo"),
        ("tie", "customers", "13/10/2026 12:00", "Équipe", "Ativo"),
        ("unknown", "customers", "", "Aço", "Ativo"),
        ("foreign", "quotes", "14/10/2026 12:00", "SIGILO", "Ativo"),
    ]
    with connect(store.data_file) as db:
        for row_id, module, date, term, status in rows:
            payload = {
                "id": row_id,
                "title": term,
                "updated_at": date,
                "module_id": module,
                "fields": {"status": status, "contato": term},
            }
            db.execute(
                "INSERT INTO business_records VALUES (?, ?, ?)",
                (row_id, module, json.dumps(payload, ensure_ascii=False)),
            )
    return store


def _page(store, **kw):
    result = store.search_page("customers", **kw)
    return ([item.id for item in result.items], result.has_more)


def test_indexes_not_installed_by_service_startup(service):
    with connect(service.data_file) as db:
        assert not ready(db)
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert VALID_SORT_INDEX not in names and INVALID_INDEX not in names


def test_staged_index_exact_pages_filters_and_unicode_and_query_plan(service):
    cases = [
        {},
        {"limit": 2},
        {"limit": 2, "offset": 2},
        {"limit": 2, "offset": 4},
        {"field_filters": {"status": "Ativo"}},
        {"term": "MARÍLIA"},
        {"term": "Água"},
        {"term": "not-present"},
    ]
    expected = [_page(service, **case) for case in cases]
    with connect(service.data_file) as db:
        create_staged_indexes(db)
        assert ready(db)
        with controlled_query(db):
            plan = [
                row["detail"]
                for row in db.execute(
                    "EXPLAIN QUERY PLAN SELECT payload FROM business_records "
                    "WHERE module_id=? AND json_valid(payload) ORDER BY "
                    + RECORD_ORDER_SQL
                    + " LIMIT 51",
                    ("customers",),
                )
            ]
            bad_plan = [
                row["detail"]
                for row in db.execute(
                    "EXPLAIN QUERY PLAN SELECT 1 FROM business_records "
                    "WHERE module_id=? AND NOT json_valid(payload) LIMIT 1",
                    ("customers",),
                )
            ]
    assert any(VALID_SORT_INDEX in step for step in plan), plan
    assert any(INVALID_INDEX in step for step in bad_plan), bad_plan
    assert [_page(service, **case) for case in cases] == expected
    assert "foreign" not in _page(service)[0]


def test_invalid_json_remains_writable_but_refuses_read_with_both_indexes(service):
    with connect(service.data_file) as db:
        create_staged_indexes(db)
        db.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            ("bad", "customers", "invalid-json"),
        )
    with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
        service.search_page("customers")
    with connect(service.data_file) as db:
        db.execute(
            "UPDATE business_records SET payload=? WHERE id='bad'",
            (
                json.dumps(
                    {
                        "id": "bad",
                        "module_id": "customers",
                        "title": "Repaired",
                        "updated_at": "10/10/2026 12:00",
                        "fields": {},
                    }
                ),
            ),
        )
    assert "bad" in _page(service)[0]
    with connect(service.data_file) as db:
        db.execute("UPDATE business_records SET payload='invalid-json' WHERE id='recent'")
    with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
        service.search_page("customers", term="unrelated")
    with connect(service.data_file) as db:
        db.execute("DELETE FROM business_records WHERE id='recent'")
    assert service.search_page("customers", limit=50).items


def test_invalid_other_module_does_not_block_customers(service):
    with connect(service.data_file) as db:
        create_staged_indexes(db)
        db.execute("UPDATE business_records SET payload='broken' WHERE id='foreign'")
    assert len(_page(service)[0]) == 5
    with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
        service.search_page("quotes")


def test_incomplete_staging_falls_back_to_legacy_read_and_does_not_hide_bad_rows(service):
    with connect(service.data_file) as db:
        create_staged_indexes(db)
        db.execute("DROP INDEX " + INVALID_INDEX)
        assert not ready(db)
        db.execute("INSERT INTO business_records VALUES ('bad', 'customers', 'bad')")
    with pytest.raises(sqlite3.OperationalError):
        service.search_page("customers")


def test_write_update_and_delete_preserve_index_consistency(service):
    with connect(service.data_file) as db:
        create_staged_indexes(db)
    with connect(service.data_file) as db:
        db.execute(
            "UPDATE business_records SET payload=? WHERE id='old'",
            (
                json.dumps(
                    {
                        "id": "old",
                        "module_id": "customers",
                        "title": "Up",
                        "updated_at": "18/10/2026 12:00",
                        "fields": {},
                    }
                ),
            ),
        )
    assert _page(service)[0][0] == "old"
    with connect(service.data_file) as db:
        db.execute("DELETE FROM business_records WHERE id='old'")
    assert "old" not in _page(service)[0]


def test_fail_closed_without_cancel_bypass(service):
    with connect(service.data_file) as db:
        create_staged_indexes(db)
        db.execute("INSERT INTO business_records VALUES ('bad', 'customers', 'invalid')")
    with bind_control(lambda: True), pytest.raises(OperationCancelled):
        service.search_page("customers")
    with pytest.raises(sqlite3.OperationalError):
        service.search_page("customers")


def test_opt_in_staging_does_not_access_repository_private_files(service):
    assert Path(service.data_file).is_relative_to(Path(service.settings.data_dir))


def test_staging_on_preexisting_invalid_json_keeps_error_visible(service):
    with connect(service.data_file) as db:
        db.execute("INSERT INTO business_records VALUES ('preexisting-bad', 'customers', 'broken')")
        create_staged_indexes(db)
        assert ready(db)
    with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
        service.search_page("customers")
    with connect(service.data_file) as db:
        db.execute("DELETE FROM business_records WHERE id='preexisting-bad'")
    assert len(_page(service)[0]) == 5


def test_index_creation_is_atomic_if_second_index_fails(service):
    # Conflicting view name makes only the second CREATE INDEX fail.
    with connect(service.data_file) as db:
        db.execute("CREATE VIEW " + INVALID_INDEX + " AS SELECT 1")
        with pytest.raises(sqlite3.OperationalError):
            create_staged_indexes(db)
        assert not ready(db)
        first_index = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' AND name=?", (VALID_SORT_INDEX,)
        ).fetchone()
        assert first_index is None
    # Incomplete staging cannot change the normal search semantics.
    assert len(_page(service)[0]) == 5
