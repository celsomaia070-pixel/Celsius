"""Opt-in Chrome rehearsal of reviewed completion after a disposable worker crash."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json


def stop_fixture(child):
    import psutil

    if child.poll() is not None:
        return child.returncode
    descendants = psutil.Process(child.pid).children(recursive=True)
    for process in reversed(descendants):
        with contextlib.suppress(psutil.NoSuchProcess):
            process.kill()
    child.kill()
    code = child.wait(timeout=10)
    _, alive = psutil.wait_procs(descendants, timeout=10)
    assert not alive, "A disposable fixture descendant did not stop"
    return code


def run(lab: Path, *, real_encoder=False, mobile=False):
    from scripts.benchmark_enterprise_firetest import offline_controls

    report = {
        "synthetic_only": True,
        "real_encoder_before_crash": real_encoder,
        "gguf_inference": False,
        "mobile_viewport": mobile,
        "experimental_opt_in_lab_only": True,
        "checks": {},
        "javascript_errors": [],
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright

    from ai.rag import RAGService
    from core.business_records import BusinessRecordService
    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.document_job_ownership import DocumentOwnership
    from core.documents import DocumentLibraryService
    from core.resource_access import bind_principal, principal_for_user
    from core.users import UserRole, UserService
    from core.web_api import EventHub, create_app
    from core.web_api import server as server_module
    from scripts.benchmark_document_completion import CONTENT, settings
    from scripts.benchmark_web_document_concurrency import http, wait_browser
    from scripts.piloto_comercial_chrome_e2e import available_port

    cfg = settings(lab)
    cfg.mobile.enabled = cfg.voice.enabled = cfg.features.memory = False
    cfg.modules.set_enabled([*cfg.modules.enabled, "knowledge"])
    users = UserService(cfg.data_dir)
    owner = users.register("alpha@example.test", "Synthetic-password-2026!")
    users.register(
        "beta@example.test",
        "Synthetic-password-2026!",
        module_permissions={"knowledge": ["read", "write"]},
    )
    users.register(
        "reader@example.test",
        "Synthetic-password-2026!",
        role=UserRole.VIEWER,
        module_permissions={"knowledge": ["read"]},
    )
    hub = EventHub()
    rag = RAGService(settings=cfg)
    model_calls = []

    def forbidden_model():
        model_calls.append(True)
        raise AssertionError("Completion must not call the encoder")

    rag._get_model = forbidden_model
    records = BusinessRecordService(settings=cfg)
    documents = DocumentLibraryService(
        settings=cfg,
        record_service=records,
        rag_service=rag,
        event_hub=hub,
        durable_reindex_ownership=True,
    )
    chat = ChatCoordinator(
        settings=cfg,
        event_hub=hub,
        conversation_manager=ConversationManager(cfg.data_dir / "conversations"),
        responder=lambda *_a, **_k: "SYNTHETIC",
        ensure_model_ready=lambda _: None,
    )
    app = create_app(settings=cfg, event_hub=hub, document_service=documents, chat_coordinator=chat)
    factory = server_module.create_app
    try:
        server_module.create_app = lambda **_: app
        server = server_module.LocalWebApiServer(
            settings=cfg, host="127.0.0.1", port=available_port()
        )
    finally:
        server_module.create_app = factory
    args = [
        sys.executable,
        str(ROOT / "scripts/benchmark_document_completion.py"),
        "--seed-child",
        "--output-dir",
        str(lab),
        "--owner-id",
        owner.id,
        "--stage",
        "catalog",
    ]
    if real_encoder:
        args.append("--real-encoder")
    log = (lab / "child.log").open("w", encoding="utf-8")
    child = subprocess.Popen(
        args,
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
        env=dict(os.environ),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        deadline = time.monotonic() + (180 if real_encoder else 35)
        while not (lab / "boundary.json").exists():
            assert child.poll() is None, "Synthetic child exited before catalog boundary"
            assert time.monotonic() < deadline, "Synthetic child did not reach catalog boundary"
            time.sleep(0.05)
        document_id = json.loads((lab / "boundary.json").read_text())["document_id"]
        path = f"/documents/{document_id}/completion"
        assert server.start(timeout=25)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking"],
            )
            try:
                pages = []
                for name in ("alpha", "beta", "reader"):
                    context = browser.new_context(
                        viewport={
                            "width": 390 if mobile else 1365,
                            "height": 844 if mobile else 900,
                        }
                    )
                    context.route(
                        "**/*",
                        lambda route: (
                            route.continue_()
                            if urlparse(route.request.url).hostname in {"127.0.0.1", "localhost"}
                            else route.abort()
                        ),
                    )
                    page = context.new_page()
                    page.on("pageerror", lambda exc: report["javascript_errors"].append(str(exc)))
                    page.goto(server.url + "/app", wait_until="domcontentloaded")
                    page.locator("#login-email").fill(name + "@example.test")
                    page.locator("#login-password").fill("Synthetic-password-2026!")
                    page.locator("#login-form button[type=submit]").click()
                    page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                    pages.append(page)
                alpha, beta, reader = pages
                preview = http(alpha, "GET", path)
                assert preview["status"] == 200, preview
                checkpoint = preview["body"]["checkpoint"]
                body = {
                    "expected_" + key: checkpoint[key]
                    for key in (
                        "sha256",
                        "source_claim_id",
                        "filename_claim_id",
                        "ledger_revision",
                        "index_digest",
                    )
                }
                body["confirmed"] = True
                report["checks"]["live_worker_refuses_completion"] = (
                    http(alpha, "POST", path, body)["status"] == 409 and child.poll() is None
                )
                for name, page, status in (("foreign", beta, 409), ("reader", reader, 403)):
                    report["checks"][name + "_review_denied"] = (
                        http(page, "GET", path)["status"] == status
                    )
                    report["checks"][name + "_completion_denied"] = (
                        http(page, "POST", path, body)["status"] == status
                    )
                report["checks"]["foreign_catalog_empty"] = not http(beta, "GET", "/documents")[
                    "body"
                ]["items"]
                report["controlled_child_exit_code"] = stop_fixture(child)
                documents._durable_reindex_ownership = False
                report["checks"]["disabled_service_refuses_routes"] = (
                    http(alpha, "GET", path)["status"] == 404
                    and http(alpha, "POST", path, body)["status"] == 404
                )
                report["checks"]["disabled_service_hides_capability"] = (
                    http(alpha, "GET", "/documents")["body"]["completion_reconciliation_enabled"]
                    is False
                )
                documents._durable_reindex_ownership = True
                before_claim = DocumentOwnership(
                    cfg.data_dir, document_id
                ).metadata_path.read_bytes()
                with bind_principal(principal_for_user(users.get_user(owner.id)), users.get_user):
                    before_rows = rag.collection.get()
                    before_record = records.get(document_id)
                    source, _ = documents.resolve_file(document_id)
                    before_source = source.read_bytes()
                if mobile:
                    alpha.get_by_role("button", name="Abrir menu", exact=True).click()
                alpha.locator("#home-files").click()
                if mobile:
                    wait_browser(
                        alpha,
                        "()=>document.querySelector('#sidebar').getBoundingClientRect().right<=0",
                        timeout=4,
                    )
                button = alpha.get_by_role(
                    "button", name="Revisar conclusão de " + before_record.title, exact=True
                )
                button.wait_for(state="visible")
                alpha.screenshot(path=str(lab / "before.png"), animations="disabled")
                alpha.once("dialog", lambda dialog: dialog.dismiss())
                button.click()
                wait_browser(alpha, "()=>state.documentRecoveryRequest===null")
                report["checks"]["decline_preserves_claim"] = (
                    DocumentOwnership(cfg.data_dir, document_id).metadata_path.read_bytes()
                    == before_claim
                )
                started = time.perf_counter()
                alpha.once("dialog", lambda dialog: dialog.accept())
                with alpha.expect_response(
                    lambda response: (
                        response.url.endswith(path) and response.request.method == "POST"
                    ),
                    timeout=15000,
                ) as pending:
                    button.click()
                response = pending.value
                report["review_to_completed_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["checks"]["ui_confirms_completed_not_queued"] = (
                    response.status == 200
                    and response.json().get("completion")
                    == {"document_id": document_id, "status": "completed", "reindexed": False}
                )
                wait_browser(alpha, "()=>state.documentRecoveryRequest===null")
                report["checks"]["checkpoint_no_longer_pending"] = (
                    http(alpha, "GET", path)["body"]["checkpoint"]["pending"] is False
                )
                after_claim = DocumentOwnership(
                    cfg.data_dir, document_id
                ).metadata_path.read_bytes()
                report["checks"]["repeat_request_is_idempotent"] = (
                    http(alpha, "POST", path, body)["status"] == 200
                    and DocumentOwnership(cfg.data_dir, document_id).metadata_path.read_bytes()
                    == after_claim
                )
                with bind_principal(principal_for_user(users.get_user(owner.id)), users.get_user):
                    report["checks"]["index_preserved"] = rag.collection.get() == before_rows
                    report["checks"]["catalog_preserved"] = (
                        records.get(document_id) == before_record
                    )
                    report["checks"]["original_preserved"] = (
                        source.read_bytes() == before_source == CONTENT
                    )
                report["checks"]["no_model_or_job_repeated"] = (
                    not model_calls and not documents._jobs
                )
                report["checks"]["other_account_healthy"] = (
                    http(beta, "GET", "/health")["status"] == 200
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                if real_encoder:
                    report["encoder"] = json.loads((lab / "child_encoder.json").read_text())
                    report["checks"]["real_encoder_proved"] = (
                        report["encoder"]["class"] == "SentenceTransformer"
                        and report["encoder"]["dimension"] > 0
                    )
                alpha.screenshot(path=str(lab / "after.png"), animations="disabled")
            finally:
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:800]}
    finally:
        if child.poll() is None:
            stop_fixture(child)
        log.close()
        server.stop(timeout=10)
        documents._executor.shutdown(wait=True)
        documents.shutdown()
        chat.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "completion_browser.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--real-encoder", action="store_true")
    parser.add_argument("--mobile", action="store_true")
    args = parser.parse_args()
    if not args.run:
        parser.error("Explicit --run is required")
    lab = (ROOT / args.output_dir).resolve()
    if not any(
        lab != ROOT / name and lab.is_relative_to(ROOT / name) for name in ("output", ".tmp")
    ):
        parser.error("Choose a new lab beneath output/ or .tmp/")
    lab = validate_managed_path(lab, data_root=ROOT)
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, real_encoder=args.real_encoder, mobile=args.mobile)


if __name__ == "__main__":
    raise SystemExit(main())
