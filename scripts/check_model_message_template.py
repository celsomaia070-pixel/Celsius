"""Verifica o template de chat do GGUF instalado sem carregar tensores nem inferir."""

from __future__ import annotations

import json
import re
import sqlite3
import struct
import threading
from contextlib import closing


def run(task_id: str = "") -> dict:
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter

    from core.file_security import validate_path
    from core.llama_cpp import LlamaManager
    from core.model_messages import normalize_model_messages, template_requires_argument_mapping
    from core.settings import get_settings

    settings = get_settings()
    path = validate_path(settings.get_model_path(settings.llm_model))
    sizes = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
    with path.open("rb") as model:

        def integer(fmt: str) -> int:
            return struct.unpack("<" + fmt, model.read(struct.calcsize(fmt)))[0]

        def string() -> str:
            length = integer("Q")
            if length > 32 * 1024 * 1024:
                raise ValueError("Unexpected GGUF metadata string size")
            return model.read(length).decode("utf-8")

        def skip(kind: int) -> None:
            if kind in sizes:
                model.seek(sizes[kind], 1)
            elif kind == 8:
                model.seek(integer("Q"), 1)
            elif kind == 9:
                subtype, count = integer("I"), integer("Q")
                if subtype in sizes:
                    model.seek(sizes[subtype] * count, 1)
                else:
                    for _ in range(count):
                        skip(subtype)
            else:
                raise ValueError("Unknown GGUF metadata type")

        if model.read(4) != b"GGUF" or integer("I") not in {2, 3}:
            raise ValueError("Unsupported GGUF header")
        integer("Q")
        count = integer("Q")
        template = ""
        for _ in range(count):
            name, kind = string(), integer("I")
            if name == "tokenizer.chat_template" and kind == 8:
                template = string()
                break
            skip(kind)
    if not template:
        raise ValueError("No chat template stored in the installed GGUF")

    formatter = Jinja2ChatFormatter(template=template, eos_token="", bos_token="")
    cases = {
        "working_memory": [
            {"role": "system", "content": "Regras"},
            {"role": "system", "content": "Memória de trabalho"},
            {"role": "user", "content": "Liste documentos"},
        ],
        "late_context": [
            {"role": "system", "content": "Regras"},
            {"role": "user", "content": "Liste documentos"},
            {"role": "system", "content": "Contexto tardio"},
        ],
    }
    results = {}
    for name, arguments in (
        ("tool_history_empty_arguments", "{}"),
        ("tool_history_parameters", '{"caminho":"documento.pdf","linhas":500}'),
    ):
        cases[name] = [
            {"role": "system", "content": "Regras"},
            {"role": "user", "content": "Consulte documentos"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": name,
                        "type": "function",
                        "function": {
                            "name": "listar_documentos_rag" if arguments == "{}" else "ler_arquivo",
                            "arguments": arguments,
                        },
                    }
                ],
            },
            {"role": "tool", "tool_call_id": name, "content": "Resultado local"},
        ]
    if task_id:
        if not re.fullmatch(r"[a-f0-9]{12}", task_id):
            raise ValueError("Invalid task ID")
        database = validate_path(settings.data_dir / "agent_tasks.db")
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as connection:
            row = connection.execute(
                "SELECT checkpoint FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Task not found")
            cases["saved_task_history"] = json.loads(row[0])["messages"]

    class TemplateBackend:
        metadata = {"tokenizer.chat_template": template}
        chat_format = "chat_template.default"
        chat_handler = None

        def create_chat_completion(self, **kwargs):
            rendered = formatter(messages=kwargs["messages"], tools=kwargs.get("tools"))
            return {"rendered": bool(rendered.prompt)}

    manager = LlamaManager.__new__(LlamaManager)
    manager._llm = TemplateBackend()
    manager._current_model_id = settings.llm_model
    manager._inference_lock = threading.Lock()
    for name, messages in cases.items():
        before = None
        try:
            formatter(messages=messages)
        except (ValueError, TypeError) as exc:
            before = str(exc)
        response = formatter(
            messages=normalize_model_messages(
                messages, tool_arguments_as_mapping=template_requires_argument_mapping(template)
            )
        )
        results[name] = {
            "original_error": before,
            "normalized_template_rendered": bool(response.prompt),
            "native_adapter_template_rendered": manager.create_chat_completion(messages=messages)[
                "rendered"
            ],
        }
    return {
        "model_id": settings.llm_model,
        "installed_gguf_template": True,
        "cases": results,
        "scope": "real installed GGUF template, formatter and Celsius adapter; rendering-only backend; no tensor load or inference",
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", default="")
    options = parser.parse_args()
    print(json.dumps(run(options.task_id), ensure_ascii=False, indent=2))
