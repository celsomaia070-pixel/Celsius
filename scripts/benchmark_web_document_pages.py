"""Opt-in local Chrome catalogue pagination rehearsal with synthetic metadata only."""

from __future__ import annotations

import argparse
import contextlib
import json
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import config, offline_controls
from scripts.benchmark_web_document_concurrency import PROBE, http, wait_browser


def run(lab: Path, *, count: int, assets: Path | None = None, width: int = 1365) -> int:
    report = {
        "synthetic_only": True,
        "catalog_rows": count,
        "viewport_width": width,
        "scope": "metadata UI; no PDF ingestion, embeddings or GGUF inference",
        "checks": {},
        "javascript_errors": [],
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    import core.settings as registry
    import core.web_api.app as web_app
    from core.rag_isolation import rag_db_path, trusted_chunk_metadata
    from core.vector_store import LocalVectorCollection
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port

    if assets is not None:
        target = lab / "candidate_assets"
        target.mkdir()
        for source in web_app.STATIC_DIR.iterdir():
            if source.is_file():
                shutil.copy2(source, target / source.name)
        for name in ("app.js", "index.html"):
            shutil.copy2(assets / name, target / name)
        web_app.STATIC_DIR = target
    cfg = config(lab / "instance")
    cfg.voice.enabled = False
    cfg.decision.enabled = False
    cfg.memory.auto_extract_facts = False
    registry._settings = cfg
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    try:
        assert server.start(timeout=25)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking"],
            )
            try:
                context = browser.new_context(viewport={"width": width, "height": 900})
                context.route(
                    "**/*",
                    lambda route: (
                        route.continue_()
                        if urlparse(route.request.url).hostname in {"127.0.0.1", "localhost"}
                        else route.abort()
                    ),
                )
                context.add_init_script("(" + PROBE + ")()")
                context.add_init_script(
                    "window.__catalogPages={start:Infinity,tasks:[]};"
                    "new PerformanceObserver(list=>{for(const e of list.getEntries())"
                    "if(e.startTime>=window.__catalogPages.start)"
                    "window.__catalogPages.tasks.push({start:e.startTime,duration:e.duration});})"
                    ".observe({type:'longtask',buffered:true});"
                )
                page = context.new_page()
                page.on("pageerror", lambda exc: report["javascript_errors"].append(str(exc)[:200]))
                page.goto(server.url + "/app", wait_until="domcontentloaded")
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Catalogo Ficticio")
                page.locator("#register-email").fill("catalog-pages@example.test")
                page.locator("#register-password").fill("Synthetic-password-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                owner = http(page, "GET", "/auth/me")["body"]["id"]
                collection = LocalVectorCollection(rag_db_path(cfg.data_dir, owner))
                texts = [f"FATO_FICTICIO_CATALOGO_{index:05d}" for index in range(count)]
                collection.add(
                    ids=[f"row-{index}" for index in range(count)],
                    documents=texts,
                    embeddings=[[1.0, 0.0] for _ in texts],
                    metadatas=[
                        trusted_chunk_metadata(
                            owner=owner,
                            doc_name=f"documento_{index:05d}.txt",
                            text=text,
                            chunk=text,
                            chunk_index=0,
                            untrusted_metadata=None,
                        )
                        for index, text in enumerate(texts)
                    ],
                )
                navigation = page.evaluate("performance.timeOrigin")
                if page.locator("#menu-button").is_visible():
                    page.locator("#menu-button").click()
                page.evaluate("window.__catalogPages.start=performance.now()")
                started = time.perf_counter()
                page.locator("#home-files").click()
                wait_browser(page, "()=>document.querySelectorAll('#documents-list tr').length>0")
                report["click_to_observed_first_rows_ms"] = round(
                    (time.perf_counter() - started) * 1000, 3
                )
                rows = page.locator("#documents-list tr")
                report["initial_dom_rows"] = rows.count()
                paged = page.locator("#documents-pagination").count() > 0
                report["pagination_present"] = paged
                report["checks"]["dom_bounded_to_fifty_rows"] = rows.count() <= 50
                report["checks"]["global_count_preserved"] = page.locator(
                    "#documents-total"
                ).inner_text() == str(count)
                seen = []
                page_times = []
                while True:
                    seen.extend(
                        page.locator("#documents-list .document-title strong").all_text_contents()
                    )
                    if not paged or page.locator("#documents-next").is_disabled():
                        break
                    first = rows.first.inner_text()
                    started = time.perf_counter()
                    page.locator("#documents-next").click()
                    wait_browser(
                        page,
                        "old=>document.querySelector('#documents-list tr')?.innerText!==old",
                        argument=first,
                    )
                    page_times.append(round((time.perf_counter() - started) * 1000, 3))
                report["pagination_observed_ms"] = page_times
                report["checks"]["all_entries_reachable_once"] = len(seen) == count and set(
                    seen
                ) == {f"documento_{index:05d}.txt" for index in range(count)}
                report["checks"]["last_page_navigation_correct"] = bool(
                    paged and page.locator("#documents-next").is_disabled()
                )
                target_name = f"documento_{count - 1:05d}"
                started = time.perf_counter()
                page.locator("#documents-filter").fill(target_name)
                wait_browser(page, "()=>document.querySelectorAll('#documents-list tr').length===1")
                report["filter_last_observed_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["checks"]["last_document_findable"] = (
                    target_name in page.locator("#documents-list").inner_text()
                )
                page.locator("#documents-filter").fill("")
                expected = min(50, count) if paged else count
                wait_browser(
                    page,
                    "n=>document.querySelectorAll('#documents-list tr').length===n",
                    argument=expected,
                )
                report["checks"]["clearing_filter_returns_to_first_page"] = bool(
                    paged
                    and "documento_00000" in rows.first.inner_text()
                    and page.locator("#documents-previous").is_disabled()
                )
                page.locator("#documents-filter").fill("NENHUM_RESULTADO_FICTICIO")
                wait_browser(page, "()=>document.querySelectorAll('#documents-list tr').length===0")
                report["checks"]["no_matches_has_empty_state"] = page.locator(
                    "#documents-empty"
                ).is_visible()
                page.locator("#documents-filter").fill("")
                wait_browser(
                    page,
                    "n=>document.querySelectorAll('#documents-list tr').length===n",
                    argument=expected,
                )
                page.wait_for_timeout(250)
                report["long_tasks"] = page.evaluate("window.__catalogPages.tasks")
                report["maximum_long_task_ms"] = max(
                    (task["duration"] for task in report["long_tasks"]), default=0
                )
                report["checks"]["no_reload"] = (
                    page.evaluate("performance.timeOrigin") == navigation
                )
                report["checks"]["no_rag_engine_instantiated"] = (
                    server.app.state.document_service._rag_service is None
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                report["checks"]["pagination_controls_inside_viewport"] = bool(
                    paged
                    and page.locator("#documents-pagination button").evaluate_all(
                        "buttons=>buttons.length===2&&buttons.every(button=>{"
                        "const r=button.getBoundingClientRect();"
                        "return r.width>0&&r.left>=0&&r.right<=innerWidth;})"
                    )
                )
                page.screenshot(path=str(lab / "document_pages.png"))
            finally:
                with contextlib.suppress(Exception):
                    page.screenshot(path=str(lab / "last_state.png"))
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
    finally:
        server.stop(timeout=10)
        server.app.state.chat_coordinator.shutdown()
        server.app.state.document_service.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "document_pages.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--width", type=int, default=1365)
    parser.add_argument("--assets-dir")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if (
        not args.run
        or not 360 <= args.width <= 1920
        or not 51 <= args.count <= 10000
        or not any(
            lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
        )
    ):
        parser.error("Use --run, 51..10000 entries and a new folder beneath output/ or .tmp/")
    assets = (ROOT / args.assets_dir).resolve() if args.assets_dir else None
    if assets is not None and not assets.is_relative_to(ROOT / ".tmp"):
        parser.error("Candidate assets must remain beneath .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, count=args.count, assets=assets, width=args.width)


if __name__ == "__main__":
    raise SystemExit(main())
