"""Celsius Web: conversa REAL no modelo GGUF e resumo de PDF ficticio.

Usa Chrome real headless, servidor 127.0.0.1 e diretorio temporario.
NAO interage com cadastros existentes; NAO baixa pesos; --run obrigatorio.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from core.web_api.server import LocalWebApiServer
from scripts.piloto_comercial_chrome_e2e import (
    ROOT,
    available_port,
    isolated_settings,
)


def make_pdf(path: Path) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 40 750 Td (Manual ficticio da empresa) Tj "
        b"0 -22 Td (Prazo de atendimento: 3 dias uteis.) Tj "
        b"0 -22 Td (Estoque inicial: 12 unidades.) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as target:
        writer.write(target)


def ask(page, prompt: str, *, upload: Path | None = None, timeout_seconds=160):
    if upload is not None:
        page.locator("#file-input").set_input_files(str(upload))
    page.locator("#message-input").fill(prompt)
    with page.expect_response(
        lambda response: (
            response.url.endswith("/api/v1/chat/messages") and response.request.method == "POST"
        ),
        timeout=35_000,
    ) as pending:
        page.locator("#send-button").click()
    response = pending.value
    if response.status != 202:
        return {"submitted_status": response.status, "job_status": "submit_failed"}
    envelope = response.json()
    job = envelope["job"]
    job_id = job["id"]
    last = job
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        current = page.evaluate(
            """async (jid)=>{
            const token = state.authToken || '';
            const r=await fetch('/api/v1/chat/jobs/'+encodeURIComponent(jid), {
                headers: token ? {'Authorization':'Bearer '+token} : {}
            });
            if(!r.ok)return {status:'http_error_'+r.status};
            return (await r.json()).job;
        }""",
            job_id,
        )
        last = current
        if current["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(1.25)
    reply = last.get("response", "")
    return {
        "submitted_status": response.status,
        "job_status": last.get("status"),
        "lane": last.get("lane"),
        "intent": last.get("intent"),
        "elapsed_seconds": round(timeout_seconds - max(0, deadline - time.monotonic()), 1),
        "response_chars": len(reply),
        "response_contains_expected_keywords": (
            (
                any(x in reply.lower() for x in ("3 dias", "três dias"))
                and any(x in reply.lower() for x in ("12 unidades", "doze unidades"))
            )
            if upload
            else "test" in reply.lower() or "certo" in reply.lower()
        ),
        "response_excerpt_synthetic_only": reply[:240],
        "error_type": str(last.get("error", ""))[:190],
    }


def run(scratch: Path, *, chat_timeout: int) -> dict:
    cfg = isolated_settings(scratch)
    cfg.model.llm_model = "qwen3-8b-q4km"
    cfg.model.enabled_llm_model_ids = ["qwen3-8b-q4km"]
    cfg.model.num_ctx = 3072
    cfg.model.num_predict = 512
    cfg.model.n_batch = 256
    cfg.model.n_gpu_layers = -1
    cfg.model.use_mlock = False
    cfg.model.warm_up_on_load = False
    cfg.initialize()
    model_path = cfg.get_model_path(cfg.llm_model)
    outcome = {
        "real_chrome": True,
        "loopback_only": True,
        "isolated_data": True,
        "model_id": cfg.llm_model,
        "local_model_exists": model_path.is_file(),
        "chat": None,
        "pdf_summary": None,
        "real_inference_approved": False,
        "demo_approved": False,
    }
    if not model_path.is_file():
        outcome["status"] = "model_file_not_found"
        return outcome
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    if not server.start(timeout=30):
        outcome["status"] = "server_failed"
        return outcome
    # O runner roda num processo exclusivo. Vincular a configuracao isolada
    # ao roteador global evita dois carregamentos com parametros conflitantes.
    import core.settings as settings_registry

    previous_settings = settings_registry._settings
    settings_registry._settings = cfg
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--no-sandbox", "--disable-background-networking"],
            )
            try:
                page = browser.new_page(viewport={"width": 1365, "height": 860})
                errors = []
                page.on("pageerror", lambda err: errors.append(str(err).splitlines()[0][:120]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30_000)
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Teste Real do Jarvis")
                page.locator("#register-email").fill("modelo-real@example.test")
                page.locator("#register-password").fill("SenhaFicticia-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25_000)
                try:
                    outcome["chat"] = ask(
                        page,
                        "Diga apenas: Teste concluido com sucesso.",
                        timeout_seconds=chat_timeout,
                    )
                except Exception as err:
                    outcome["chat"] = {
                        "exception_type": type(err).__name__,
                        "message": str(err).splitlines()[0][:200],
                    }
                pdf = scratch / "manual_empresa_ficticia.pdf"
                make_pdf(pdf)
                try:
                    outcome["pdf_summary"] = ask(
                        page,
                        "Leia o PDF anexado e resuma os dois dados principais "
                        "(prazo e estoque). Nao invente.",
                        upload=pdf,
                        timeout_seconds=chat_timeout,
                    )
                except Exception as err:
                    outcome["pdf_summary"] = {
                        "exception_type": type(err).__name__,
                        "message": str(err).splitlines()[0][:200],
                    }
                from core.llama_cpp import get_llama_manager

                manager = get_llama_manager()
                outcome["model_loaded_id"] = getattr(manager, "current_model_id", None)
                outcome["javascript_error_count"] = len(errors)
                outcome["javascript_errors"] = errors[:5]
                outcome["real_inference_approved"] = bool(
                    outcome["chat"]
                    and outcome["chat"].get("job_status") == "completed"
                    and outcome["chat"].get("lane") == "model"
                    and outcome["model_loaded_id"] == cfg.llm_model
                )
                outcome["pdf_summary_verified"] = bool(
                    outcome["pdf_summary"]
                    and outcome["pdf_summary"].get("job_status") == "completed"
                    and outcome["pdf_summary"].get("response_contains_expected_keywords")
                )
            finally:
                browser.close()
    except Exception as err:
        outcome["runner_exception"] = type(err).__name__ + ": " + str(err)[:180]
    finally:
        settings_registry._settings = previous_settings
        server.stop(timeout=8)
    outcome["status"] = (
        "model_and_pdf_accepted"
        if outcome.get("real_inference_approved") and outcome.get("pdf_summary_verified")
        else "needs_fix"
    )
    return outcome


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--timeout", type=int, default=135)
    args = p.parse_args()
    if not args.run:
        p.print_help()
        return 0
    if args.timeout < 30 or args.timeout > 240:
        p.error("Timeout per chat: 30..240 seconds")
    temp_root = ROOT / ".tmp" / "piloto_comercial"
    temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="real-llm-", dir=temp_root, ignore_cleanup_errors=True
    ) as folder:
        result = run(Path(folder), chat_timeout=args.timeout)
        output = temp_root / f"jarvis_real_model_{int(time.time())}.json"
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "report": str(output),
                    "chat": result["chat"],
                    "pdf": result["pdf_summary"],
                    "real_model": result.get("model_loaded_id"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 0 if result["status"] == "model_and_pdf_accepted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
