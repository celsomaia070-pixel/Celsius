"""Opt-in crash rehearsal after catalog commit or partial ownership finalization."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from core.settings import Settings

CONTENT = b"SYNTHETIC MANUAL: source integrity and confirmed local document completion."


def settings(lab):
    cfg = Settings(_env_file=None, base_dir=lab / "instance", data_dir=lab / "instance/data")
    cfg.rag.enable_reranking = cfg.rag.experimental_exact_cache = cfg.decision.enabled = False
    return cfg


def save(lab, name, payload):
    atomic_write_json(validate_managed_path(lab / name, data_root=lab), payload)


def seed(lab, owner, stage, real_encoder):
    import numpy as np

    from ai.rag import RAGService
    from core.business_records import BusinessRecordService
    from core.document_job_ownership import DocumentOwnership
    from core.documents import DocumentLibraryService
    from core.resource_access import bind_principal, principal_for_user
    from core.users import UserService

    def pause(document_id):
        save(lab, "boundary.json", {"document_id": document_id, "stage": stage})
        threading.Event().wait(180)
        raise AssertionError("Only the parent's disposable child should be stopped")

    class Records(BusinessRecordService):
        def save_record(self, module, title, fields, *args, **kwargs):
            result = super().save_record(module, title, fields, *args, **kwargs)
            if stage == "catalog" and fields.get("status") == "Indexado":
                pause(result.id)
            return result

    cfg = settings(lab)
    users = UserService(cfg.data_dir)
    if stage == "source_closed":
        original = DocumentOwnership.release

        def release(self, *, outcome):
            original(self, outcome=outcome)
            if not self.document_id.startswith("filename_"):
                pause(self.document_id)

        DocumentOwnership.release = release
    with bind_principal(principal_for_user(users.get_user(owner)), users.get_user):
        rag = RAGService(settings=cfg)
        if real_encoder:
            import torch

            torch.set_num_threads(4)
            get_model = rag._get_model

            def observed_model():
                model = get_model()
                save(
                    lab,
                    "child_encoder.json",
                    {
                        "class": type(model).__name__,
                        "configured_id": cfg.embedding_model,
                        "dimension": model.get_sentence_embedding_dimension(),
                        "device": str(model.device),
                        "cpu_threads": torch.get_num_threads(),
                    },
                )
                return model

            rag._get_model = observed_model
        else:

            class Encoder:
                device = "cpu"

                def encode(self, texts, **_k):
                    return np.array([[0.1, 0.7, 0.3] for _ in texts], dtype=np.float32)

            rag._get_model = lambda: Encoder()
        service = DocumentLibraryService(
            settings=cfg,
            record_service=Records(settings=cfg),
            rag_service=rag,
            durable_reindex_ownership=True,
        )
        service.submit_upload("completion_probe.txt", CONTENT)
        threading.Event().wait(180)


def run(lab, *, stage="catalog", real_encoder=False):
    from scripts.benchmark_enterprise_firetest import offline_controls

    report = {
        "synthetic_only": True,
        "stage": stage,
        "real_encoder_before_crash": real_encoder,
        "model_calls_during_reconciliation": 0,
        "installed_flags_changed": False,
        "checks": {},
    }
    offline_controls(report)
    from ai.rag import RAGService
    from core.business_records import BusinessRecordService
    from core.document_job_ownership import DocumentOwnership
    from core.documents import DocumentLibraryError, DocumentLibraryService
    from core.resource_access import bind_principal, principal_for_user
    from core.users import UserService

    cfg = settings(lab)
    users = UserService(cfg.data_dir)
    owner = users.register("owner@example.test", "synthetic-password")
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--seed-child",
        "--output-dir",
        str(lab),
        "--owner-id",
        owner.id,
        "--stage",
        stage,
    ]
    if real_encoder:
        command.append("--real-encoder")
    with (lab / "child.log").open("w", encoding="utf-8") as log:
        child = subprocess.Popen(
            command,
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=dict(os.environ),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            deadline = time.monotonic() + (90 if real_encoder else 35)
            marker = lab / "boundary.json"
            while not marker.exists():
                assert child.poll() is None, "Child exited before the requested crash boundary"
                assert time.monotonic() < deadline, "Child did not reach the controlled boundary"
                time.sleep(0.05)
            document_id = json.loads(marker.read_text(encoding="utf-8"))["document_id"]
            with bind_principal(principal_for_user(users.get_user(owner.id)), users.get_user):
                records = BusinessRecordService(settings=cfg)
                rag = RAGService(settings=cfg)

                def forbidden():
                    report["model_calls_during_reconciliation"] += 1
                    raise AssertionError("Reconciliation must not load or call a model")

                rag._get_model = forbidden
                service = DocumentLibraryService(
                    settings=cfg,
                    record_service=records,
                    rag_service=rag,
                    durable_reindex_ownership=True,
                )
                try:
                    before = records.get(document_id)
                    vectors = rag.collection.get()
                    source, _ = service.resolve_file(document_id)
                    original = source.read_bytes()
                    checkpoint = service.inspect_completed_document(document_id)
                    assert checkpoint["pending"] is True
                    args = {
                        "expected_" + name: checkpoint[name]
                        for name in (
                            "sha256",
                            "source_claim_id",
                            "filename_claim_id",
                            "ledger_revision",
                            "index_digest",
                        )
                    }
                    try:
                        service.reconcile_completed_document(document_id, **args, confirmed=True)
                        report["checks"]["live_child_refuses_finalization"] = False
                    except DocumentLibraryError:
                        report["checks"]["live_child_refuses_finalization"] = child.poll() is None
                    child.kill()
                    report["child_exit_code"] = child.wait(timeout=10)
                    started = time.perf_counter()
                    result = service.reconcile_completed_document(
                        document_id, **args, confirmed=True
                    )
                    report["reconciliation_ms"] = round((time.perf_counter() - started) * 1000, 3)
                    after = service.inspect_completed_document(document_id)
                    key = hashlib.sha256(f"{owner.id}\0completion_probe.txt".encode()).hexdigest()
                    claims = [
                        DocumentOwnership(cfg.data_dir, identifier)
                        for identifier in (document_id, "filename_" + key)
                    ]
                    closed = [claim.metadata_path.read_bytes() for claim in claims]
                    report["checks"]["both_claims_completed"] = all(
                        claim._snapshot()["state"] == "completed" for claim in claims
                    )
                    report["checks"]["source_preserved"] = (
                        source.read_bytes() == original == CONTENT
                    )
                    report["checks"]["vectors_unchanged"] = rag.collection.get() == vectors
                    report["checks"]["catalog_unchanged"] = records.get(document_id) == before
                    report["checks"]["index_verified_and_no_longer_pending"] = (
                        after["index_digest"] == checkpoint["index_digest"] and not after["pending"]
                    )
                    report["checks"]["no_model_work_or_new_job"] = (
                        report["model_calls_during_reconciliation"] == 0
                        and not service._jobs
                        and result["reindexed"] is False
                    )
                    service.reconcile_completed_document(document_id, **args, confirmed=True)
                    report["checks"]["repeat_is_idempotent"] = closed == [
                        claim.metadata_path.read_bytes() for claim in claims
                    ]
                    report["vector_count"] = len(vectors["ids"])
                    if real_encoder:
                        report["encoder_observed_in_child"] = json.loads(
                            (lab / "child_encoder.json").read_text(encoding="utf-8")
                        )
                        with rag.collection._connect() as db:
                            dimensions = [
                                row[0]
                                for row in db.execute("SELECT DISTINCT dimensions FROM vectors")
                            ]
                        report["checks"]["persisted_dimensions_match_observed_encoder"] = (
                            dimensions == [report["encoder_observed_in_child"]["dimension"]]
                        )
                finally:
                    service.shutdown()
        except Exception as exc:
            report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:500]}
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=10)
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    save(lab, "completion_probe.json", report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--real-encoder", action="store_true")
    parser.add_argument("--stage", choices=("catalog", "source_closed"), default="catalog")
    parser.add_argument("--seed-child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--owner-id", help=argparse.SUPPRESS)
    args = parser.parse_args()
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
        os.environ[key] = "1"
    lab = (ROOT / args.output_dir).resolve()
    if not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use a new directory beneath output/ or .tmp/")
    if args.seed_child:
        if not lab.is_dir() or not args.owner_id:
            parser.error("Child mode requires its parent's existing synthetic fixture")
        return seed(lab, args.owner_id, args.stage, args.real_encoder)
    if not args.run:
        parser.error("Explicit --run is required")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, stage=args.stage, real_encoder=args.real_encoder)


if __name__ == "__main__":
    raise SystemExit(main())
