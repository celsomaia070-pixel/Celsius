"""Opt-in synthetic replay of chat termination metadata; no model or transport calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.chat_service import ChatCoordinator
from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from core.operation_control import OperationTimeoutError, check_control
from core.settings import Settings
from core.turn_metrics import current_metrics
from core.web_api.events import EventHub

SCENARIOS = ("complete", "timeout", "failure", "cancel_running", "cancel_queued")
SOURCES = ("web", "whatsapp", "desktop")


class RecordingHub(EventHub):
    def __init__(self):
        super().__init__()
        self.recorded = []
        self.record_lock = threading.Lock()

    def publish(self, event_type, payload=None, **kwargs):
        event = super().publish(event_type, payload, **kwargs)
        with self.record_lock:
            self.recorded.append((event_type, (payload or {}).get("job_id")))
        return event

    def terminal_count(self, job_id):
        with self.record_lock:
            return sum(
                item_id == job_id and kind in {"chat.completed", "chat.failed", "chat.cancelled"}
                for kind, item_id in self.recorded
            )


def replay_case(root: Path, source: str, scenario: str) -> dict:
    settings = Settings(
        _env_file=None,
        base_dir=root,
        data_dir=root / "data",
        resources_dir=root / "resources",
        logs_dir=root / "logs",
        inventory_file=root / "stock.json",
        memorias_file=root / "memory.json",
    )
    settings.agent.explicit_module_access = False
    settings.features.memory = False
    settings.features.rag = False
    settings.decision.enabled = False
    entered, release = threading.Event(), threading.Event()
    hub = RecordingHub()

    def respond(prompt, *, fn_chunk, should_cancel, **kwargs):
        entered.set()
        if scenario == "cancel_queued":
            if not release.wait(5):
                raise RuntimeError("Synthetic queue blocker was not released")
        elif scenario == "cancel_running":
            fn_chunk("Trecho fictício antes da parada.")
            while not should_cancel():
                if release.wait(0.005):
                    break
            check_control(should_cancel)
        elif scenario in {"timeout", "failure"}:
            fn_chunk("Trecho fictício antes da falha.")
            if scenario == "timeout":
                raise OperationTimeoutError("Tempo esgotado na operação fictícia.")
            raise RuntimeError("Falha interna fictícia.")
        metrics = current_metrics()
        if metrics is not None:
            metrics.response_state = "complete"
        return "Resposta fictícia concluída."

    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=hub,
        responder=respond,
        ensure_model_ready=lambda _status: None,
    )
    try:
        started = time.perf_counter()
        initial = coordinator.submit(message="Explique um conceito sintético.", source=source)
        if not entered.wait(5):
            raise RuntimeError("Replay worker did not start")
        target = initial
        if scenario == "cancel_queued":
            target = coordinator.submit(message="Explique outro conceito sintético.", source=source)
        cancel_ack_ms = None
        if scenario.startswith("cancel_"):
            cancelling = time.perf_counter()
            coordinator.cancel(target["id"])
            cancel_ack_ms = (time.perf_counter() - cancelling) * 1000
            release.set()
        future = coordinator._jobs[target["id"]].future
        if future is not None and not future.cancelled():
            future.result(timeout=5)
        if scenario == "cancel_queued":
            coordinator._jobs[initial["id"]].future.result(timeout=5)
        final = coordinator.get_job(target["id"])
        messages = coordinator.get_conversation(target["conversation_id"])["messages"]
        saved = next(item for item in reversed(messages) if item["role"] == "assistant")
        metadata = saved.get("metadata", {})
        terminal_events = hub.terminal_count(target["id"])
        before_cancel_again = len(messages)
        coordinator.cancel(target["id"])
        after_cancel_again = coordinator.get_conversation(target["conversation_id"])["messages"]
        status = (
            "completed"
            if scenario == "complete"
            else "cancelled"
            if scenario.startswith("cancel_")
            else "failed"
        )
        response_state = (
            "complete"
            if scenario == "complete"
            else "cancelled"
            if status == "cancelled"
            else "incomplete"
            if scenario == "timeout"
            else "error"
        )
        history_timings = metadata.get("timings") or {}
        checks = {
            "terminal_status": final["status"] == status,
            "source_persisted": metadata.get("source") == source,
            "incomplete_persisted": bool(metadata.get("incomplete")) == (status != "completed"),
            "response_state": final["timings"]["response_state"] == response_state,
            "history_response_state": history_timings.get("response_state") == response_state,
            "history_timing_present": isinstance(history_timings.get("total_ms"), (int, float)),
            "one_terminal_event": terminal_events == 1,
            "repeat_cancel_idempotent": len(after_cancel_again) == before_cancel_again
            and hub.terminal_count(target["id"]) == terminal_events,
        }
        return {
            "source": source,
            "scenario": scenario,
            "job_status": final["status"],
            "expected_status": status,
            "response_state": final["timings"]["response_state"],
            "expected_response_state": response_state,
            "persisted_source": metadata.get("source"),
            "checks": checks,
            "contract_pass": all(checks.values()),
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
            "cancel_ack_ms": round(cancel_ack_ms, 3) if cancel_ack_ms is not None else None,
        }
    finally:
        release.set()
        coordinator.shutdown()
        coordinator._executor.shutdown(wait=True)
        coordinator._read_executor.shutdown(wait=True)


def run(output_dir: Path) -> dict:
    output_dir = output_dir.resolve()
    if not any(output_dir.is_relative_to(ROOT / folder) for folder in ("output", ".tmp")):
        raise ValueError("Use uma pasta nova em output/ ou .tmp/ para os dados fictícios.")
    output_dir.mkdir(parents=True, exist_ok=False)
    cases = [
        replay_case(output_dir / "fixtures" / source / scenario, source, scenario)
        for source in SOURCES
        for scenario in SCENARIOS
    ]
    report = {
        "synthetic_only": True,
        "responder_simulated": True,
        "real_coordinator_and_storage": True,
        "model_loaded": False,
        "network_or_external_transport": False,
        "not_a_model_or_ui_performance_benchmark": True,
        "chat_service_sha256": hashlib.sha256(
            (ROOT / "core/chat_service.py").read_bytes()
        ).hexdigest(),
        "case_count": len(cases),
        "contract_pass_count": sum(row["contract_pass"] for row in cases),
        "checks_pass_count": {
            key: sum(row["checks"][key] for row in cases) for key in cases[0]["checks"]
        },
        "cases": cases,
    }
    atomic_write_json(
        validate_managed_path(output_dir / "terminal_states.json", data_root=output_dir), report
    )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.run:
        parser.error("O replay requer --run e usa somente fixtures sintéticas.")
    report = run(args.output_dir)
    print(
        json.dumps(
            {
                key: report[key]
                for key in ("case_count", "contract_pass_count", "checks_pass_count")
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
