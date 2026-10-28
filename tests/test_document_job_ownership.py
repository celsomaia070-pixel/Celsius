"""W19.2 ownership infrastructure tests; always use disposable data."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from core.document_job_ownership import (
    DocumentOwnership,
    DocumentOwnershipBusyError,
    DocumentOwnershipReviewRequiredError,
)

DIGEST = hashlib.sha256(b"synthetic source").hexdigest()


def test_terminal_release_allows_another_participating_instance(tmp_path):
    first = DocumentOwnership(tmp_path, "doc_one")
    claim = first.claim(owner_id="alpha", source_sha256=DIGEST)
    assert claim.state == "active"
    assert claim.claim_id
    assert json.loads(first.metadata_path.read_text())["state"] == "active"
    second = DocumentOwnership(tmp_path, "doc_one")
    with pytest.raises(DocumentOwnershipBusyError):
        second.claim(owner_id="beta", source_sha256=DIGEST)
    first.release(outcome="completed")
    next_claim = second.claim(owner_id="alpha", source_sha256=DIGEST)
    assert next_claim.claim_id != claim.claim_id
    second.release(outcome="cancelled")
    assert json.loads(second.metadata_path.read_text())["state"] == "cancelled"


def test_crash_leaves_durable_claim_but_never_auto_retries(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = (
        "import sys,time;"
        "from core.document_job_ownership import DocumentOwnership;"
        "p=DocumentOwnership(sys.argv[1], 'crash_doc');"
        "p.claim(owner_id='synthetic',source_sha256=sys.argv[2]);"
        "print('READY',flush=True);time.sleep(60)"
    )
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(tmp_path), DIGEST],
        cwd=str(root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=os.environ.copy(),
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "READY"
        observer = DocumentOwnership(tmp_path, "crash_doc")
        with pytest.raises(DocumentOwnershipBusyError):
            observer.claim(owner_id="synthetic", source_sha256=DIGEST)
        # This kills only the synthetic subprocess explicitly created by this test.
        child.kill()
        child.wait(timeout=10)
        # Wait briefly for OS lock teardown; never take over a stale active claim.
        import time

        saw_stale = False
        for _ in range(30):
            try:
                observer.claim(owner_id="synthetic", source_sha256=DIGEST)
            except DocumentOwnershipBusyError:
                time.sleep(0.1)
                continue
            except DocumentOwnershipReviewRequiredError:
                saw_stale = True
                break
            else:
                pytest.fail("An active stale claim was taken over automatically")
        assert saw_stale, "The released OS lock must expose a stale durable claim"
        stored = json.loads(observer.metadata_path.read_text())
        assert stored["state"] == "active"
        assert stored["document_id"] == "crash_doc"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)


def test_invalid_identifiers_and_bad_source_digests_fail_closed(tmp_path):
    for bad_id in ("../secret", "", "a/b", ".."):
        with pytest.raises(ValueError):
            DocumentOwnership(tmp_path, bad_id)
    with pytest.raises(ValueError):
        DocumentOwnership(tmp_path, "valid").claim(owner_id="alpha", source_sha256="bad")


def test_corrupt_metadata_cannot_be_replaced_silently(tmp_path):
    first = DocumentOwnership(tmp_path, "damaged")
    first.claim(owner_id="alpha", source_sha256=DIGEST)
    first.release(outcome="failed")
    first.metadata_path.write_text("{malformed", encoding="utf-8")
    second = DocumentOwnership(tmp_path, "damaged")
    with pytest.raises(ValueError):
        second.claim(owner_id="alpha", source_sha256=DIGEST)
    assert second.metadata_path.read_text(encoding="utf-8") == "{malformed"


def test_ownership_is_independent_for_distinct_documents(tmp_path):
    first = DocumentOwnership(tmp_path, "doc_a")
    second = DocumentOwnership(tmp_path, "doc_b")
    first.claim(owner_id="alpha", source_sha256=DIGEST)
    try:
        second.claim(owner_id="beta", source_sha256=DIGEST)
        second.release(outcome="completed")
    finally:
        first.release(outcome="cancelled")
