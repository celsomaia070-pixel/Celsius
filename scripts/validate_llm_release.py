"""Probe a registered release in a disposable native process before activation."""

from __future__ import annotations

import argparse
import base64
import importlib.metadata
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


def save_report(path, value):
    from core.json_persistence import atomic_write_json

    for attempt in range(10):
        try:
            atomic_write_json(path, value)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.1)


def probe(model_id: str, output: Path) -> int:
    import socket

    from PIL import Image, ImageDraw, ImageFont

    import core.settings as registry
    from core.llama_cpp import LlamaManager
    from core.model_releases import get_release, runtime_contract_digest
    from core.model_router import model_start_kwargs
    from core.settings import ModelSettings, Settings

    release = get_release(model_id)
    if release is None:
        raise ValueError("Cadastre uma release versionada antes de validá-la.")
    scratch = output.parent / (output.stem + "-isolated")
    cfg = Settings(
        _env_file=None,
        data_dir=scratch,
        resources_dir=REPO / "resources",
        model=ModelSettings(
            llm_model=model_id,
            enabled_llm_model_ids=[model_id],
            warm_up_on_load=False,
            use_mlock=False,
            n_threads=6,
        ),
    )
    registry._settings = cfg
    result = {
        "model_id": model_id,
        "status": "starting",
        "cases": [],
        "revision": release.revision,
        "model_sha256": release.sha256,
        "projector_sha256": release.mmproj_sha256,
        "backend_version": importlib.metadata.version("llama-cpp-python"),
        "scope": "Offline synthetic smoke test; not an enterprise accuracy certification",
        "runtime_contract_sha256": runtime_contract_digest(),
    }
    save_report(output, result)
    manager = LlamaManager()

    def save_case(name, passed, **details):
        result["cases"].append({"name": name, "passed": bool(passed), **details})
        save_report(output, result)

    def offline(*args, **kwargs):
        raise RuntimeError("Rede indisponível durante a validação local de inferência.")

    socket.socket.connect = offline
    socket.socket.connect_ex = offline
    socket.create_connection = offline
    try:
        started = time.perf_counter()
        manager.start(model_id=model_id, **model_start_kwargs(model_id, settings=cfg))
        result["load_seconds"] = time.perf_counter() - started
        result["runtime"] = manager.runtime_info()
        response = manager.create_chat_completion(
            messages=[{"role": "user", "content": "Responda somente com a palavra CELSIUS_OK."}],
            max_tokens=64,
            temperature=0,
            allow_reasoning=False,
        )
        text = response["choices"][0]["message"].get("content") or ""
        save_case("text", "CELSIUS_OK" in text, response=text)
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "consultar_saldo",
                    "description": "Consulta fictícia de saldo para teste.",
                    "parameters": {
                        "type": "object",
                        "properties": {"produto": {"type": "string"}},
                        "required": ["produto"],
                    },
                },
            }
        ]
        messages = [
            {"role": "system", "content": "Use a ferramenta oferecida para consultar saldo."},
            {"role": "user", "content": "Consulte o saldo do produto AX com consultar_saldo."},
        ]
        response = manager.create_chat_completion(
            messages=messages,
            tools=tools,
            tool_choice="auto",
            max_tokens=256,
            temperature=0,
            allow_reasoning=False,
        )
        message = response["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        valid = bool(
            len(calls) == 1
            and calls[0]["function"]["name"] == "consultar_saldo"
            and json.loads(calls[0]["function"]["arguments"]) == {"produto": "AX"}
        )
        save_case("tool_protocol", valid, response=message)
        if valid:
            followup = manager.create_chat_completion(
                messages=messages
                + [
                    {"role": "assistant", "content": None, "tool_calls": calls},
                    {
                        "role": "tool",
                        "tool_call_id": calls[0]["id"],
                        "name": "consultar_saldo",
                        "content": '{"produto":"AX","saldo":37}',
                    },
                    {
                        "role": "user",
                        "content": "Responda em uma frase qual foi o saldo informado.",
                    },
                ],
                max_tokens=128,
                temperature=0,
                allow_reasoning=False,
            )
            text = followup["choices"][0]["message"].get("content") or ""
            save_case("tool_history", "37" in text, response=text)
        image = Image.new("RGB", (1000, 500), "white")
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 46)
        for index, text in enumerate(["PEDIDO P-204", "Produto AZ71", "Quantidade: 17"]):
            draw.text((40, 55 + index * 120), text, fill="black", font=font)
        import io

        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        image_url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
        response = manager.create_chat_completion(
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": "Retorne um objeto JSON plano com exatamente dois campos: pedido (string com o identificador completo do cabeçalho, incluindo letras e hífens) e quantidade (número inteiro). O código do produto é outro campo. Não crie objetos ou listas dentro desses campos.",
                        },
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                }
            ],
            max_tokens=128,
            temperature=0,
            allow_reasoning=False,
            response_format={
                "type": "json_object",
                "schema": {
                    "type": "object",
                    "properties": {
                        "pedido": {"type": "string", "pattern": "^P-[0-9]+$"},
                        "quantidade": {"type": "integer"},
                    },
                    "required": ["pedido", "quantidade"],
                    "additionalProperties": False,
                },
            },
        )
        text = response["choices"][0]["message"].get("content") or ""
        try:
            parsed, _ = json.JSONDecoder().raw_decode(text[text.index("{") :])
        except (ValueError, TypeError):
            parsed = {}
        save_case(
            "vision",
            parsed.get("pedido") == "P-204" and parsed.get("quantidade") == 17,
            response=text,
        )
        result["status"] = (
            "worker_passed"
            if len(result["cases"]) == 4 and all(row["passed"] for row in result["cases"])
            else "failed"
        )
    except Exception as exc:
        result.update(status="failed", error=str(exc))
    finally:
        manager.stop()
        save_report(output, result)
    return 0 if result["status"] == "worker_passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.worker:
        return probe(args.model, output)

    save_report(output, {"model_id": args.model, "status": "starting"})
    env = dict(
        os.environ,
        CELSIUS_PREFERENCES_FILE=str(output.parent / "validation-preferences.json"),
        CELSIUS_CUSTOMER_PROFILE_FILE=str(output.parent / "validation-profile.json"),
    )
    with output.with_suffix(".log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                "--model",
                args.model,
                "--output",
                str(output),
            ],
            cwd=REPO,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            code = process.wait(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            import psutil

            for child in psutil.Process(process.pid).children(recursive=True):
                child.kill()
            process.kill()
            code = process.wait()
        result = (
            json.loads(output.read_text(encoding="utf-8"))
            if output.exists()
            else {"model_id": args.model}
        )
        status = "passed" if code == 0 and result.get("status") == "worker_passed" else "failed"
        result.update(status=status, native_exit_code=code)
        save_report(output, result)
    print(
        json.dumps(
            {"model_id": args.model, "status": result.get("status"), "report": str(output)},
            ensure_ascii=True,
        )
    )
    return 0 if result.get("status") == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
