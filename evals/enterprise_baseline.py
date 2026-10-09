"""Inventário e execução isolada da referência empresarial, sem importar modelos."""

from __future__ import annotations

import ast
import hashlib
import importlib.metadata
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

QUICK_TESTS = (
    "tests/test_enterprise_baseline.py",
    "tests/test_inventory_persistence.py",
    "tests/test_enterprise_persistence.py",
    "tests/test_resource_access.py",
    "tests/test_enterprise_migration.py",
    "tests/test_transaction_audit.py",
    "tests/test_memory.py",
    "tests/test_users.py",
    "tests/test_conversation_history.py",
    "tests/test_web_api.py",
    "tests/test_whatsapp.py",
    "tests/test_documents.py",
    "tests/test_module_access_resume.py",
    "tests/test_module_access_ingress.py",
    "tests/test_proactive_notifications.py",
    "tests/test_admin_dashboard.py",
    "tests/test_mobile_bridge.py",
    "tests/test_mobile_access.py",
    "tests/test_suppliers.py",
    "tests/test_business_records.py",
    "tests/test_conversations.py",
    "tests/test_relationships.py",
    "tests/test_sqlite_store.py",
    "tests/test_turn_routing.py",
    "tests/test_module_access.py",
    "tests/test_module_tool_access.py",
    "tests/test_module_consultation_consent.py",
    "tests/test_agenda_chat.py",
    "tests/test_chat_service.py",
    "tests/test_capabilities_report.py",
    "tests/test_direct_browser.py",
    "tests/test_offline.py",
    "tests/test_whatsapp_module_access.py",
    "tests/test_agent_tasks.py",
    "tests/test_golden_set.py",
)
SOURCE_FILES = (
    "core/modules.py",
    "core/agent_modes.py",
    "core/module_tool_access.py",
    "ai/tools.py",
    "core/chat_service.py",
    "core/inventory.py",
    "core/sqlite_store.py",
    "core/suppliers.py",
    "core/business_records.py",
    "core/conversations.py",
    "core/json_persistence.py",
    "core/legacy_storage.py",
    "core/resource_access.py",
    "core/enterprise_migration.py",
    "core/enterprise_preflight.py",
    "core/audit_log.py",
    "core/store_audit.py",
    "core/transaction_audit.py",
    "core/memory.py",
    "scripts/enterprise_audit.py",
    "tests/test_transaction_audit.py",
    "scripts/enterprise_migration.py",
    "tests/test_enterprise_migration.py",
    "core/users.py",
    "core/conversation_history.py",
    "core/chat_attachments.py",
    "core/chat_outputs.py",
    "core/agent_tasks.py",
    "core/agent_schedule.py",
    "core/documents.py",
    "core/web_api/events.py",
    "core/web_api/agents.py",
    "core/web_api/auth_users.py",
    "core/whatsapp.py",
    "core/proactive_notifications.py",
    "core/web_api/notifications_api.py",
    "core/web_api/mobile_bridge.py",
    "ai/multi_agent.py",
    "core/app_context.py",
    "core/web_api/app.py",
    "core/model_router.py",
    "core/llama_cpp.py",
    "scripts/benchmark_agent_latency.py",
    "scripts/benchmark_module_access.py",
    "evals/enterprise_baseline.py",
    "tests/test_golden_set.py",
    "pyproject.toml",
)
PACKAGE_NAMES = (
    "llama-cpp-python",
    "PySide6",
    "pydantic",
    "numpy",
    "sentence-transformers",
    "pytest",
    "pytest-asyncio",
    "python-docx",
    "pypdf",
    "reportlab",
)
SCENARIOS = (
    ("quick_identity", "quick", "no_model"),
    ("quick_capabilities", "quick", "no_model"),
    ("explicit_access_and_denial", "quick", "isolated_contract"),
    ("agenda_read", "quick", "isolated_contract"),
    ("browser_refusal", "quick", "mock_external_effect"),
    ("cancellation_and_task_lifecycle", "quick", "isolated_contract"),
    ("legacy_record_change", "quick", "isolated_contract"),
    ("stock_pdf_docx", "modules", "synthetic_real_files"),
    ("attached_form", "modules", "synthetic_real_files"),
    ("semantic_selection", "real-encoder", "real_embedding_not_llm"),
    ("cold_warm_generation", "model", "real_native_llm"),
    ("common_responder", "model", "real_llm_fixed_routing"),
    ("live_channel_delivery", None, "not_measured"),
    ("cross_user_load", None, "not_measured"),
)


def _path(root: Path, relative: str) -> Path:
    from core.file_security import validate_managed_path

    return validate_managed_path(root / relative, data_root=root)


def _tree(root: Path, relative: str) -> ast.Module:
    return ast.parse(_path(root, relative).read_text(encoding="utf-8-sig"))


def _value(node: ast.AST, names: dict[str, Any]) -> Any:
    if isinstance(node, ast.Name):
        return names[node.id]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _value(node.left, names) + _value(node.right, names)
    return ast.literal_eval(node)


def _constants(tree: ast.Module) -> dict[str, Any]:
    names: dict[str, Any] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            try:
                value = _value(node.value, names)
            except (ValueError, KeyError, TypeError):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names[target.id] = value
    return names


def _calls(tree: ast.Module, class_name: str, names: dict, fields: tuple[str, ...]) -> list:
    result = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != class_name:
            continue
        values = {kw.arg: _value(kw.value, names) for kw in node.keywords if kw.arg in fields}
        result.append(values)
    return result


def inventory(root: Path) -> dict:
    """Lê declarações por AST; cadastro/ferramenta declarada não prova fluxo funcional."""
    modules_tree = _tree(root, "core/modules.py")
    modes_tree = _tree(root, "core/agent_modes.py")
    tools_tree = _tree(root, "ai/tools.py")
    sources = _constants(_tree(root, "core/module_tool_access.py"))["_SOURCE_TOOLS"]
    tools = sorted(call["nome"] for call in _calls(tools_tree, "Ferramenta", {}, ("nome",)))
    modules = _calls(
        modules_tree, "ModuleDefinition", _constants(modules_tree), ("id", "name", "status")
    )
    for module in modules:
        module["source_tools"] = sorted(sources.get(module["id"], ()))
        module["verified_end_to_end"] = None
    return {
        "method": "static_declarations_not_runtime_validation",
        "modules": modules,
        "additional_source_ids": sorted(set(sources) - {m["id"] for m in modules}),
        "derived_or_file_tools": [
            "gerar_relatorio_local",
            "gerar_grafico",
            "gerar_documento_local",
            "processar_arquivo",
            "preencher_documento",
            "preencher_documento_com_fontes",
        ],
        "tools": tools,
        "modes": _calls(modes_tree, "AgentMode", _constants(modes_tree), ("id", "tools")),
        "channels": {
            "desktop": "UI contract only; native window not measured",
            "web": "real coordinator; HTTP transport not measured",
            "mobile": "not measured",
            "whatsapp": "ingress mocks; QR and live delivery not measured",
        },
    }


def source_state(root: Path) -> dict:
    result = {}
    for relative in SOURCE_FILES:
        path = _path(root, relative)
        result[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    git = subprocess.run(
        ["git", "status", "--porcelain", "--", *SOURCE_FILES],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return {
        "sha256": result,
        "scoped_git_status": git.stdout.splitlines(),
        "git_exit": git.returncode,
    }


def environment(settings) -> dict:
    """Lista permitida: não serializar Settings, ambiente ou caminhos privados completos."""
    packages = {}
    for name in PACKAGE_NAMES:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    fields = ("llm_model", "num_ctx", "num_predict", "n_gpu_layers", "n_batch", "n_threads")
    return {
        "python": platform.python_version(),
        "system": platform.system(),
        "architecture": platform.machine(),
        "logical_cpu_count": os.cpu_count(),
        "packages": packages,
        "model_requested": {field: getattr(settings.model, field, None) for field in fields},
        "agent_limits": {
            "chat_max_tokens": settings.agent.chat_max_tokens,
            "task_max_tokens": settings.agent.task_max_tokens,
            "explicit_module_access": settings.agent.explicit_module_access,
        },
        "model_effective_and_gpu_usage": "not_measured_by_inventory",
    }


def hardware_snapshot() -> dict:
    """Detecção do equipamento, separada da confirmação de offload em inferência."""
    from core.hardware import detect_hardware

    try:
        profile = detect_hardware()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        return {"status": "unavailable", "error_type": type(error).__name__}
    return {
        "status": "detected_not_inference_measured",
        "cpu": profile.cpu.brand,
        "physical_cores": profile.cpu.physical_cores,
        "logical_cores": profile.cpu.logical_cores,
        "ram_mb": profile.ram_mb,
        "gpu": profile.gpu.name,
        "reported_vram_mb": profile.gpu.vram_mb,
        "detected_api": profile.gpu.api,
    }


def isolated_env(scratch: Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        {
            "CELSIUS_PREFERENCES_FILE": str(scratch / "preferences.json"),
            "CELSIUS_CUSTOMER_PROFILE_FILE": str(scratch / "profile.json"),
            "CELSIUS_DATA_DIR": str(scratch),
            "CELSIUS_MEMORIAS_FILE": str(scratch / "memory.json"),
            "CELSIUS_INVENTORY_FILE": str(scratch / "inventory.json"),
            "CELSIUS_CHATS_FILE": str(scratch / "chats.json"),
            "CELSIUS_AGENT__EXPLICIT_MODULE_ACCESS": "false",
            "CELSIUS_DECISION_ENABLED": "false",
            "CELSIUS_DECISION__ENABLED": "false",
            "CELSIUS_TELEMETRY_ENABLED": "false",
            "CELSIUS_TELEMETRY__ENABLED": "false",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "PYTHONIOENCODING": "utf-8",
        }
    )
    return env


def junit_summary(path: Path) -> dict:
    """Só conserva contagens e nomes de testes, nunca mensagens, logs ou documentos."""
    from core.file_security import validate_path

    tree = ET.parse(validate_path(path))
    counts = {"passed": 0, "failed": 0, "errors": 0, "skipped": 0}
    failures = []
    for case in tree.iter("testcase"):
        status = "passed"
        for tag, key in (("failure", "failed"), ("error", "errors"), ("skipped", "skipped")):
            if case.find(tag) is not None:
                status = key
                break
        counts[status] += 1
        if status in {"failed", "errors"}:
            # Parâmetros podem conter texto; registrar apenas o nome fixo da função.
            name = case.attrib.get("name", "unknown").split("[", 1)[0]
            failures.append(re.sub(r"[^a-zA-Z0-9_.]", "_", name))
    return {**counts, "failure_tests": sorted(set(failures))}


def _timeout_report(error: subprocess.TimeoutExpired, timeout: int) -> dict:
    output = error.output or b""
    text = output.decode("utf-8", errors="ignore") if isinstance(output, bytes) else output
    files = re.findall(r"tests[\\/](test_[a-zA-Z0-9_]+\.py)", text)
    return {
        "status": "timeout",
        "timeout_seconds": timeout,
        "complete": False,
        "last_test_files": list(dict.fromkeys(files))[-3:],
    }


def run_suite(root: Path, scratch: Path, suite: str, timeout: int) -> dict:
    if suite not in {"quick", "unit", "real-encoder"}:
        raise ValueError("Suíte não reconhecida")
    if suite == "quick":
        files = QUICK_TESTS
    elif suite == "unit":
        files = ("tests",)
    else:
        files = ("tests/test_golden_set.py",)
    marker = (
        "not slow and not integration and not real_model"
        if suite in {"quick", "unit"}
        else "real_model"
    )
    junit = _path(scratch, "pytest-results.xml")
    command = [
        sys.executable,
        "-m",
        "pytest",
        *files,
        "-m",
        marker,
        "-q",
        "--tb=short",
        "--disable-warnings",
        f"--junitxml={junit}",
    ]
    started = time.perf_counter()
    try:
        process = subprocess.run(
            command,
            cwd=root,
            env=isolated_env(scratch),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        return _timeout_report(error, timeout)
    summary = junit_summary(junit) if junit.exists() else {}
    complete = bool(summary) and process.returncode in {0, 1}
    return {
        "status": "passed" if process.returncode == 0 and complete else "failed",
        "exit_code": process.returncode,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "scope": "isolated_contracts_with_mocks"
        if suite in {"quick", "unit"}
        else "real_local_encoder",
        "complete": complete,
        **summary,
    }


def run_measurement(root: Path, scratch: Path, kind: str, samples: int, timeout: int) -> dict:
    scripts = {
        "fast": "scripts/benchmark_agent_latency.py",
        "modules": "scripts/benchmark_module_access.py",
        "model": "scripts/benchmark_agent_latency.py",
    }
    if kind not in scripts:
        raise ValueError("Medição não reconhecida")
    output = _path(scratch, f"{kind}.json")
    command = [
        sys.executable,
        str(_path(root, scripts[kind])),
        "--samples",
        str(samples),
        "--output",
        str(output),
    ]
    if kind == "model":
        command.extend(["--model", "--pipeline"])
    started = time.perf_counter()
    try:
        process = subprocess.run(
            command, cwd=root, capture_output=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as error:
        return _timeout_report(error, timeout)
    from core.json_persistence import read_json

    evidence = read_json(output, {}) if output.exists() else {}
    complete = process.returncode == 0 and bool(evidence)
    return {
        "status": "measured" if complete else "failed",
        "exit_code": process.returncode,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "complete": complete,
        "scope": "synthetic_no_live_channel" if kind != "model" else "native_llm_fixed_routing",
        "evidence": evidence,
    }


def build_report(
    root: Path, settings, *, suite: str, measure: str, samples: int, timeout: int
) -> dict:
    from core.file_security import restrict_private_directory

    storage = _path(root, "data/enterprise_baselines")
    restrict_private_directory(storage)
    report = {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "local_synthetic_baseline_not_enterprise_certification",
        "environment": environment(settings),
        "hardware": hardware_snapshot(),
        "sources": source_state(root),
        "inventory": inventory(root),
        "scenarios": [
            {"id": id_, "runner": runner, "scope": scope} for id_, runner, scope in SCENARIOS
        ],
        "suite": {"status": "not_run"},
        "measurement": {"status": "not_run"},
    }
    with tempfile.TemporaryDirectory(prefix="run-", dir=storage) as directory:
        scratch = Path(directory)
        restrict_private_directory(scratch)
        if suite != "none":
            report["suite"] = run_suite(root, scratch, suite, timeout)
        if measure != "none":
            report["measurement"] = run_measurement(root, scratch, measure, samples, timeout)
    return report
