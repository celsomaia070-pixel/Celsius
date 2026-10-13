"""Regression tests for CI portability without weakening the full application."""

from __future__ import annotations

import hashlib
from pathlib import Path

from tools import lock_requirements, sync_requirements


def test_lock_digest_is_independent_of_windows_line_endings(tmp_path, monkeypatch):
    path = tmp_path / "requirements.in"
    source = b"foo>=1\nbar>=2\n"
    path.write_bytes(source)
    monkeypatch.setattr(lock_requirements, "INPUT", path)
    expected = hashlib.sha256(source).hexdigest()
    assert lock_requirements.input_digest() == expected
    path.write_bytes(source.replace(b"\n", b"\r\n"))
    assert lock_requirements.input_digest() == expected


def test_ci_manifest_is_reproducibly_derived_from_app_manifest():
    files = sync_requirements.render_files()
    light = files[sync_requirements.ROOT / "requirements-ci.in"]
    full = files[sync_requirements.ROOT / "requirements.txt"]
    assert light == (sync_requirements.ROOT / "requirements-ci.in").read_text(encoding="utf-8")
    for heavy in sync_requirements.CI_OPTIONAL_BACKENDS:
        assert heavy in full.lower()
        assert heavy not in light.lower()
    for required in ("PySide6", "pydantic", "pytest", "httpx"):
        assert required.lower() in light.lower()


def test_blank_rss_source_has_safe_fallback():
    from core.web_rss_safety import parse_public_news_rss

    feed = b"<rss><channel><item><title>Public test</title><source/></item></channel></rss>"
    rows = parse_public_news_rss(feed)
    assert len(rows) == 1
    assert rows[0]["source"] == "Google Notícias"


def test_lock_audit_contains_all_versions_without_fetching_packages():
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        import tomli as tomllib

    from tools.ci_lock_audit import locked_requirements

    with (Path(__file__).resolve().parents[1] / "pylock.toml").open("rb") as handle:
        lock = tomllib.load(handle)
    entries = locked_requirements(lock).splitlines()
    assert len(entries) == len(lock["packages"])
    assert all("==" in entry for entry in entries)


def test_agenda_query_never_interpolates_untrusted_sql():
    """A malicious search/status is a bound value, never part of SQL syntax."""
    import json
    import sqlite3

    from core.agenda_pages import read_agenda_page

    malicious = "x' OR 1=1; DROP TABLE business_records; --"
    with sqlite3.connect(":memory:") as connection:
        connection.row_factory = sqlite3.Row
        connection.create_function("celsius_lower", 1, lambda value: str(value or "").casefold())
        connection.execute("CREATE TABLE business_records (module_id TEXT, payload TEXT)")
        connection.execute(
            "INSERT INTO business_records VALUES (?, ?)",
            (
                "agenda",
                json.dumps(
                    {
                        "id": "test1",
                        "module_id": "agenda",
                        "title": "Agenda segura",
                        "fields": {"data_hora": "15/10/2026 10:00", "status": "Agendado"},
                    }
                ),
            ),
        )
        connection.commit()
        result = read_agenda_page(
            connection, search=malicious, status=malicious, count_matches=True
        )
        assert result.filtered_count == 0
        assert connection.execute("SELECT COUNT(*) FROM business_records").fetchone()[0] == 1
