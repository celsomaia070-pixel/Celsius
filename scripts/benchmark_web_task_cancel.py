"""Opt-in real HTTP task cancellation rehearsal with scripted local work and fake reads."""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import config, offline_controls
from scripts.benchmark_web_document_concurrency import PROBE, http


def legacy_http(page, method, path, token, payload=None):
    return page.evaluate(
        """async ({method,path,token,payload})=>{
          const start=performance.now();
          const response=await fetch('/api/v1'+path,{method,
            headers:{'Content-Type':'application/json','Authorization':'Bearer '+token},
            body:payload===null?undefined:JSON.stringify(payload)});
          return {status:response.status,body:await response.json(),ms:performance.now()-start};
        }""",
        {"method": method, "path": path, "token": token, "payload": payload},
    )


def run(lab: Path) -> int:
    report = {
        "synthetic_only": True,
        "scope": "legacy local API cancellation and authenticated finished-task control",
        "scripted_responder": True,
        "gguf_or_encoder_inference": False,
        "legacy_policy_flag_in_fixture": False,
        "installed_policy_changed": False,
        "controlled_release_seconds": 2,
        "checks": {},
        "phases": {},
        "javascript_errors": [],
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    import ai.tools as tools
    import core.settings as registry
    import core.tool_policy as policy
    import core.web_api.server as server_module
    from ai.task_runtime import handle_task_command
    from core.agent_tasks import AgentTaskStore
    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.operation_control import OperationCancelled
    from core.resource_access import SYSTEM, bind_principal
    from core.web_api import EventHub, create_app
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port

    cfg = config(lab / "instance")
    cfg.agent.explicit_module_access = False
    cfg.mobile.pairing_token = "synthetic-task-cancel-token-2026"
    cfg.voice.enabled = cfg.features.memory = cfg.decision.enabled = False
    registry._settings = cfg
    entered, release = threading.Event(), threading.Event()
    state = {"phase": "control", "task_id": "", "effects": []}
    name = "ler_ficticio_cancelamento_web"
    definition = tools.Ferramenta(
        name,
        "Leitura ficticia sem efeitos externos",
        {
            "type": "object",
            "properties": {"position": {"type": "integer"}},
            "required": ["position"],
        },
        lambda **_: None,
    )
    original_get, original_execute = tools.obter_ferramenta, tools.executar_ferramenta
    previous_policy = policy._POLICIES.get(name)

    def execute(tool_name, arguments, **kwargs):
        if tool_name != name:
            return original_execute(tool_name, arguments, **kwargs)
        state["effects"].append(arguments["position"])
        if state["phase"] == "opaque" and arguments["position"] == 1:
            entered.set()
            assert release.wait(8), "Synthetic native call was not released"
        return "LEITURA_FICTICIA_CONFIRMADA"

    def loop(_prompt, *, task_session, should_cancel=None, **_kwargs):
        state["task_id"] = task_session.task["id"]
        if state["phase"] == "control":
            task_session.finish("CONTROLE_FICTICIO_CONCLUIDO")
            return "CONTROLE_FICTICIO_CONCLUIDO", []
        if state["phase"] == "model":
            entered.set()
            while not release.wait(0.02):
                if should_cancel and should_cancel():
                    raise OperationCancelled()
            if should_cancel and should_cancel():
                raise OperationCancelled()
        count = 1 if state["phase"] == "model" else 2
        task_session.queue(
            [],
            [
                {
                    "id": str(position),
                    "function": {"name": name, "arguments": {"position": position}},
                }
                for position in range(1, count + 1)
            ],
            {name},
        )
        task_session.drain()
        task_session.finish("LEITURAS_FICTICIAS_CONCLUIDAS")
        return "LEITURAS_FICTICIAS_CONCLUIDAS", []

    def respond(prompt, **kwargs):
        return handle_task_command(prompt, settings=cfg, loop=loop, **kwargs) or "CONTROLE_FICTICIO"

    tools.obter_ferramenta = lambda tool_name: (
        definition if tool_name == name else original_get(tool_name)
    )
    tools.executar_ferramenta = execute
    policy._POLICIES[name] = policy.ToolPolicy(policy.Risk.READ, "Leitura ficticia de laboratorio")
    hub = EventHub()
    chat = ChatCoordinator(
        settings=cfg,
        event_hub=hub,
        conversation_manager=ConversationManager(cfg.data_dir / "conversations"),
        responder=respond,
        ensure_model_ready=lambda _: None,
    )
    app = create_app(settings=cfg, event_hub=hub, chat_coordinator=chat)
    original_factory = server_module.create_app
    try:
        server_module.create_app = lambda **_: app
        server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    finally:
        server_module.create_app = original_factory
    store = AgentTaskStore(cfg.data_dir / "agent_tasks.db")
    timers = []
    try:
        assert server.start(timeout=25)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking"],
            )
            try:
                pages = []
                for _label in ("alpha", "beta", "legacy"):
                    context = browser.new_context(viewport={"width": 1365, "height": 900})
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
                    pages.append(page)
                alpha, beta, legacy = pages
                token = cfg.mobile.pairing_token
                for phase in ("model", "opaque"):
                    state.update(phase=phase, task_id="", effects=[])
                    entered.clear()
                    release.clear()
                    initial = legacy_http(
                        legacy,
                        "POST",
                        "/chat/messages",
                        token,
                        {
                            "message": f"TAREFA: Leituras ficticias {phase}",
                            "agent_mode": "executor",
                        },
                    )
                    assert initial["status"] == 202, initial
                    job = initial["body"]["job"]
                    deadline = time.monotonic() + 5
                    while not entered.is_set() and time.monotonic() < deadline:
                        legacy.wait_for_timeout(20)
                    assert entered.is_set(), "Scripted task did not reach its controlled boundary"
                    task_id = state["task_id"]
                    path = f"/agents/tasks/{task_id}/cancel?scope={job['conversation_id']}"
                    other = legacy_http(
                        legacy,
                        "POST",
                        path.replace(job["conversation_id"], "foreign-conversation"),
                        token,
                    )
                    report["checks"][phase + "_foreign_conversation_denied"] = (
                        other["status"] == 404
                    )
                    with bind_principal(SYSTEM):
                        before = store.get(task_id, job["conversation_id"])
                    report["checks"][phase + "_checkpoint_is_really_legacy"] = not before.get(
                        "authorization"
                    )
                    started = time.perf_counter()
                    ack = legacy_http(legacy, "POST", path, token)
                    timer = threading.Timer(2, release.set)
                    timers.append(timer)
                    timer.start()
                    current = job
                    while time.perf_counter() - started < 8:
                        current = legacy_http(legacy, "GET", "/chat/jobs/" + job["id"], token)[
                            "body"
                        ]["job"]
                        if current["status"] in {"completed", "failed", "cancelled"}:
                            break
                        legacy.wait_for_timeout(150)
                    stopped_ms = round((time.perf_counter() - started) * 1000, 3)
                    timer.cancel()
                    release.set()
                    with bind_principal(SYSTEM):
                        saved = store.get(task_id, job["conversation_id"])
                    health = http(beta, "GET", "/health")
                    report["phases"][phase] = {
                        "ack_status": ack["status"],
                        "ack_ms": ack["ms"],
                        "observed_terminal_ms": stopped_ms,
                        "transport_job_status": current["status"],
                        "checkpoint_status": saved["status"],
                        "synthetic_read_calls": list(state["effects"]),
                        "independent_browser_health_ms": health["ms"],
                    }
                    report["checks"][phase + "_cancel_acknowledged"] = ack["status"] == 200
                    report["checks"][phase + "_checkpoint_remains_cancelled"] = (
                        saved["status"] == "cancelled" and saved.get("authorization_closed") is True
                    )
                    expected = [] if phase == "model" else [1]
                    report["checks"][phase + "_no_later_synthetic_read"] = (
                        state["effects"] == expected
                    )
                    report["checks"][phase + "_independent_browser_http_available"] = (
                        health["status"] == 200 and health["ms"] < 500
                    )
                    if phase == "model":
                        report["checks"]["model_control_stops_before_gate_release"] = (
                            stopped_ms < 1000
                        )
                    else:
                        report["checks"]["opaque_read_result_preserved"] = (
                            saved["steps"][0]["status"] == "succeeded"
                        )
                for label, page in (("alpha", alpha), ("beta", beta)):
                    if label == "alpha":
                        page.locator("#show-register").click()
                        page.locator("#register-name").fill("Operador Ficticio Alpha")
                        page.locator("#register-email").fill("alpha@example.test")
                        page.locator("#register-password").fill("Synthetic-password-2026!")
                        page.locator("#register-form button[type=submit]").click()
                        page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                        assert (
                            http(
                                page,
                                "POST",
                                "/auth/register",
                                {
                                    "email": "beta@example.test",
                                    "password": "Synthetic-password-2026!",
                                },
                            )["status"]
                            == 201
                        )
                    elif label == "beta":
                        page.locator("#login-email").fill("beta@example.test")
                        page.locator("#login-password").fill("Synthetic-password-2026!")
                        page.locator("#login-form button[type=submit]").click()
                        page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                state.update(phase="control", task_id="", effects=[])
                normal = http(
                    alpha,
                    "POST",
                    "/chat/messages",
                    {
                        "message": "TAREFA: Confirme o controle ficticio concluido",
                        "agent_mode": "executor",
                    },
                )
                assert normal["status"] == 202, normal
                job = normal["body"]["job"]
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    result = http(alpha, "GET", "/chat/jobs/" + job["id"])["body"]["job"]
                    if result["status"] in {"completed", "failed", "cancelled"}:
                        break
                    alpha.wait_for_timeout(150)
                report["checks"]["following_authenticated_job_completes"] = (
                    result["status"] == "completed"
                )
                task_id = state["task_id"]
                path = f"/agents/tasks/{task_id}/cancel?scope={job['conversation_id']}"
                report["checks"]["authenticated_task_foreign_cancel_denied"] = (
                    http(beta, "POST", path)["status"] == 404
                )
                alpha_id = http(alpha, "GET", "/auth/me")["body"]["id"]
                with bind_principal(SYSTEM):
                    before = store.get(task_id, f"{alpha_id}:{job['conversation_id']}")
                own = http(alpha, "POST", path)
                with bind_principal(SYSTEM):
                    after = store.get(task_id, before["scope"])
                report["checks"]["finished_authenticated_task_is_preserved"] = (
                    own["status"] == 200 and after == before and after["status"] == "completed"
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                report["checks"]["no_rag_model_initialized"] = (
                    server.app.state.document_service._rag_service is None
                )
            finally:
                release.set()
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:500]}
    finally:
        release.set()
        for timer in timers:
            timer.cancel()
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            chat.shutdown()
            server.app.state.document_service.shutdown()
        tools.obter_ferramenta, tools.executar_ferramenta = original_get, original_execute
        if previous_policy is None:
            policy._POLICIES.pop(name, None)
        else:
            policy._POLICIES[name] = previous_policy
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "task_cancel.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if not args.run or not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use --run and a new folder beneath output/ or .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab)


if __name__ == "__main__":
    raise SystemExit(main())
