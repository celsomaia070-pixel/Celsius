"""W19.2 - atomic vector/ledger write, synthetic data and controlled crash."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.rag_source_provenance import SourceLedger
from core.vector_store import LocalVectorCollection


def _parts(receipt, *, text="SYNTHETIC VECTOR TEXT", many=False):
    values = [text, text + " SECOND"] if many else [text]
    ids = [f"fictional_chunk_{i}" for i in range(len(values))]
    metadata = [
        {
            "owner_id": receipt.owner_id,
            "provenance_mode": "managed",
            "source_record_id": receipt.record_id,
            "source_file_sha256": receipt.sha256,
            "source_revision": receipt.revision,
            "stored_filename": receipt.stored_filename,
            "nome_doc": "fiction.txt",
            "chunk_sha256": __import__("hashlib").sha256(value.encode("utf-8")).hexdigest(),
            "source_page": None,
            "page_text_sha256": None,
        }
        for value in values
    ]
    return {
        "ids": ids,
        "embeddings": [[1.0 + i, 0.0] for i in range(len(values))],
        "documents": values,
        "metadatas": metadata,
        "pages": [(None, None)] * len(values),
    }


@pytest.fixture
def prepared(tmp_path):
    data = tmp_path / "data"
    files = data / "documents" / "files"
    files.mkdir(parents=True)
    (files / "private.txt").write_text("ORIGINAL FILE FOR ATOMICITY SYNTHETIC", encoding="utf-8")
    ledger = SourceLedger(data)
    receipt = ledger.enroll("fictional_record", "fiction.txt", "private.txt")
    vectors = LocalVectorCollection(data / "vector_index.sqlite3")
    return data, ledger, receipt, vectors


def _snapshot(ledger, receipt, vectors):
    with sqlite3.connect(ledger.path) as db:
        passage_rows = db.execute(
            "SELECT chunk_id,chunk_sha256 FROM managed_passages ORDER BY chunk_id"
        ).fetchall()
    return vectors.get(), passage_rows


def test_atomic_receipts_rollback_on_any_mid_commit_failure(prepared):
    _data, ledger, receipt, vectors = prepared
    vectors.replace_managed_document_atomic(
        receipt=receipt,
        ledger=ledger,
        document_name="fiction.txt",
        **_parts(receipt, many=True),
    )
    original = _snapshot(ledger, receipt, vectors)
    for stage in ("after_vectors", "after_passages", "before_commit"):

        def abort(at, expected=stage):
            if at == expected:
                raise RuntimeError(expected)

        with pytest.raises(RuntimeError, match=stage):
            vectors.replace_managed_document_atomic(
                receipt=receipt,
                ledger=ledger,
                document_name="fiction.txt",
                _failure_hook=abort,
                **_parts(receipt, text="NEW INDEX CONTENT"),
            )
        assert _snapshot(ledger, receipt, vectors) == original


def test_successfully_replaces_both_vectors_and_receipts(prepared):
    _data, ledger, receipt, vectors = prepared
    vectors.replace_managed_document_atomic(
        receipt=receipt,
        ledger=ledger,
        document_name="fiction.txt",
        **_parts(receipt, many=True),
    )
    assert len(vectors.get()["ids"]) == 2
    vectors.replace_managed_document_atomic(
        receipt=receipt,
        ledger=ledger,
        document_name="fiction.txt",
        **_parts(receipt, text="NEW SYNTHETIC INDEX"),
    )
    vector_rows, ledger_rows = _snapshot(ledger, receipt, vectors)
    assert len(vector_rows["ids"]) == len(ledger_rows) == 1
    assert vector_rows["documents"] == ["NEW SYNTHETIC INDEX"]
    assert (
        ledger.valid_passage(
            vector_rows["ids"][0], vector_rows["documents"][0], vector_rows["metadatas"][0]
        )
        is True
    )


def test_revocation_refuses_both_database_writes(prepared):
    _data, ledger, receipt, vectors = prepared
    ledger.revoke(receipt.record_id)
    before = _snapshot(ledger, receipt, vectors)
    with pytest.raises(PermissionError):
        vectors.replace_managed_document_atomic(
            receipt=receipt,
            ledger=ledger,
            document_name="fiction.txt",
            **_parts(receipt),
        )
    assert _snapshot(ledger, receipt, vectors) == before


@pytest.mark.parametrize("crash_stage", ["after_vectors", "after_passages", "before_commit"])
def test_kill_synthetic_writer_between_vector_and_ledger_mutations(prepared, crash_stage):
    data, ledger, receipt, vectors = prepared
    vectors.replace_managed_document_atomic(
        receipt=receipt,
        ledger=ledger,
        document_name="fiction.txt",
        **_parts(receipt, many=True),
    )
    before = _snapshot(ledger, receipt, vectors)
    marker = data / "within_transaction.marker"
    script = """
import sys,time
from core.vector_store import LocalVectorCollection
from core.rag_source_provenance import SourceLedger
from pathlib import Path
root=Path(sys.argv[1])
ledger=SourceLedger(root)
receipt=ledger.current_receipt("fictional_record","private.txt")
vectors=LocalVectorCollection(root/"vector_index.sqlite3")
def pause(stage):
    if stage==sys.argv[3]:
        Path(sys.argv[2]).write_text("READY")
        time.sleep(100)
vectors.replace_managed_document_atomic(
 ids=["fictional_chunk_0"],embeddings=[[3.0,4.0]],
 documents=["BAD INCOMPLETE CONTENT"],
 metadatas=[dict(owner_id=receipt.owner_id,provenance_mode="managed",
    source_record_id=receipt.record_id,source_file_sha256=receipt.sha256,
    source_revision=receipt.revision,stored_filename=receipt.stored_filename,
    nome_doc="fiction.txt")],
 pages=[(None,None)],receipt=receipt,ledger=ledger,
 document_name="fiction.txt",_failure_hook=pause)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(data), str(marker), crash_stage],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=os.environ.copy(),
    )
    try:
        deadline = time.monotonic() + 12
        while not marker.is_file() and time.monotonic() < deadline:
            assert child.poll() is None, "Synthetic process failed to enter transaction"
            time.sleep(0.05)
        assert marker.is_file(), "Synthetic writer did not reach transaction"
        child.kill()
        child.wait(timeout=10)
        assert _snapshot(ledger, receipt, vectors) == before
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)


def test_atomic_managed_commit_refuses_wal_mode(prepared):
    data, ledger, receipt, vectors = prepared
    with sqlite3.connect(ledger.path) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
    before = _snapshot(ledger, receipt, vectors)
    with pytest.raises(RuntimeError, match="DELETE journals"):
        vectors.replace_managed_document_atomic(
            receipt=receipt,
            ledger=ledger,
            document_name="fiction.txt",
            **_parts(receipt),
        )
    assert _snapshot(ledger, receipt, vectors) == before
    # The WAL database is a disposable tmp_path; no unsafe journal reset.
