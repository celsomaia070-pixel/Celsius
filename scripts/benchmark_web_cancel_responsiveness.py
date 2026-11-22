"""Opt-in ASGI replay: queued cancellation must not block unrelated HTTP requests."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from core.chat_service import ChatCoordinator
from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from core.settings import Settings
from core.web_api.app import create_app
from core.web_api.events import EventHub


def replay_case(root: Path, *, stall_seconds: float = 1.0) -> dict:
    settings = Settings(
        _env_file=None,
        base_dir=root,
        data_dir=root / "data",
        resources_dir=root / "resources",
        logs_dir=root / "logs",
        inventory_file=root / "inventory.json",
        memorias_file=root / "memory.json",
    )
    settings.agent.explicit_module_access = False
    settings.features.memory = settings.features.rag = False
    settings.decision.enabled = False
    settings.mobile.pairing_token = "synthetic-web-cancel-bootstrap"
    active_entered, active_release = threading.Event(), threading.Event()
    save_entered, save_release, save_finished = (threading.Event() for _ in range(3))
    poll_entered = threading.Event()
    observed = {}

    def respond(_prompt, **_kwargs):
        if not active_entered.is_set():
            active_entered.set()
            if not active_release.wait(10):
                raise RuntimeError("Synthetic responder was not released")
        return "Resposta fictícia concluída."

    hub = EventHub()
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=hub,
        responder=respond,
        ensure_model_ready=lambda _status: None,
    )
    original_save = coordinator.conversations.add_message
    original_get = coordinator.get_job

    def observed_get(job_id):
        if save_entered.is_set() and not save_finished.is_set():
            poll_entered.set()
        return original_get(job_id)

    def delayed_save(*args, **kwargs):
        if kwargs.get("metadata", {}).get("interrupted"):
            save_entered.set()
            observed["save_released_by_probe"] = save_release.wait(stall_seconds)
            save_finished.set()
        return original_save(*args, **kwargs)

    coordinator.conversations.add_message = delayed_save
    coordinator.get_job = observed_get
    app = create_app(settings=settings, chat_coordinator=coordinator, event_hub=hub)
    try:
        with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as caller:
            identities = []
            for name in ("alpha", "beta"):
                credentials = {
                    "email": name + "@example.test",
                    "password": "Synthetic-password-2026!",
                }
                registration_headers = (
                    identities[0]
                    if identities
                    else {"Authorization": "Bearer " + settings.mobile.pairing_token}
                )
                registered = client.post(
                    "/api/v1/auth/register", json=credentials, headers=registration_headers
                )
                assert registered.status_code == 201, registered.text
                logged_in = client.post("/api/v1/auth/login", json=credentials)
                assert logged_in.status_code == 200, logged_in.text
                identities.append({"Authorization": "Bearer " + logged_in.json()["access_token"]})
            alpha, beta = identities

            def send(message):
                result = client.post(
                    "/api/v1/chat/messages", json={"message": message}, headers=alpha
                )
                assert result.status_code == 202, result.text
                return result.json()["job"]

            active = send("Explique um conceito fictício de energia.")
            assert active_entered.wait(3)
            queued = send("Explique outro conceito fictício de energia.")
            assert queued["status"] == "queued"
            path = "/api/v1/chat/jobs/" + queued["id"]
            foreign_read = client.get(path, headers=beta).status_code
            foreign_cancel = client.post(path + "/cancel", headers=beta).status_code
            cancel = caller.submit(client.post, path + "/cancel", headers=alpha)
            assert save_entered.wait(3), "Cancellation did not reach persistence"
            try:
                poll = caller.submit(client.get, path, headers=alpha)
                assert poll_entered.wait(3), "Concurrent status request did not start"
                started = perf_counter()
                health = client.get("/api/v1/health")
                health_ms = (perf_counter() - started) * 1000
                served_during_save = not save_finished.is_set()
            finally:
                save_release.set()
            cancelled = cancel.result(timeout=5)
            polled = poll.result(timeout=5)
            assert cancelled.status_code == 200, cancelled.text
            terminal = cancelled.json()["job"]
            history = client.get(
                "/api/v1/chat/conversations/" + queued["conversation_id"], headers=alpha
            ).json()["conversation"]["messages"]
            saved = next(item for item in reversed(history) if item["role"] == "assistant")
            repeated = client.post(path + "/cancel", headers=alpha)
            active_release.set()
            coordinator._jobs[active["id"]].future.result(timeout=5)
            following = send("Explique um terceiro conceito fictício de energia.")
            coordinator._jobs[following["id"]].future.result(timeout=5)
            recovered = client.get("/api/v1/chat/jobs/" + following["id"], headers=alpha).json()[
                "job"
            ]
            checks = {
                "health_during_pending_save": health.status_code == 200 and served_during_save,
                "foreign_read_denied": foreign_read == 404,
                "foreign_cancel_denied": foreign_cancel == 404,
                "owner_cancelled": terminal["status"] == "cancelled",
                "owner_poll_preserved": polled.status_code == 200
                and polled.json()["job"]["status"] == "cancelled",
                "history_source": saved["metadata"]["source"] == "web",
                "history_cancelled": saved["metadata"]["timings"]["response_state"] == "cancelled",
                "repeat_cancel_terminal": repeated.json()["job"]["status"] == "cancelled",
                "queue_recovers": recovered["status"] == "completed",
            }
            return {
                "controlled_save_stall_ms": stall_seconds * 1000,
                "health_ms": round(health_ms, 3),
                "checks": checks,
                "contract_pass": all(checks.values()),
                **observed,
            }
    finally:
        save_release.set()
        active_release.set()
        coordinator.shutdown()
        coordinator._executor.shutdown(wait=True)
        coordinator._read_executor.shutdown(wait=True)


def run(output_dir: Path, *, rounds: int = 3) -> dict:
    output_dir = output_dir.resolve()
    if not any(output_dir.is_relative_to(ROOT / name) for name in ("output", ".tmp")):
        raise ValueError("Use uma pasta nova em output/ ou .tmp/.")
    output_dir.mkdir(parents=True, exist_ok=False)
    cases = [replay_case(output_dir / "fixtures" / str(i)) for i in range(rounds)]
    report = {
        "synthetic_only": True,
        "transport": "in_process_ASGI_HTTP_TestClient",
        "coordinator_auth_and_storage_real": True,
        "responder_simulated": True,
        "save_wait_controlled": True,
        "concurrent_owner_status_poll": True,
        "model_loaded": False,
        "not_a_browser_model_or_disk_throughput_benchmark": True,
        "chat_router_sha256": hashlib.sha256(
            (ROOT / "core/web_api/chat.py").read_bytes()
        ).hexdigest(),
        "case_count": len(cases),
        "contract_pass_count": sum(case["contract_pass"] for case in cases),
        "cases": cases,
    }
    atomic_write_json(
        validate_managed_path(output_dir / "web_cancel.json", data_root=output_dir), report
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if not args.run:
        parser.error("Use --run para executar apenas com dados fictícios.")
    report = run(args.output_dir)
    print(json.dumps({key: report[key] for key in ("case_count", "contract_pass_count", "cases")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
