"""P4 browser end-to-end: synthetic transcript, real Celsius Web and chat.

IMPORTANT: Audio-to-text is stubbed in this test. The UI/confirmation,
authorization, database, XLSX download and browser are real. Microphone/STT
hardware verification remains pending. Uses only qa-chat-p2-* fictitious data.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

import core.settings as registry
from core.web_api.server import LocalWebApiServer
from scripts.benchmark_enterprise_firetest import offline_controls
from scripts.iniciar_piloto_incremental import available_port, config, profile_path


def simulated_speech(page, transcript: str) -> dict:
    """Drive stopVoiceInput with a synthetic audio frame and mocked STT only."""
    return page.evaluate(
        """async spoken => {
          const previousApi = api;
          api = async (path, options) => {
            if (path === '/voice/transcribe') return {transcript:spoken};
            return previousApi(path, options);
          };
          try {
            state.voiceInputRecording = true;
            state.voiceInputBusy = false;
            state.voiceInputTurn = null;
            state.voiceInputChunks = [new Float32Array(4096).fill(0.018)];
            state.voiceInputSpeechDetected = true;
            await stopVoiceInput();
            return {
              draft: elements.input.value,
              review: !elements.voiceReview.hidden,
              status: elements.voiceInputStatus.textContent,
            };
          } finally {
            api = previousApi;
          }
        }""",
        transcript,
    )


def confirm(page, *, timeout_seconds=18) -> dict:
    with page.expect_response(
        lambda r: r.url.endswith("/api/v1/chat/messages") and r.request.method == "POST",
        timeout=10000,
    ) as submitted:
        page.locator("#voice-review-confirm").click()
    response = submitted.value
    assert response.status == 202, f"Submit HTTP {response.status}"
    job = response.json()["job"]
    deadline = time.monotonic() + timeout_seconds
    while job["status"] not in {"completed", "cancelled", "failed"} and time.monotonic() < deadline:
        time.sleep(0.15)
        job = page.evaluate(
            """async id => {
              const headers = state.authToken ? {'Authorization':'Bearer '+state.authToken} : {};
              const res = await fetch('/api/v1/chat/jobs/'+encodeURIComponent(id), {headers});
              return res.ok ? (await res.json()).job : {status:'http_'+res.status};
            }""",
            job["id"],
        )
    return job


def run(profile: str) -> dict:
    if not profile.startswith("qa-chat-p2-"):
        raise ValueError("P4 só usa perfil de testes fictícios qa-chat-p2-*.")
    folder = profile_path(profile)
    if not (folder / "data").is_dir():
        raise ValueError("Primeiro execute o script P2 no perfil QA escolhido.")
    cfg = config(folder)
    cfg.agent.explicit_module_access = True
    registry._settings = cfg
    offline_controls({})
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    report = {
        "status": "failed",
        "profile": profile,
        "steps": {},
        "errors": [],
        "speech_recognition": "simulated_transcript_no_microphone",
    }
    if not server.start(timeout=30):
        report["errors"].append("server_start")
        return report
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking", "--disable-extensions"],
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="pt-BR")
                page.on("pageerror", lambda err: report["errors"].append("JS: " + str(err)[:180]))
                post_urls = []
                page.on(
                    "request",
                    lambda req: (
                        post_urls.append(req.url)
                        if req.method == "POST" and req.url.endswith("/api/v1/chat/messages")
                        else None
                    ),
                )
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("chat-p2@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                page.locator("#home-conversations").click()
                page.locator("#message-input").wait_for(state="visible")
                assert page.locator("#voice-review").is_hidden()
                report["steps"]["logged_in_and_preview_hidden"] = "passed"

                message = "acesse estoque e gere uma planilha do meu estoque"
                preview = simulated_speech(page, message)
                assert preview["draft"] == message and preview["review"], preview
                assert "Transcrição pendente" in preview["status"]
                assert len(post_urls) == 0, "Spoken stock export was sent without confirmation!"
                report["steps"]["stock_export_stays_draft_until_confirmed"] = "passed"
                page.locator("#voice-review-cancel").click()
                assert page.locator("#voice-review").is_hidden()
                assert not page.locator("#message-input").input_value()
                assert len(post_urls) == 0, "Discarded voice request was transmitted"
                report["steps"]["discard_sends_nothing"] = "passed"

                denied_preview = simulated_speech(page, "liste o estoque")
                assert denied_preview["review"]
                denied_job = confirm(page)
                assert denied_job["status"] == "completed", denied_job
                assert "Sem permissão para acessar ESTOQUE" in denied_job.get("response", "")
                assert not denied_job.get("attachments")
                assert denied_job.get("timings", {}).get("model_state") == "not_used"
                report["steps"]["voice_without_module_permission_is_denied"] = "passed"

                agenda = "acesse agenda e liste meus compromissos"
                preview = simulated_speech(page, agenda)
                assert preview["review"] and preview["draft"] == agenda
                job = confirm(page)
                assert job["status"] == "completed", job
                assert "Reuniao Piloto Chat P2" in job.get("response", ""), job
                assert job.get("timings", {}).get("model_state") == "not_used", job
                assert page.locator("#voice-review").is_hidden()
                report["steps"]["voice_review_then_real_agenda_read"] = "passed"

                stock = simulated_speech(page, "acesse estoque e gere uma planilha do meu estoqui")
                assert stock["review"]
                # The operator can fix a speech-recognition error before sending.
                page.locator("#message-input").fill(message)
                assert len(post_urls) == 2, "Edited transcript was sent before confirmation"
                job = confirm(page)
                assert job["status"] == "completed", job
                assert job.get("timings", {}).get("model_state") == "not_used"
                attachments = job.get("attachments") or []
                assert len(attachments) == 1 and attachments[0]["name"] == "estoque-celsius.xlsx"
                token = page.evaluate("state.authToken || ''")
                download = page.request.get(
                    server.url + "/api/v1/chat/attachments/" + attachments[0]["id"],
                    headers={"Authorization": "Bearer " + token},
                )
                assert download.status == 200
                sheet = load_workbook(io.BytesIO(download.body()), data_only=True).active
                rows = [
                    (sheet.cell(i, 1).value, sheet.cell(i, 3).value)
                    for i in range(2, sheet.max_row + 1)
                ]
                assert ("Valvula Ficticia P2", 17) in rows, rows
                report["steps"]["voice_review_then_real_stock_excel"] = "passed"

                before = len(post_urls)
                dangerous = simulated_speech(page, "acesse estoque e de baixa em 2 unidades")
                assert dangerous["review"], dangerous
                page.locator("#voice-review-cancel").click()
                assert len(post_urls) == before, "Voice write reached chat without confirmation"
                page.locator("#home-tools").click()
                page.locator("#inventory-button").click()
                item = page.locator("#inventory-list tr").filter(has_text="Valvula Ficticia P2")
                item.wait_for(state="visible", timeout=12000)
                assert "17 un." in item.inner_text(), "Voice changed the stock quantity"
                report["steps"]["spoken_write_cancel_does_not_modify_stock"] = "passed"

                # Current P3 reports must all stop for a human review before any
                # chat request. STT is mocked, the actual browser controls are not.
                page.locator("#home-conversations").click()
                page.locator("#message-input").wait_for(state="visible", timeout=12000)
                for scope, phrase in (
                    ("customers", "acesse clientes e gere um relatorio de clientes em excel"),
                    ("quotes", "acesse orcamentos e gere um relatorio de orcamentos em excel"),
                    (
                        "suppliers",
                        "acesse fornecedores e gere um relatorio de fornecedores em excel",
                    ),
                ):
                    before = len(post_urls)
                    preview = simulated_speech(page, phrase)
                    assert preview["review"] and preview["draft"] == phrase, preview
                    assert len(post_urls) == before, f"{scope} report auto-submitted by voice"
                    page.locator("#voice-review-cancel").click()
                    assert page.locator("#voice-review").is_hidden()
                    assert not page.locator("#message-input").input_value()
                    assert len(post_urls) == before, f"{scope} report transmitted after discard"
                    report["steps"][f"{scope}_report_requires_explicit_review"] = "passed"

                # Simulate an authenticated work card with a pending inventory
                # approval. Recognized "autorizo" is not final authorization:
                # the card must remain actionable if the operator discards.
                page.evaluate("""() => {
                    window.__qaPreviousWorkMode = state.workMode;
                    window.__qaPreviousWorkTask = state.workTask;
                    state.workMode = true;
                    state.workTask = {steps: [{
                      approval_code: 'ABC12345', tool: 'saida_estoque',
                      status: 'awaiting_approval'
                    }]};
                    const card = document.createElement('section');
                    card.className = 'work-approval';
                    card.dataset.code = 'ABC12345';
                    card.dataset.inventory = 'true';
                    card.dataset.direction = 'saida';
                    card.id = 'qa-voice-approval-card';
                    elements.messages.append(card);
                }""")
                try:
                    before = len(post_urls)
                    preview = simulated_speech(page, "autorizo a baixa do estoque")
                    assert preview["review"] and preview["draft"] == "AUTORIZAR ABC12345", preview
                    assert len(post_urls) == before, "Spoken authorization auto-submitted!"
                    assert (
                        page.locator("#qa-voice-approval-card").get_attribute("data-resolved")
                        != "true"
                    )
                    page.locator("#voice-review-cancel").click()
                    assert len(post_urls) == before, "Discarded approval reached backend"
                    assert not page.locator("#message-input").input_value()
                    assert (
                        page.locator("#qa-voice-approval-card").get_attribute("data-resolved")
                        != "true"
                    )
                    report["steps"]["spoken_inventory_approval_waits_for_manual_review"] = "passed"
                finally:
                    page.evaluate("""() => {
                      document.querySelector('#qa-voice-approval-card')?.remove();
                      state.workMode = window.__qaPreviousWorkMode;
                      state.workTask = window.__qaPreviousWorkTask;
                      delete window.__qaPreviousWorkMode;
                      delete window.__qaPreviousWorkTask;
                    }""")
            finally:
                browser.close()
    except Exception as exc:
        report["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:250])
    finally:
        server.stop(timeout=10)
    report["status"] = "pass" if len(report["steps"]) == 11 and not report["errors"] else "failed"
    report["timestamp"] = datetime.now().isoformat()
    (folder / "p4_voice_review_e2e_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    result = run(args.profile)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    raise SystemExit(0 if result["status"] == "pass" else 1)
