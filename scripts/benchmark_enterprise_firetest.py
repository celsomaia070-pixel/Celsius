"""Opt-in enterprise simulation with fictional data and the real local Celsius pipeline.

Run each stage separately so model inference and storage load do not compete.
Reports/checkpoints and test databases remain inside the specified lab directory.
"""

from __future__ import annotations

import argparse
import base64
import ipaddress
import json
import math
import os
import re
import statistics
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402


def stats(values):
    ordered = sorted(values)
    return {
        "samples": len(ordered),
        "p50_ms": round(statistics.median(ordered), 3) if ordered else None,
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3) if ordered else None,
        "max_ms": round(max(ordered), 3) if ordered else None,
    }


def exact_facts(text, facts):
    folded = text.casefold()
    found = {}
    for name, value in facts.items():
        value = str(value).casefold()
        if re.fullmatch(r"\d+(?:\.\d{3})*", value):
            digits = value.replace(".", "")
            groups = []
            while digits:
                groups.insert(0, digits[-3:])
                digits = digits[:-3]
            number = r"[.,\s]?".join(groups)
            pattern = rf"(?<![\w.,]){number}(?:[,.]00)?(?!\d|[.,]\d)"
        else:
            pattern = rf"(?<!\w){re.escape(value)}(?!\w)"
        found[name] = bool(re.search(pattern, folded))
    return found


def offline_controls(report):
    for name in (
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
        "HF_DATASETS_OFFLINE",
        "HF_HUB_DISABLE_TELEMETRY",
    ):
        os.environ[name] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"

    def audit(event, arguments):
        if event == "socket.connect":
            address = arguments[1]
            if isinstance(address, tuple):
                host = str(address[0])
                try:
                    local = ipaddress.ip_address(host).is_loopback
                except ValueError:
                    local = host == "localhost"
                if not local:
                    report.setdefault("blocked_external_connections", []).append(host)
                    raise OSError("External networking disabled in enterprise firetest")

    sys.addaudithook(audit)


class Resources:
    def __init__(self):
        import psutil

        self.psutil = psutil
        self.process = psutil.Process()
        cpu = self.process.cpu_times()
        self.initial_cpu_seconds = cpu.user + cpu.system
        self.started = time.perf_counter()
        self.stop = threading.Event()
        self.samples = []
        self.thread = threading.Thread(target=self._sample, daemon=True)

    def _sample(self):
        while not self.stop.wait(0.1):
            processes = [self.process, *self.process.children(recursive=True)]
            rss, cpu = 0, 0.0
            for process in processes:
                try:
                    rss += process.memory_info().rss
                    times = process.cpu_times()
                    cpu += times.user + times.system
                except self.psutil.Error:
                    pass
            self.samples.append(
                (time.perf_counter(), rss, cpu, self.psutil.virtual_memory().available)
            )

    def start(self):
        self.thread.start()
        return self

    def finish(self):
        self.stop.set()
        self.thread.join(2)
        cpu = self.process.cpu_times()
        cpu_seconds = cpu.user + cpu.system - self.initial_cpu_seconds
        elapsed = time.perf_counter() - self.started
        return {
            "parent_cpu_seconds": round(cpu_seconds, 3),
            "parent_average_cpu_core_equivalents": round(cpu_seconds / elapsed, 3),
            "parent_average_total_cpu_percent": round(
                cpu_seconds / elapsed / (self.psutil.cpu_count() or 1) * 100, 2
            ),
            "system_logical_cpus": self.psutil.cpu_count(),
            "system_physical_cpus": self.psutil.cpu_count(logical=False),
            "system_total_ram_bytes": self.psutil.virtual_memory().total,
            "sample_interval_target_ms": 100,
            "sample_count": len(self.samples),
            "rss_process_tree_peak_sampled_bytes": max((s[1] for s in self.samples), default=0),
            "minimum_system_available_bytes": min((s[3] for s in self.samples), default=0),
            "gpu_vram_peak_bytes": None,
            "gpu_vram_note": "No reliable per-process AMD Vulkan sampler used",
            "rss_note": "Sum of parent and child working sets; shared pages may be counted twice",
        }


def checkpoint(lab, report, event):
    atomic_write_json(validate_managed_path(lab / f"{report['stage']}.json", data_root=lab), report)
    print(json.dumps({"event": event, "stage": report["stage"]}, ensure_ascii=False), flush=True)


def config(scratch, model_settings=None):
    from scripts.piloto_comercial_chrome_e2e import isolated_settings

    cfg = isolated_settings(scratch)
    cfg.modules.set_enabled(
        [
            *cfg.modules.enabled,
            "customers",
            "quotes",
            "financial",
            "products_services",
            "knowledge",
            "agenda",
        ]
    )
    cfg.model.llm_model = "qwen3-8b-q4km"
    cfg.model.enabled_llm_model_ids = ["qwen3-8b-q4km"]
    cfg.model.num_ctx = 4096
    cfg.model.num_predict = 768
    cfg.model.n_batch = 256
    cfg.model.n_threads = 4
    cfg.model.n_gpu_layers = -1
    cfg.model.use_mlock = False
    cfg.model.warm_up_on_load = False
    if model_settings:
        for name, value in model_settings.items():
            setattr(cfg.model, name, value)
    cfg.rag.enable_reranking = False
    cfg.rag.experimental_exact_cache = False
    cfg.initialize()
    return cfg


def create_pdf(path, pages, company=0):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    truth = {
        "begin": f"INICIO-{company:03d}-7319",
        "middle": f"MEIO-{company:03d}-4826",
        "end": f"FIM-{company:03d}-98317",
    }
    for index in range(pages):
        lines = [f"EMPRESA FICTICIA {company:03d} - MANUAL OPERACIONAL - PAGINA {index + 1}"]
        if index == 0:
            lines.append("Codigo de abertura: " + truth["begin"])
            lines.append("Prazo de entrega contratado: 7 dias uteis.")
        if index == pages // 2:
            lines.append("Codigo de auditoria intermediaria: " + truth["middle"])
        if index == pages - 1:
            lines.append("Codigo de encerramento: " + truth["end"])
            lines.append("Limite de credito aprovado: 98317 reais.")
        for number in range(12):
            lines.append(
                f"Procedimento {index + 1:03d}-{number:02d}: conferir pedido, lote e saldo antes da expedicao."
            )
            lines.append(
                f"Registro da unidade {company:03d}: separar documentos e revisar comprovantes internos."
            )
        stream = DecodedStreamObject()
        commands = ["BT /F1 10 Tf 36 760 Td"]
        for number, line in enumerate(lines):
            safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            commands.append(("0 -20 Td " if number else "") + f"({safe}) Tj")
        commands.append("ET")
        stream.set_data("\n".join(commands).encode("ascii"))
        page = writer.add_blank_page(612, 792)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        page[NameObject("/Contents")] = writer._add_object(stream)
    target = validate_managed_path(path, data_root=path.parent)
    with target.open("wb") as output:
        writer.write(output)
    return truth


def documents(lab, report):
    import core.settings as registry

    registry._settings = config(lab / "extraction-instance")
    from processors import processar_arquivo

    fixtures = lab / "documents-fixtures"
    fixtures.mkdir(exist_ok=True)
    extracted, times, correctness = [], [], []
    started = time.perf_counter()
    for company in range(80):
        path = fixtures / f"manual_ficticio_{company:03d}.pdf"
        truth = create_pdf(path, 12, company)
        t0 = time.perf_counter()
        text = processar_arquivo(str(path), base_dir=fixtures)
        elapsed = (time.perf_counter() - t0) * 1000
        times.append(elapsed)
        check = exact_facts(text, truth)
        correctness.append(all(check.values()))
        extracted.append((path.name, text, truth))
        if company % 10 == 9:
            report["extraction"] = {
                **stats(times),
                "completed_files": len(times),
                "all_three_markers_preserved": sum(correctness),
            }
            checkpoint(lab, report, f"extracted_{company + 1}")
    report["extraction"].update(
        total_pages=960,
        total_seconds=round(time.perf_counter() - started, 3),
        extracted_characters=sum(len(x[1]) for x in extracted),
        fixture_bytes=sum(p.stat().st_size for p in fixtures.glob("*.pdf")),
    )
    from docx import Document
    from openpyxl import Workbook

    mixed = []
    for index in range(20):
        marker = f"CONTRATO-{index:03d}-FINAL7319"
        document = Document()
        document.add_heading(f"Contrato ficticio de servicos {index:03d}", 0)
        for clause in range(100):
            document.add_paragraph(
                f"Clausula {clause + 1}: a empresa ficticia confere a entrega e registra o aceite do servico."
            )
        document.add_paragraph("Identificador final: " + marker)
        path = fixtures / f"contrato_{index:03d}.docx"
        document.save(path)
        t0 = time.perf_counter()
        content = processar_arquivo(str(path), base_dir=fixtures)
        mixed.append(
            {
                "format": "docx",
                "id": index,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
                "end_marker_preserved": marker in content,
            }
        )
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["pedido", "unidades", "valor_centavos"])
        for order in range(200):
            sheet.append([f"PED-{index:03d}-{order:03d}", 1 + order % 5, 1000 + 17 * order])
        marker = f"TOTAL-FINAL-{index:03d}-538300"
        sheet.append([marker, 600, 538300])
        path = fixtures / f"vendas_{index:03d}.xlsx"
        workbook.save(path)
        t0 = time.perf_counter()
        content = processar_arquivo(str(path), base_dir=fixtures)
        mixed.append(
            {
                "format": "xlsx",
                "id": index,
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
                "end_marker_preserved": marker in content,
            }
        )
    report["mixed_extraction"] = {
        "files": len(mixed),
        "end_markers_preserved": sum(x["end_marker_preserved"] for x in mixed),
        "docx_paragraphs": 2040,
        "xlsx_data_rows": 4000,
        "timings": stats([x["elapsed_ms"] for x in mixed]),
        "cases": mixed,
    }
    checkpoint(lab, report, "mixed_formats_extracted")
    # Production embedding/chunking/search on a stated subset; no fake vectors.
    import torch
    from huggingface_hub import try_to_load_from_cache

    from ai.rag import RAGService
    from core.embeddings import resolve_embedding_model_name

    torch.set_num_threads(4)
    cfg = config(lab / "rag-instance")
    cfg.decision.enabled = False
    report["embedding_id"] = resolve_embedding_model_name(cfg.embedding_model)
    if not isinstance(try_to_load_from_cache(report["embedding_id"], "config.json"), str):
        report["rag"] = {"status": "model_not_cached_no_download"}
        return
    registry._settings = cfg
    service = RAGService(settings=cfg)
    try:
        t0 = time.perf_counter()
        service._get_model()
        service.warmup()
        report["embedding_load_seconds"] = round(time.perf_counter() - t0, 3)
        index_times, chunks = [], 0
        for index, (name, text, _truth) in enumerate(extracted[:20]):
            t0 = time.perf_counter()
            count = service.index_document(text, name)
            chunks += count
            index_times.append((time.perf_counter() - t0) * 1000)
            report["rag_indexing"] = {
                **stats(index_times),
                "documents": index + 1,
                "source_pages": (index + 1) * 12,
                "chunks": chunks,
                "real_encoder": True,
                "production_chunker": True,
            }
            checkpoint(lab, report, f"indexed_{index + 1}")
        queries = []
        for company in range(0, 20, 2):
            for position, wording in [
                ("begin", "abertura"),
                ("middle", "auditoria intermediaria"),
                ("end", "encerramento"),
            ]:
                question = f"Qual o codigo de {wording} da EMPRESA FICTICIA {company:03d}?"
                t0 = time.perf_counter()
                contexts = service.search_context(question, top_k=5)
                durations = (time.perf_counter() - t0) * 1000
                expected = extracted[company][2][position]
                queries.append(
                    {
                        "company": company,
                        "position": position,
                        "elapsed_ms": round(durations, 3),
                        "expected_exact_marker": expected,
                        "hit_at_1": bool(contexts and expected in contexts[0]),
                        "hit_at_5": any(expected in item for item in contexts),
                        "returned_contexts": len(contexts),
                    }
                )
        report["rag_queries"] = queries
        report["rag"] = {
            **stats([q["elapsed_ms"] for q in queries]),
            "hit_at_1": sum(q["hit_at_1"] for q in queries) / len(queries),
            "hit_at_5": sum(q["hit_at_5"] for q in queries) / len(queries),
            "status": "measured",
            "same_template_distractors": True,
            "managed_source_ledger": False,
            "scope": "production RAG on extracted text, not web library ingestion",
        }
    finally:
        service.close()

    from core.documents import DocumentLibraryService

    queue_cfg = config(lab / "document-queue-instance")
    queue_cfg.decision.enabled = False
    registry._settings = queue_cfg
    library = DocumentLibraryService(settings=queue_cfg)
    jobs = []
    try:
        for name, _text, _truth in extracted[:5]:
            submitted_at = time.perf_counter()
            job, _record = library.submit_upload(name, (fixtures / name).read_bytes())
            jobs.append({"id": job["id"], "submitted_at": submitted_at})
        pending = list(jobs)
        completed = []
        deadline = time.perf_counter() + 300
        while pending and time.perf_counter() < deadline:
            for item in pending[:]:
                current = library.get_job(item["id"])
                if current["status"] in {"completed", "failed"}:
                    completed.append(
                        {
                            "status": current["status"],
                            "error": current.get("error", ""),
                            "submit_to_terminal_ms": round(
                                (time.perf_counter() - item["submitted_at"]) * 1000, 3
                            ),
                        }
                    )
                    pending.remove(item)
            time.sleep(0.5)
        report["managed_document_queue"] = {
            "submitted_files": len(jobs),
            "source_pages": 60,
            "finished_jobs": completed,
            "unfinished_jobs": len(pending),
            "scope": "real DocumentLibraryService queue, original PDF files, real embeddings and source ledger",
        }
        checkpoint(lab, report, "managed_queue_measured")
    finally:
        library.shutdown()
        if library._rag_service:
            library._rag_service.close()


def web(lab, report):
    import asyncio

    from playwright.sync_api import sync_playwright

    import core.settings as registry
    from core.business_records import BusinessRecordService
    from core.sqlite_store import connect
    from core.web_api.server import LocalWebApiServer
    from scripts.benchmark_e71_scale import _customer_rows, seed
    from scripts.piloto_comercial_chrome_e2e import available_port

    scratch = lab / "web-instance"
    cfg = config(scratch, report.get("installed_model_settings"))
    registry._settings = cfg
    if not cfg.get_model_path(cfg.llm_model).is_file():
        report["status"] = "missing_local_model_no_download"
        return
    records = BusinessRecordService(settings=cfg)
    with connect(records.data_file) as db:
        seed(db, "INSERT INTO business_records VALUES (?, ?, ?)", _customer_rows(2000))
    for index in range(100):
        records.save_record(
            "quotes",
            f"Proposta ficticia {index:03d}",
            {
                "titulo": f"Proposta ficticia {index:03d}",
                "valor": str(100 + 10 * index),
                "cliente": "Empresa Ficticia Orion",
                "status": "Rascunho",
            },
        )
    report["seeded_database"] = {
        "customers": 2000,
        "active_customers": 1000,
        "quotes": 100,
        "quote_sum_brl": 59500,
    }
    report["configuration"] = {
        "model_id": cfg.llm_model,
        "num_ctx": cfg.model.num_ctx,
        "num_predict": cfg.model.num_predict,
        "n_gpu_layers": cfg.model.n_gpu_layers,
        "n_threads": cfg.model.n_threads,
        "experimental_rag_cache": False,
    }
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())

    def instrument_loop(loop, label):
        def record(loop, context):
            error = context.get("exception")
            transport = context.get("transport")
            report.setdefault("asyncio_exceptions", []).append(
                {
                    "loop": label,
                    "thread": threading.current_thread().name,
                    "message": str(context.get("message", "")),
                    "error_type": type(error).__name__ if error else "",
                    "winerror": getattr(error, "winerror", None),
                    "transport_type": type(transport).__name__ if transport else "",
                }
            )
            loop.default_exception_handler(context)

        loop.set_exception_handler(record)

    async def instrument_server(scope, receive, send):
        if scope["type"] == "lifespan":
            instrument_loop(asyncio.get_running_loop(), "web_server")
        await server.app(scope, receive, send)

    server._server.config.app = instrument_server
    t0 = time.perf_counter()
    if not server.start(timeout=30):
        report["status"] = "server_start_failed"
        return
    report["server_start_seconds"] = round(time.perf_counter() - t0, 3)
    results = report.setdefault("cases", [])
    try:
        playwright_manager = sync_playwright()
        with playwright_manager as pw:
            instrument_loop(playwright_manager._loop, "playwright")
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking", "--disable-extensions"],
            )
            try:
                context = browser.new_context(
                    viewport={"width": 1440, "height": 960}, locale="pt-BR"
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
                js_errors = report.setdefault("javascript_errors", [])
                page.on("pageerror", lambda err: js_errors.append(str(err).splitlines()[0][:250]))
                sockets = report.setdefault(
                    "websocket_observation", {"opened": 0, "frames": 0, "errors": []}
                )

                def observe_socket(socket):
                    sockets["opened"] += 1
                    socket.on(
                        "framereceived",
                        lambda _frame: sockets.__setitem__("frames", sockets["frames"] + 1),
                    )
                    socket.on(
                        "socketerror", lambda error: sockets["errors"].append(str(error)[:200])
                    )

                page.on("websocket", observe_socket)
                # Wait for the initial /auth/me check to settle before clicking
                # "Criar conta": the login initializer otherwise resets a
                # freshly opened registration form after its 401 response.
                with page.expect_response(
                    lambda response: response.url.endswith("/api/v1/auth/me"),
                    timeout=25000,
                ):
                    page.goto(server.url + "/app", wait_until="load")
                page.evaluate(
                    "() => new Promise(resolve => "
                    "requestAnimationFrame(() => requestAnimationFrame(resolve)))"
                )
                page.locator("#show-register").click()
                page.locator("#register-form").wait_for(state="visible", timeout=10000)
                page.locator("#register-name").fill("Operador Ficticio Prova de Fogo")
                page.locator("#register-email").fill("prova-fogo@example.test")
                page.locator("#register-password").fill("SomenteTeste-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                report["browser_login"] = True

                def request(method, path, payload=None):
                    return page.evaluate(
                        """async ({method,path,payload})=>{
                      const r=await fetch('/api/v1'+path,{method,headers:{'Content-Type':'application/json'},
                        body:payload===null?undefined:JSON.stringify(payload)});
                      return {status:r.status,body:await r.json()};}""",
                        {"method": method, "path": path, "payload": payload},
                    )

                def poll(job_id, timeout=150, poll_interval=2):
                    deadline = time.perf_counter() + timeout
                    while time.perf_counter() < deadline:
                        current = request("GET", "/chat/jobs/" + job_id)
                        if current["status"] == 429:
                            report["status_poll_rate_limit_count"] = (
                                report.get("status_poll_rate_limit_count", 0) + 1
                            )
                            time.sleep(3)
                            continue
                        if current["status"] != 200:
                            return {
                                "status": "transport_error",
                                "http_status": current["status"],
                                "error": current["body"],
                            }
                        job = current["body"]["job"]
                        if job["status"] in {"completed", "failed", "cancelled"}:
                            return job
                        time.sleep(poll_interval)
                    request("POST", "/chat/jobs/" + job_id + "/cancel")
                    time.sleep(0.5)
                    job = request("GET", "/chat/jobs/" + job_id)["body"]["job"]
                    return {**job, "harness_timeout": True}

                def ask(case, prompt, facts, files=(), timeout=150, ui=False):
                    if report.get("selected_cases") and case not in report["selected_cases"]:
                        return {}
                    begin = time.perf_counter()
                    if ui:
                        if files:
                            page.locator("#file-input").set_input_files([str(x) for x in files])
                        page.locator("#message-input").fill(prompt)
                        with page.expect_response(
                            lambda r: (
                                r.url.endswith("/api/v1/chat/messages")
                                and r.request.method == "POST"
                            ),
                            timeout=35000,
                        ) as pending:
                            page.locator("#send-button").click()
                        response = pending.value
                        submitted = {"status": response.status, "body": response.json()}
                    else:
                        ids = []
                        for path in files:
                            attached = page.evaluate(
                                """async ({data,name})=>{
                              const body=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
                              const r=await fetch('/api/v1/chat/attachments',{method:'POST',headers:{'X-Celsius-Filename':encodeURIComponent(name)},body});
                              return {status:r.status,body:await r.json()};}""",
                                {
                                    "data": base64.b64encode(path.read_bytes()).decode("ascii"),
                                    "name": path.name,
                                },
                            )
                            if attached["status"] != 201:
                                raise RuntimeError(str(attached))
                            ids.append(attached["body"]["attachment"]["id"])
                        submitted = request(
                            "POST", "/chat/messages", {"message": prompt, "attachment_ids": ids}
                        )
                    row = {
                        "id": case,
                        "prompt": prompt,
                        "through_ui_composer": ui,
                        "http_status": submitted["status"],
                    }
                    if submitted["status"] == 202:
                        job = poll(submitted["body"]["job"]["id"], timeout)
                        response = job.get("response", "")
                        row.update(
                            job_status=job.get("status"),
                            lane=job.get("lane"),
                            intent=job.get("intent"),
                            agent_mode=job.get("agent_mode"),
                            response=response,
                            error=job.get("error"),
                            elapsed_ms=round((time.perf_counter() - begin) * 1000, 3),
                            timings=job.get("timings"),
                            harness_timeout=job.get("harness_timeout", False),
                            facts=exact_facts(response, facts),
                        )
                        row["correct"] = job.get("status") == "completed" and all(
                            row["facts"].values()
                        )
                        if ui and case in {"stock_read", "stock_read_after_movement"}:
                            try:
                                page.wait_for_function(
                                    """expected => {
                                      const items = document.querySelectorAll('.message.assistant .message-content');
                                      return items.length && items[items.length - 1].innerText.includes(expected);
                                    }""",
                                    arg=str(facts["stock"]),
                                    timeout=10000,
                                )
                                row["ui_response_visible"] = True
                            except Exception:
                                row["ui_response_visible"] = False
                                row["correct"] = False
                        if ui and case == "stock_read_with_history":
                            try:
                                page.wait_for_function(
                                    """() => {
                                      const items = document.querySelectorAll('.message.assistant .message-content');
                                      const text = items.length ? items[items.length - 1].innerText : '';
                                      return ['133', 'ENTRADA', 'SAIDA', '140'].every(part => text.includes(part));
                                    }""",
                                    timeout=10000,
                                )
                                page.locator(".message.assistant .message-content").last.screenshot(
                                    path=str(lab / "stock_with_history.png")
                                )
                                row["ui_response_visible"] = True
                            except Exception:
                                row["ui_response_visible"] = False
                                row["correct"] = False
                        row["visible_internal_reasoning"] = bool(
                            re.search(r"<(?:think|analysis)>", response, re.I)
                        )
                        if (
                            row["visible_internal_reasoning"]
                            or "resposta está incompleta" in response.casefold()
                        ):
                            row["correct"] = False
                        if case == "stock_write_confirmation":
                            row["correct"] = (
                                row["correct"] and "__CELSIUS_APPROVAL_REQUIRED__" in response
                            )
                    else:
                        row.update(correct=False, error=submitted["body"])
                    results.append(row)
                    checkpoint(lab, report, case)
                    return row

                ask(
                    "model_cold",
                    "Responda somente com o identificador ORION7319.",
                    {"token": "ORION7319"},
                    ui=True,
                )
                ask(
                    "model_warm_1",
                    "Responda somente com o identificador ORION4826.",
                    {"token": "ORION4826"},
                )
                ask(
                    "model_warm_2",
                    "Responda somente com o identificador ORION98317.",
                    {"token": "ORION98317"},
                )
                fixtures = lab / "web-fixtures"
                fixtures.mkdir(exist_ok=True)
                short = fixtures / "manual_curto.pdf"
                short_truth = create_pdf(short, 1, 801)
                ask(
                    "pdf_short",
                    "Resuma o PDF anexado informando o codigo de abertura, o prazo de entrega e o limite de credito.",
                    {"begin": short_truth["begin"], "deadline": "7", "credit": "98317"},
                    [short],
                    ui=True,
                )
                long_pdf = fixtures / "manual_longo_120_paginas.pdf"
                truth = create_pdf(long_pdf, 120, 802)
                ask(
                    "pdf_long_summary",
                    "Resuma o PDF completo e informe os tres codigos de abertura, auditoria intermediaria e encerramento. Nao invente informacoes.",
                    truth,
                    [long_pdf],
                    timeout=180,
                )
                ask(
                    "pdf_long_tail",
                    "No PDF anexado, qual e exatamente o codigo de encerramento da ultima pagina e o limite de credito aprovado?",
                    {"end": truth["end"], "credit": "98317"},
                    [long_pdf],
                    timeout=180,
                )
                ask(
                    "pdf_long_tail_explicit_access",
                    "acesse documentos. No PDF anexado, leia a ultima pagina e informe o codigo de encerramento e o limite de credito. Use somente esse anexo.",
                    {"end": truth["end"], "credit": "98317"},
                    [long_pdf],
                    timeout=180,
                )
                ask(
                    "customer_count",
                    "acesse clientes. Quantos clientes existem ao todo na base e quantos estao ativos? Conte todos, nao apenas uma pagina.",
                    {"all": "2000", "active": "1000"},
                    timeout=150,
                )
                ask(
                    "quotes_sum",
                    "acesse orcamentos. Some os valores de todos os 100 orcamentos cadastrados e informe o total geral em reais. Nao considere apenas os primeiros registros.",
                    {"sum": "59.500"},
                    timeout=150,
                )
                csv = fixtures / "vendas_ficticias.csv"
                csv.write_text(
                    "pedido;unidades;valor_centavos\n"
                    + "".join(f"{i};{1 + i % 5};{1000 + 17 * i}\n" for i in range(1000)),
                    encoding="utf-8",
                )
                ask(
                    "csv_1000_analysis",
                    "Analise a planilha CSV anexada. Calcule o total de pedidos, a soma de unidades e a soma exata de valor_centavos. Informe os tres totais sem abreviar.",
                    {"orders": "1000", "units": "3000", "cents": "9491500"},
                    [csv],
                    timeout=180,
                )
                # Exact DB-backed stock query through the production chat path.
                created = request(
                    "POST",
                    "/inventory",
                    {
                        "name": "Valvula Orion Ficticia",
                        "quantity": 120,
                        "minimum": 10,
                        "maximum": 500,
                    },
                )
                item = created.get("body", {}).get("item", {})
                report["inventory_seed_status"] = created["status"]
                if item.get("id"):
                    ask(
                        "stock_read",
                        "acesse estoque. Qual e a quantidade em estoque de Valvula Orion Ficticia?",
                        {"stock": "120"},
                        timeout=100,
                        ui=True,
                    )
                    before = request("GET", "/inventory")["body"]["items"]
                    ask(
                        "stock_write_confirmation",
                        "acesse estoque. De baixa em 7 unidades de Valvula Orion Ficticia.",
                        {},
                        timeout=100,
                        ui=True,
                    )
                    after = request("GET", "/inventory")["body"]["items"]
                    report["write_approval_no_silent_mutation"] = {
                        "same_inventory_before_human_approval": before == after
                    }
                    if report.get("demo_workflow"):
                        flow_started = time.perf_counter()
                        try:
                            page.locator("#home-tools").click()
                            page.locator("#inventory-button").click()
                            row = page.locator("#inventory-list tr").filter(
                                has_text="Valvula Orion Ficticia"
                            )
                            row.wait_for(state="visible", timeout=12000)
                            row.get_by_role(
                                "button", name="Registrar entrada de Valvula Orion Ficticia"
                            ).click()
                            page.locator("#movement-quantity").fill("20")
                            page.locator("#movement-save").click()
                            page.locator("#movement-dialog").wait_for(state="hidden", timeout=12000)
                            row.get_by_role(
                                "button", name="Registrar saida de Valvula Orion Ficticia"
                            ).click()
                            page.locator("#movement-quantity").fill("7")
                            page.locator("#movement-save").click()
                            page.locator("#movement-dialog").wait_for(state="hidden", timeout=12000)
                            page.reload(wait_until="domcontentloaded")
                            page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                            page.locator("#home-tools").click()
                            page.locator("#inventory-button").click()
                            row = page.locator("#inventory-list tr").filter(
                                has_text="Valvula Orion Ficticia"
                            )
                            row.wait_for(state="visible", timeout=12000)
                            ui_balance = "133 un." in row.inner_text()
                            history = request("GET", "/inventory-movements?item_id=" + item["id"])
                            page.locator("#home-conversations").click()
                            row_result = ask(
                                "stock_read_after_movement",
                                "acesse estoque. Qual e a quantidade em estoque de Valvula Orion Ficticia?",
                                {"stock": "133"},
                                timeout=90,
                                ui=True,
                            )
                            report["browser_business_flow"] = {
                                "status": "passed"
                                if ui_balance and row_result.get("correct")
                                else "failed",
                                "initial_stock": 120,
                                "incoming": 20,
                                "outgoing": 7,
                                "expected_final_stock": 133,
                                "ui_balance_after_reload_correct": ui_balance,
                                "history": history["body"],
                                "elapsed_ms": round((time.perf_counter() - flow_started) * 1000, 3),
                            }
                            page.screenshot(
                                path=str(lab / "demo_inventory_final.png"), full_page=False
                            )
                            if "stock_read_with_history" in report.get("selected_cases", []):
                                ask(
                                    "stock_read_with_history",
                                    "acesse estoque e liste os itens suas movimentações e quantidades",
                                    {"stock": "133", "previous": "140", "entry": "20", "exit": "7"},
                                    timeout=30,
                                    ui=True,
                                )
                            if "stock_pie_chart" in report.get("selected_cases", []):
                                second = request(
                                    "POST",
                                    "/inventory",
                                    {
                                        "name": "Peca Vega Ficticia",
                                        "quantity": 67,
                                        "minimum": 5,
                                        "maximum": 100,
                                    },
                                )
                                chart = ask(
                                    "stock_pie_chart",
                                    "Agora gere um grafico de pizza do estoque.",
                                    {},
                                    timeout=120,
                                    ui=True,
                                )
                                try:
                                    image = page.locator(
                                        ".message.assistant .message-image img"
                                    ).last
                                    image.wait_for(state="visible", timeout=15000)
                                    page.wait_for_function(
                                        """() => {
                                          const imgs = document.querySelectorAll('.message.assistant .message-image img');
                                          const img = imgs[imgs.length - 1];
                                          return img && img.complete && img.naturalWidth > 0;
                                        }""",
                                        timeout=15000,
                                    )
                                    image.screenshot(path=str(lab / "stock_pie_chart.png"))
                                    chart["ui_image_visible"] = True
                                except Exception as error:
                                    chart["ui_image_visible"] = False
                                    chart["ui_image_error"] = str(error).splitlines()[0]
                                chart["correct"] = bool(
                                    chart.get("correct")
                                    and chart.get("ui_image_visible")
                                    and second["status"] == 201
                                )
                                checkpoint(lab, report, "stock_pie_chart_visible")
                        except Exception as error:
                            report["browser_business_flow"] = {
                                "status": "failed",
                                "error": str(error),
                            }
                        checkpoint(lab, report, "browser_business_flow")
                # Cancellation and independent health reads under an active model turn.
                submitted = (
                    {"status": 0}
                    if report.get("skip_cancel_probe")
                    else request(
                        "POST",
                        "/chat/messages",
                        {
                            "message": "Escreva um manual empresarial detalhado com 100 procedimentos numerados, explicando cada procedimento em cinco frases."
                        },
                    )
                )
                if submitted["status"] == 202:
                    jid = submitted["body"]["job"]["id"]
                    health_times = []
                    for _ in range(12):
                        t0 = time.perf_counter()
                        request("GET", "/health")
                        health_times.append((time.perf_counter() - t0) * 1000)
                        time.sleep(0.2)
                    t0 = time.perf_counter()
                    cancellation = request("POST", "/chat/jobs/" + jid + "/cancel")
                    final = poll(jid, 30, poll_interval=0.05)
                    report["cancel"] = {
                        "http_status": cancellation["status"],
                        "terminal_status": final.get("status"),
                        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 3),
                    }
                    report["health_during_generation"] = stats(health_times)
                page.reload(wait_until="domcontentloaded")
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                report["session_survives_reload"] = True
                page.screenshot(path=str(lab / "web_final.png"), full_page=False)
                from core.llama_cpp import get_llama_manager

                manager = get_llama_manager()
                report["loaded_model"] = manager.current_model_id
                report["cases_passed"] = sum(bool(x.get("correct")) for x in results)
                report["cases_total"] = len(results)
                report["status"] = "measured"
            finally:
                browser.close()
    finally:
        server.stop(timeout=10)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--stage", choices=("documents", "web"), required=True)
    parser.add_argument("--cases", nargs="+", default=[])
    parser.add_argument("--installed-model-settings", action="store_true")
    parser.add_argument("--demo-workflow", action="store_true")
    parser.add_argument("--skip-cancel-probe", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=ROOT / ".tmp/firetest-20261020")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    lab = validate_managed_path(args.output_dir.resolve(), data_root=ROOT / ".tmp")
    lab.mkdir(parents=True, exist_ok=True)
    report = {
        "stage": args.stage,
        "status": "running",
        "synthetic_only": True,
        "local_only": True,
        "external_connections_allowed": False,
        "production_data_modified": False,
        "not_a_production_sla": True,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "limits": {"per_chat_timeout_seconds": 180, "minimum_ram_gb_required": 6},
        "python": sys.version,
        "model_or_encoder_mocked": False,
        "selected_cases": args.cases,
        "demo_workflow": args.demo_workflow,
        "skip_cancel_probe": args.skip_cancel_probe,
    }
    offline_controls(report)
    if args.installed_model_settings:
        from core.settings import get_settings

        installed = get_settings()
        report["installed_model_settings"] = {
            name: getattr(installed.model, name)
            for name in (
                "llm_model",
                "num_ctx",
                "num_predict",
                "n_gpu_layers",
                "n_threads",
                "n_batch",
            )
        }
    resources = Resources().start()
    start = time.perf_counter()
    try:
        if resources.psutil.virtual_memory().available < 6 * 2**30:
            raise RuntimeError("Insufficient available RAM for bounded model evaluation")
        {"web": web, "documents": documents}[args.stage](lab, report)
        if report["status"] == "running":
            report["status"] = "measured"
    except Exception as error:
        import traceback

        report["status"] = "runner_error"
        report["error"] = type(error).__name__ + ": " + str(error)
        report["traceback"] = traceback.format_exc()
    finally:
        report["resources"] = resources.finish()
        report["total_seconds"] = round(time.perf_counter() - start, 3)
        checkpoint(lab, report, report["status"])
    return 0 if report["status"] == "measured" else 2


if __name__ == "__main__":
    raise SystemExit(main())
