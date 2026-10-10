"""Medições isoladas e offline; relatórios têm tempos e checagens, nunca conversas."""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import socket
import statistics
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def forbidden(*args, **kwargs):
    raise AssertionError("Unexpected private source, inference or network access")


def distribution(samples):
    ordered = sorted(samples)
    return {
        "samples": len(samples),
        "median_ms": round(statistics.median(samples), 3),
        "p95_ms": round(ordered[max(0, (95 * len(ordered) + 99) // 100 - 1)], 3),
        "max_ms": round(max(samples), 3),
    }


def completed(chat, job, *, seconds=130):
    deadline = time.monotonic() + seconds
    while job["status"] not in {"completed", "failed", "cancelled"}:
        if time.monotonic() >= deadline:
            chat.cancel(job["id"])
            raise TimeoutError("Synthetic benchmark exceeded its deadline")
        time.sleep(0.01)
        job = chat.get_job(job["id"])
    future = chat._jobs[job["id"]].future
    if future:
        future.result(timeout=5)
    return chat.get_job(job["id"])


def coordinator(settings, **kwargs):
    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.web_api.events import EventHub

    return ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        conversation_manager=ConversationManager(settings.data_dir / "conversations"),
        **kwargs,
    )


def measure_local(settings, samples):
    import ai.react as react

    chat = coordinator(settings, ensure_model_ready=forbidden)
    fast = {
        "identity": "quem é voce?",
        "capabilities": "olá me diga as suas capacidades",
        "legacy_capabilities": "TAREFA: olá me diga as suas capacidades",
        "denial_inventory": "Olá, consulte meu estoque",
    }
    result = {}
    try:
        with patch.object(react, "get_multi_model_manager", forbidden):
            settings.agent.explicit_module_access = False
            try:
                legacy = {}
                for case, message in fast.items():
                    if case.startswith("denial_"):
                        continue
                    durations = []
                    for _ in range(samples):
                        started = time.perf_counter()
                        job = completed(chat, chat.submit(message=message, work_mode=True))
                        durations.append((time.perf_counter() - started) * 1000)
                        assert job["status"] == "completed" and job["response"]
                        assert job["timings"]["model_state"] == "not_used"
                        assert chat._jobs[job["id"]].future is None
                    legacy[case] = {**distribution(durations), "last_timings": job["timings"]}
                result["policy_off_same_code"] = legacy
            finally:
                settings.agent.explicit_module_access = True
            for case, message in fast.items():
                durations = []
                for _ in range(samples):
                    started = time.perf_counter()
                    job = completed(chat, chat.submit(message=message, work_mode=True))
                    durations.append((time.perf_counter() - started) * 1000)
                    assert job["status"] == "completed" and job["response"]
                    assert chat._jobs[job["id"]].future is None
                    assert job["timings"]["model_state"] == "not_used"
                result[case] = {**distribution(durations), "last_timings": job["timings"]}
            for fmt in ("PDF", "DOCX"):
                durations = []
                for _ in range(3):
                    started = time.perf_counter()
                    job = completed(
                        chat,
                        chat.submit(
                            message=f"acesse ESTOQUE e gere um relatório de estoque em {fmt}",
                            agent_mode="estoque",
                            work_mode=True,
                        ),
                    )
                    assert job["status"] == "completed" and len(job["attachments"]) == 1
                    assert job["access_modules"] == ["inventory"]
                    output = chat.outputs.get(job["attachments"][0]["id"])
                    if fmt == "PDF":
                        from pypdf import PdfReader

                        content = "\n".join(
                            page.extract_text() for page in PdfReader(output.path).pages
                        )
                    else:
                        from docx import Document

                        content = "\n".join(p.text for p in Document(output.path).paragraphs)
                    assert "Item de teste: 7 unidades" in content
                    durations.append((time.perf_counter() - started) * 1000)
                result["inventory_" + fmt.lower()] = {
                    **distribution(durations),
                    "last_timings": job["timings"],
                    "verified_file": True,
                    "scope": "real coordinator/tools/persistence; includes file verification; no model",
                }
            filtered = {
                "stock_strict": (
                    "Acesse estoque e liste itens abaixo do mínimo",
                    ["inventory"],
                    "Abaixo do mínimo",
                ),
                "customers_text": (
                    'Acesse clientes e busque clientes por "Marília"',
                    ["customers"],
                    "Cliente Marília",
                ),
                "suppliers_text": (
                    'Acesse fornecedores e liste fornecedores contendo "Aço"',
                    ["suppliers"],
                    "Fornecedor Aço",
                ),
                "customers_status": (
                    'Acesse clientes e liste clientes com status "Ativo"',
                    ["customers"],
                    "Cliente Marília",
                ),
                "suppliers_status": (
                    'Acesse fornecedores e liste fornecedores status "Ativo"',
                    ["suppliers"],
                    "Fornecedor Aço",
                ),
                "customers_page_two": (
                    "Acesse clientes e liste clientes na página 2",
                    ["customers"],
                    "Nenhum cliente encontrado nesta página",
                ),
                "agenda_today": (
                    "Acesse agenda e quais compromissos eu tenho hoje?",
                    ["agenda"],
                    "Compromisso de hoje",
                ),
                "agenda_tomorrow": (
                    "Acesse agenda e mostre os compromissos amanhã",
                    ["agenda"],
                    "Compromisso de amanhã",
                ),
            }
            for name, (message, modules, expected) in filtered.items():
                durations = []
                for _ in range(samples):
                    started = time.perf_counter()
                    job = completed(chat, chat.submit(message=message, work_mode=True))
                    durations.append((time.perf_counter() - started) * 1000)
                    assert job["status"] == "completed" and expected in job["response"]
                    assert job["timings"]["model_state"] == "not_used"
                    assert job["access_modules"] == modules
                    if name == "stock_strict":
                        assert "Exatamente no mínimo" not in job["response"]
                    if name == "agenda_today":
                        assert "Compromisso de amanhã" not in job["response"]
                    if name == "agenda_tomorrow":
                        assert "Compromisso de hoje" not in job["response"]
                result[name] = {
                    **distribution(durations),
                    "last_timings": job["timings"],
                    "scope": "real coordinator/local services/persistence; no model or live transport",
                }
        result["attached_form"] = measure_form(settings, chat)
    finally:
        chat.shutdown()
    return result


def measure_form(settings, chat):
    from docx import Document

    from ai.tools import executar_ferramenta
    from core.chat_outputs import collect_outputs
    from core.file_security import validate_managed_path
    from core.module_access_context import bind_agent_mode, bind_module_access, preflight_access

    source = validate_managed_path(
        settings.data_dir / "synthetic-form.docx", data_root=settings.data_dir
    )
    document = Document()
    document.add_paragraph("Aluno: {{aluno}}")
    document.save(source)
    original = source.read_bytes()
    attachment = chat.attachments.save(source.name, source.read_bytes())
    decision = preflight_access(
        "Preencha o modelo anexado",
        settings=settings,
        scope="synthetic-form",
        attached_paths=(str(attachment.path),),
    )
    durations = []
    for _ in range(3):
        started = time.perf_counter()
        with (
            bind_module_access(decision),
            bind_agent_mode("documentos"),
            collect_outputs(chat.outputs) as outputs,
        ):
            result = executar_ferramenta(
                "preencher_documento",
                {
                    "caminho_modelo": str(attachment.path),
                    "campos": {"aluno": "Aluno de teste"},
                },
            )
        assert result.ok and len(outputs) == 1
        output = chat.outputs.get(outputs[0]["id"])
        assert "Aluno de teste" in "\n".join(p.text for p in Document(output.path).paragraphs)
        assert source.read_bytes() == original
        durations.append((time.perf_counter() - started) * 1000)
    return {
        **distribution(durations),
        "verified_file": True,
        "original_preserved": True,
        "scope": "real attached-form tool/validation/registration; supplied fields; no LLM planning",
    }


def measure_native(settings, save, report):
    import psutil

    from core.llama_cpp import get_llama_manager
    from core.model_router import model_start_kwargs
    from core.operation_control import OperationCancelled, bind_control
    from core.turn_metrics import TurnMetrics, bind_metrics

    manager = get_llama_manager()
    params = model_start_kwargs(settings.llm_model)
    params.update(
        n_batch=settings.model.n_batch,
        n_threads=settings.model.n_threads,
        use_mmap=settings.model.use_mmap,
        use_mlock=settings.model.use_mlock,
    )
    result = {
        "model_id": settings.llm_model,
        "parameters": params,
        "warm_up_on_load": settings.model.warm_up_on_load,
        "scope": "configured real GGUF; offline; router held to same model; no tools/RAG/memory",
    }
    report["native"] = result
    process = psutil.Process()
    metrics = TurnMetrics()
    print("Loading configured GGUF in the isolated process...", flush=True)
    try:
        with bind_metrics(metrics), bind_control(None, time.monotonic() + 180):
            assert manager.start(model_id=settings.llm_model, verbose=True, **params)
        metrics.finish()
        result["load"] = metrics.public_dict()
        result["runtime"] = manager.runtime_info()
        save()
        for case, question in (
            ("first_after_load", "Quanto é 2 + 2? Responda apenas o número."),
            ("warm_arithmetic", "Quanto é 2 + 2? Responda apenas o número."),
            ("warm_general", "Explique em duas frases por que o céu é azul."),
        ):
            metrics = TurnMetrics(model_state="warm")
            chunks = []
            reason = None
            cpu_before = sum(process.cpu_times()[:2])
            with bind_metrics(metrics), bind_control(None, time.monotonic() + 120):
                stream = manager.create_chat_completion(
                    messages=[
                        {
                            "role": "system",
                            "content": "Responda em português, brevemente. /no_think",
                        },
                        {"role": "user", "content": question},
                    ],
                    temperature=0.1,
                    max_tokens=min(settings.num_predict, settings.agent.chat_max_tokens),
                    stream=True,
                )
                try:
                    for chunk in stream:
                        delta = chunk["choices"][0]
                        reason = delta.get("finish_reason") or reason
                        text = delta.get("delta", {}).get("content", "")
                        if text:
                            metrics.first_visible_token()
                            chunks.append(text)
                finally:
                    stream.close()
            metrics.finish()
            cpu_seconds = sum(process.cpu_times()[:2]) - cpu_before
            text = "".join(chunks)
            result[case] = {
                "timings": metrics.public_dict(),
                "characters": len(text),
                "answer_is_four": text.strip().strip(".* ") == "4"
                if "arithmetic" in case or case == "first_after_load"
                else None,
                "finish_reason": reason,
                "truncated": reason == "length",
                "contains_reasoning_marker": "<think>" in text,
                "cpu_machine_percent_mean": round(
                    cpu_seconds / (metrics.total_ms / 1000) / (os.cpu_count() or 1) * 100, 2
                ),
                "process_rss_mb_after": round(process.memory_info().rss / 1024**2, 1),
            }
            save()
            print(case + " complete", flush=True)
        result["common_pipeline"] = measure_common(settings, manager)
        save()
        cancelled = threading.Event()
        interrupted = False
        requested_at = None
        stream = manager.create_chat_completion(
            messages=[{"role": "user", "content": "Conte de um a cem."}],
            stream=True,
            max_tokens=160,
            should_cancel=cancelled.is_set,
            deadline=time.monotonic() + 120,
        )
        try:
            for chunk in stream:
                if chunk["choices"][0].get("delta", {}).get("content"):
                    requested_at = time.perf_counter()
                    cancelled.set()
        except OperationCancelled:
            interrupted = True
        finally:
            stream.close()
        result["cancellation"] = {
            "observed": interrupted,
            "lock_released": not manager.is_inference_busy(),
            "after_request_ms": (time.perf_counter() - requested_at) * 1000
            if requested_at
            else None,
            "scope": "cancel after first native chunk; excludes loading/prefill before first chunk",
        }
        save()
    finally:
        manager.stop()


def measure_common(settings, manager):
    import ai.react as react

    class FixedModel:
        def route_and_invoke(self, *args, **kwargs):
            return settings.llm_model, manager

        def get_current_complexity(self):
            return "simple"

        def get_last_decision(self):
            return None

    chat = coordinator(settings)
    try:
        with patch.object(react, "get_multi_model_manager", return_value=FixedModel()):
            results = {}
            for case, message in (
                ("arithmetic", "Quanto é 2 + 2? Responda somente com o resultado."),
                ("general", "Explique em duas frases por que o céu é azul."),
            ):
                durations = []
                turns = []
                for _ in range(3):
                    started = time.perf_counter()
                    job = completed(chat, chat.submit(message=message, work_mode=True))
                    durations.append((time.perf_counter() - started) * 1000)
                    turns.append(
                        {
                            "status": job["status"],
                            "intent": job["intent"],
                            "timings": job["timings"],
                            "characters": len(job["response"]),
                            "answer_is_four": job["response"].strip().strip(".* ") == "4"
                            if case == "arithmetic"
                            else None,
                            "nonempty": bool(job["response"].strip()),
                            "agents": job["work_agents"],
                            "contains_tool_syntax": "<tool_call>" in job["response"],
                            "sentence_count": len(
                                re.split(r"(?<=[.!?])\s+", job["response"].strip())
                            )
                            if case == "general"
                            else None,
                            "two_sentences": len(
                                re.split(r"(?<=[.!?])\s+", job["response"].strip())
                            )
                            == 2
                            if case == "general"
                            else None,
                        }
                    )
                results[case] = {**distribution(durations), "turns": turns}
            results["scope"] = (
                "real common responder/ReAct/persistence; fixed configured model; no private context"
            )
            return results
    finally:
        chat.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--samples", type=int, default=15)
    parser.add_argument("--output", default="docs/module-access-measurements.json")
    args = parser.parse_args()
    if not 1 <= args.samples <= 100:
        parser.error("samples must be between 1 and 100")
    preferences = Path(
        os.environ.get("CELSIUS_PREFERENCES_FILE", ROOT / "data/celsius_settings.json")
    )
    scratch_root = ROOT / "data/latency_benchmarks"
    scratch_root.mkdir(parents=True, exist_ok=True)
    with (
        tempfile.TemporaryDirectory(prefix="stage7-", dir=scratch_root) as directory,
        ExitStack() as stack,
    ):
        scratch = Path(directory)
        stack.enter_context(
            patch.dict(
                os.environ,
                {
                    "CELSIUS_DATA_DIR": str(scratch),
                    "CELSIUS_INVENTORY_FILE": str(scratch / "inventory.json"),
                    "CELSIUS_MEMORIAS_FILE": str(scratch / "memory.json"),
                    "CELSIUS_CHATS_FILE": str(scratch / "chats.json"),
                    "CELSIUS_PREFERENCES_FILE": str(scratch / "preferences.json"),
                    "CELSIUS_CUSTOMER_PROFILE_FILE": str(scratch / "profile.json"),
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                    "CELSIUS_DECISION_ENABLED": "false",
                    "CELSIUS_TELEMETRY_ENABLED": "false",
                },
            )
        )
        from core.file_security import set_allowed_roots, validate_path
        from core.json_persistence import atomic_write_json, read_json
        from core.settings import get_settings

        settings = get_settings()
        if preferences.exists():
            model = read_json(validate_path(preferences), {}).get("model", {})
            settings.model.apply_storage(model)
        output = validate_path(ROOT / args.output, allow_create=True)
        set_allowed_roots([scratch, settings.resources_dir])
        settings.security.allowed_file_roots = [str(scratch)]
        settings.agent.explicit_module_access = True
        settings.modules.set_enabled(
            ["chat", "settings", "inventory", "knowledge", "reports", "customers", "suppliers"]
        )
        settings.memory.auto_extract_facts = False
        settings.decision.enabled = False
        settings.telemetry.enabled = False
        logging.disable(logging.CRITICAL)
        import ai.rag as rag
        import ai.tool_retrieval as retrieval
        import core.memory as memory
        from core.inventory import get_inventory_service

        get_inventory_service().adicionar_item("Item de teste", "Teste", 7, 2, 20)
        get_inventory_service().adicionar_item("Abaixo do mínimo", "Teste", 1, 2, 20)
        get_inventory_service().adicionar_item("Exatamente no mínimo", "Teste", 2, 2, 20)
        from core.relationships import get_relationship_service

        relationships = get_relationship_service()
        relationships.save_customer({"nome": "Cliente Marília"})
        relationships.save_supplier({"nome": "Fornecedor Aço"})
        for offset, title in ((0, "Compromisso de hoje"), (1, "Compromisso de amanhã")):
            day = date.today() + timedelta(days=offset)
            relationships.record_service.save_record(
                "agenda",
                title,
                {"data_hora": f"{day.isoformat()} 15:00", "status": "Agendado"},
            )
        stack.enter_context(patch.object(memory, "get_memory_service", forbidden))
        stack.enter_context(patch.object(rag, "get_rag_service", forbidden))
        stack.enter_context(patch.object(retrieval, "score_tools", forbidden))
        stack.enter_context(patch.object(socket.socket, "connect", forbidden))
        stack.enter_context(patch.object(socket, "create_connection", forbidden))
        report = {
            "schema_version": 1,
            "date": date.today().isoformat(),
            "scope": "isolated synthetic data; real dependencies; no live transport; no global changes",
            "local": measure_local(settings, args.samples),
        }

        def save():
            atomic_write_json(output, report)

        save()
        print("Local measurements complete", flush=True)
        if args.model:
            try:
                measure_native(settings, save, report)
            except BaseException as exc:
                report["native_failure"] = type(exc).__name__
                save()
                raise
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
