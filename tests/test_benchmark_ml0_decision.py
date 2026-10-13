"""Contrato de medição: isolamento, privacidade e ausência de falsa evidência."""

import json
import os
import socket
import sys
from types import SimpleNamespace

import pytest

from scripts import benchmark_ml0_decision as bench


def test_isolation_does_not_inherit_customer_flags_or_stores(tmp_path, monkeypatch):
    from core.settings import get_settings

    previous = get_settings()
    monkeypatch.setenv("CELSIUS_FEATURES__CONVERSATIONS", "false")
    monkeypatch.setenv("CELSIUS_FEATURE_CONVERSATIONS", "false")
    monkeypatch.setenv("CELSIUS_INVENTORY_FILE", str(tmp_path / "private.json"))
    with bench.isolated_settings(tmp_path / "sandbox") as cfg:
        assert get_settings() is cfg
        assert cfg.inventory_file == tmp_path / "sandbox" / "inventory.json"
        assert cfg.features.conversations is True
        assert cfg.agent.explicit_module_access is True
        assert not cfg.telemetry.enabled and not cfg.decision.enabled
        assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert get_settings() is previous
    assert os.environ["CELSIUS_FEATURES__CONVERSATIONS"] == "false"


def test_network_guard_blocks_both_connection_paths():
    original = socket.socket.connect
    with bench.block_network(), socket.socket() as sock:
        with pytest.raises(RuntimeError, match="network_disabled_ml0"):
            sock.connect(("127.0.0.1", 9))
        with pytest.raises(RuntimeError, match="network_disabled_ml0"):
            sock.connect_ex(("127.0.0.1", 9))
    assert socket.socket.connect is original


def test_fast_routes_do_not_touch_heavy_paths(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Não deve carregar recursos para identidade/capacidades")

    monkeypatch.setattr("core.embeddings.create_sentence_transformer", forbidden)
    monkeypatch.setattr("core.embeddings.try_get_sentence_transformer", forbidden)
    monkeypatch.setattr("core.agent_modes.resolve_mode", forbidden)
    monkeypatch.setattr("ai.tools.executar_ferramenta", forbidden)
    report = bench.measure_fast_routes(repetitions=2)
    assert report["samples"] == report["correct_routes"] == 8


def test_selection_report_never_contains_prompt_text():
    from evals.cases import CASES

    report = bench.measure_selection(lambda prompt: [], lambda *args: "assistente")
    serialized = json.dumps(report, ensure_ascii=False)
    assert report["all_turns"]["samples"] == len(CASES)
    assert all(case.prompt not in serialized for case in CASES)
    assert report["metrics"]["tool_recall"] == 0


def test_missing_encoder_is_not_reported_as_semantic_success(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "measure_selection", lambda *args, **kwargs: {})
    monkeypatch.setattr(bench, "measure_fast_routes", lambda: {})

    def missing(*args):
        raise OSError("private path and private account")

    monkeypatch.setattr("core.embeddings.create_sentence_transformer", missing)
    report = bench.run(tmp_path)
    assert report["status"] == "unavailable_real_encoder"
    assert report["encoder_error_type"] == "OSError"
    assert "current" not in report and "private" not in json.dumps(report)


def test_cli_is_opt_in_and_protects_previous_reports(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Ensaio não autorizado")

    monkeypatch.setattr(bench, "run", forbidden)
    assert bench.main([]) == 0
    monkeypatch.setattr(bench, "ROOT", tmp_path)
    area = tmp_path / ".tmp/ml0-decision"
    area.mkdir(parents=True)
    target = area / "report.json"
    target.write_text("previous", encoding="utf-8")
    with pytest.raises(FileExistsError):
        bench.main(["--run"])
    assert target.read_text(encoding="utf-8") == "previous"
    with pytest.raises(PermissionError):
        bench.main(["--run", "--output", "../outside.json"])
    with pytest.raises(PermissionError):
        bench.main(["--run", "--output", ".tmp/ml0-decision/new.json", "--catalog-cache", "data"])


def test_cancellation_and_timeout_are_not_semantic_fallbacks(tmp_path, monkeypatch):
    from core.operation_control import OperationCancelled, OperationTimeoutError, bind_control

    with bind_control(lambda: True), pytest.raises(OperationCancelled):
        bench.measure_selection(lambda _: [], lambda *args: "assistente")
    monkeypatch.setattr(bench, "measure_selection", lambda *args, **kwargs: {})
    monkeypatch.setattr(bench, "measure_fast_routes", lambda: {})

    def timeout(*args):
        raise OperationTimeoutError("tempo excedido")

    monkeypatch.setattr("core.embeddings.create_sentence_transformer", timeout)
    with pytest.raises(OperationTimeoutError):
        bench.run(tmp_path)


def test_real_measurement_contract_separates_static_and_query_without_text(tmp_path, monkeypatch):
    class Encoder:
        device = "cpu"

        def encode(self, texts, **kwargs):
            return [[1.0] for _ in texts]

    encoder = Encoder()
    monkeypatch.setattr("core.embeddings.create_sentence_transformer", lambda _: encoder)
    monkeypatch.setattr(bench, "measure_fast_routes", lambda: {})
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(get_num_threads=lambda: 4))

    def select(*args, **kwargs):
        if kwargs.get("repetitions"):
            encoder.encode(["private description"])
            encoder.encode(["private query"], prompt="private instruction")
        return {}

    monkeypatch.setattr(bench, "measure_selection", select)
    report = bench.run(tmp_path)
    assert report["status"] == "measured"
    assert report["static_encoding"]["samples"] == 1
    assert report["query_encoding"]["samples"] == 1
    assert report["source_sha256"] and report["memory"]["rss_end_bytes"] > 0
    assert "private" not in json.dumps(report)
