"""Opt-in authenticated Chrome recovery of a fictitious, crashed document worker."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from core.settings import Settings

CONTENT = b"FICTITIOUS MANUAL: validate inventory and source integrity before shipment."
TITLE = "Manual fictício para recuperação"


def configuration(lab):
    cfg = Settings(
        _env_file=None,
        base_dir=lab / "instance",
        data_dir=lab / "instance/data",
        resources_dir=ROOT / "resources",
        logs_dir=lab / "instance/logs",
    )
    cfg.voice.enabled = cfg.features.memory = cfg.decision.enabled = False
    cfg.rag.enable_reranking = cfg.rag.experimental_exact_cache = False
    cfg.mobile.enabled = False
    cfg.modules.set_enabled([*cfg.modules.enabled, "knowledge"])
    return cfg


def save(lab, name, value):
    atomic_write_json(validate_managed_path(lab / name, data_root=lab), value)


def seed_child(lab, owner):
    from core.business_records import BusinessRecordService
    from core.documents import DocumentLibraryService
    from core.resource_access import bind_principal, principal_for_user
    from core.users import UserService

    cfg = configuration(lab)
    users = UserService(cfg.data_dir)

    class NeverIndex:
        def document_summaries(self):
            return []

        def index_document(self, *_a, **_k):
            raise AssertionError("Controlled child must not reach vector persistence")

    def hold(*_a, **_k):
        save(lab, "child_extracting.json", {"synthetic_only": True})
        threading.Event().wait(180)
        raise AssertionError("Only this synthetic child should be terminated by its parent")

    with bind_principal(principal_for_user(users.get_user(owner)), users.get_user):
        service = DocumentLibraryService(
            settings=cfg,
            record_service=BusinessRecordService(settings=cfg),
            rag_service=NeverIndex(),
            processor=hold,
            durable_reindex_ownership=True,
        )
        job, item = service.submit_upload("recovery_browser.txt", CONTENT, title=TITLE)
        save(lab, "child_submitted.json", {"job": job, "document": item})
        threading.Event().wait(180)


def run(lab, *, real_encoder=False, mobile=False):
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE"):
        os.environ[key] = "1"
    report = {
        "synthetic_only": True,
        "real_encoder": real_encoder,
        "mobile_viewport": mobile,
        "encoder": "Qwen/Qwen3-Embedding-0.6B" if real_encoder else "deterministic fixture",
        "gguf_inference": False,
        "installed_flags_changed": False,
        "opt_in_service_in_laboratory": True,
        "checks": {},
        "javascript_errors": [],
    }
    from scripts.benchmark_enterprise_firetest import offline_controls

    offline_controls(report)
    import numpy as np
    from playwright.sync_api import sync_playwright

    from ai.rag import RAGService
    from core.business_records import BusinessRecordService
    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.documents import DocumentLibraryService
    from core.rag_source_provenance import SourceLedger
    from core.resource_access import bind_principal, principal_for_user
    from core.users import UserRole, UserService
    from core.web_api import EventHub, create_app
    from core.web_api import server as server_module
    from scripts.benchmark_web_document_concurrency import PROBE, http, wait_browser
    from scripts.piloto_comercial_chrome_e2e import available_port

    cfg = configuration(lab)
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
    rag = RAGService(settings=cfg)
    if real_encoder:
        import torch

        torch.set_num_threads(4)
    else:

        class Encoder:
            device = "cpu"

            def encode(self, texts, **_kwargs):
                return np.array([[0.1, 0.7, 0.3] for _ in texts], dtype=np.float32)

        rag._get_model = lambda: Encoder()
    hub = EventHub()
    documents = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        event_hub=hub,
        durable_reindex_ownership=True,
    )
    chat = ChatCoordinator(
        settings=cfg,
        event_hub=hub,
        conversation_manager=ConversationManager(cfg.data_dir / "conversations"),
        responder=lambda *_a, **_k: "RESPOSTA FICTICIA",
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
    log = (lab / "child.log").open("w", encoding="utf-8")
    child = subprocess.Popen(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--seed-child",
            "--output-dir",
            str(lab),
            "--owner-id",
            owner.id,
        ],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
        env=dict(os.environ),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        deadline = time.monotonic() + 25
        while not all(
            (lab / name).exists() for name in ("child_submitted.json", "child_extracting.json")
        ):
            assert child.poll() is None, "Synthetic child exited before its extraction gate"
            assert time.monotonic() < deadline, "Synthetic child did not reach extraction"
            time.sleep(0.05)
        initial = json.loads((lab / "child_submitted.json").read_text(encoding="utf-8"))
        document_id = initial["document"]["id"]
        path = f"/documents/{document_id}/recovery"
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
                    context.add_init_script("(" + PROBE + ")()")
                    page = context.new_page()
                    page.on("pageerror", lambda exc: report["javascript_errors"].append(str(exc)))
                    page.goto(server.url + "/app", wait_until="domcontentloaded")
                    page.locator("#login-email").fill(name + "@example.test")
                    page.locator("#login-password").fill("Synthetic-password-2026!")
                    page.locator("#login-form button[type=submit]").click()
                    page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                    wait_browser(
                        page, "()=>window.__concurrency.events.some(e=>e.type==='system.connected')"
                    )
                    pages.append(page)
                alpha, beta, reader = pages
                preview = http(alpha, "GET", path)
                assert preview["status"] == 200, preview
                checkpoint = preview["body"]["checkpoint"]
                body = {
                    "expected_sha256": checkpoint["sha256"],
                    "expected_source_claim_id": checkpoint["source_claim_id"],
                    "expected_filename_claim_id": checkpoint["filename_claim_id"],
                    "confirmed": True,
                }
                report["checks"]["live_process_refuses_takeover"] = (
                    http(alpha, "POST", path, body)["status"] == 409 and child.poll() is None
                )
                for name, page, expected in (("foreign", beta, 409), ("reader", reader, 403)):
                    report["checks"][name + "_review_denied"] = (
                        http(page, "GET", path)["status"] == expected
                    )
                    report["checks"][name + "_recovery_denied"] = (
                        http(page, "POST", path, body)["status"] == expected
                    )
                report["checks"]["foreign_catalog_empty"] = not http(beta, "GET", "/documents")[
                    "body"
                ]["items"]
                child.kill()
                report["controlled_child_exit_code"] = child.wait(timeout=10)
                documents._durable_reindex_ownership = False
                report["checks"]["disabled_service_refuses_http"] = (
                    http(alpha, "GET", path)["status"] == 404
                    and http(alpha, "POST", path, body)["status"] == 404
                )
                report["checks"]["disabled_service_hides_capability"] = (
                    http(alpha, "GET", "/documents")["body"]["recovery_enabled"] is False
                )
                documents._durable_reindex_ownership = True
                if mobile:
                    alpha.get_by_role("button", name="Abrir menu", exact=True).click()
                alpha.locator("#home-files").click()
                if mobile and alpha.locator("body").evaluate(
                    "body=>body.classList.contains('sidebar-open')"
                ):
                    alpha.get_by_role("button", name="Fechar menu", exact=True).click()
                if mobile:
                    wait_browser(
                        alpha,
                        "()=>document.querySelector('#sidebar').getBoundingClientRect().right<=0",
                        timeout=4,
                    )
                alpha.locator("#documents-view").wait_for(state="visible")
                button = alpha.get_by_role(
                    "button", name="Revisar processamento de " + TITLE, exact=True
                )
                button.wait_for(state="visible")
                if mobile:
                    report["mobile_layout_before"] = alpha.evaluate("""()=>({
                      sidebarRight:document.querySelector('#sidebar').getBoundingClientRect().right,
                      documentLeft:document.querySelector('#documents-view').getBoundingClientRect().left,
                      bodyClasses:document.body.className,scrollX:window.scrollX,innerWidth:innerWidth
                    })""")
                    report["checks"]["mobile_sidebar_finished_closing"] = (
                        report["mobile_layout_before"]["sidebarRight"] <= 0
                    )
                    alpha.screenshot(
                        path=str(lab / "mobile_window_before.png"), animations="disabled"
                    )
                alpha.locator("#documents-view").screenshot(
                    path=str(lab / "review_before.png"), animations="disabled"
                )
                alpha.once("dialog", lambda dialog: dialog.dismiss())
                button.click()
                wait_browser(alpha, "()=>state.documentRecoveryRequest===null")
                report["checks"]["decline_does_not_start_work"] = (
                    not documents._jobs
                    and http(alpha, "GET", path)["body"]["checkpoint"] == checkpoint
                )
                started = time.perf_counter()
                alpha.once("dialog", lambda dialog: dialog.accept())
                with alpha.expect_response(
                    lambda response: (
                        response.url.endswith(path) and response.request.method == "POST"
                    ),
                    timeout=15000,
                ) as response:
                    button.click()
                accepted = response.value
                report["review_to_202_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["checks"]["confirmed_ui_dispatch_returns_202"] = accepted.status == 202
                if accepted.status != 202:
                    report["recovery_rejected"] = accepted.json()
                    raise AssertionError("Confirmed browser recovery was rejected")
                job = accepted.json()["job"]
                wait_browser(
                    alpha,
                    "()=>state.documentItems.some(item=>item.status==='Indexado')",
                    timeout=180 if real_encoder else 25,
                )
                report["review_to_indexed_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["checks"]["catalog_confirms_indexed"] = (
                    http(alpha, "GET", "/documents")["body"]["items"][0]["status"] == "Indexado"
                )
                report["checks"]["repeat_request_does_not_replay"] = (
                    http(alpha, "POST", path, body)["status"] == 409
                )
                report["checks"]["job_private_to_owner"] = (
                    http(beta, "GET", "/documents/jobs/" + job["id"])["status"] == 404
                )
                alpha.locator("#documents-view").screenshot(path=str(lab / "indexed_after.png"))
                with bind_principal(principal_for_user(users.get_user(owner.id)), users.get_user):
                    source, _ = documents.resolve_file(document_id)
                    report["checks"]["source_bytes_preserved"] = source.read_bytes() == CONTENT
                    saved = rag.collection.get()
                    ledger = SourceLedger(cfg.data_dir)
                    report["vector_count"] = len(saved["ids"])
                    report["checks"]["atomic_passages_verified"] = bool(saved["ids"]) and all(
                        ledger.valid_passage(identifier, text, metadata)
                        for identifier, text, metadata in zip(
                            saved["ids"], saved["documents"], saved["metadatas"], strict=True
                        )
                    )
                report["checks"]["owner_receives_job_event"] = alpha.evaluate(
                    "id=>window.__concurrency.events.some(e=>e.type==='documents.job'&&e.payload?.job?.id===id)",
                    job["id"],
                )
                report["checks"]["foreign_receives_no_job_event"] = not beta.evaluate(
                    "id=>window.__concurrency.events.some(e=>e.payload?.job?.id===id)", job["id"]
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["other_account_health"] = http(beta, "GET", "/health")
                report["checks"]["other_account_remains_available"] = (
                    report["other_account_health"]["status"] == 200
                )
            finally:
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:600]}
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        log.close()
        server.stop(timeout=10)
        documents._executor.shutdown(wait=True)
        documents.shutdown()
        chat.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    save(lab, "recovery_browser.json", report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--real-encoder", action="store_true")
    parser.add_argument("--mobile", action="store_true")
    parser.add_argument("--seed-child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--owner-id", help=argparse.SUPPRESS)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Choose a new folder beneath output/ or .tmp/")
    if args.seed_child:
        if not lab.is_dir() or not args.owner_id:
            parser.error("Child mode requires its parent's existing fixture")
        return seed_child(lab, args.owner_id)
    if not args.run:
        parser.error("Explicit --run is required")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, real_encoder=args.real_encoder, mobile=args.mobile)


if __name__ == "__main__":
    raise SystemExit(main())
