"""Decode native tool syntax into the existing, policy-checked tool path."""

from __future__ import annotations

import copy
import json
import re
from typing import Any


class _GemmaValue:
    def __init__(self, text: str):
        self.text, self.index = text, 0

    def space(self):
        while self.index < len(self.text) and self.text[self.index].isspace():
            self.index += 1

    def value(self, depth=0):
        result: Any
        if depth > 32:
            raise ValueError("Chamada de ferramenta muito aninhada.")
        self.space()
        if self.text.startswith('<|"|>', self.index):
            self.index += 5
            end = self.text.find('<|"|>', self.index)
            if end < 0:
                raise ValueError("String de ferramenta incompleta.")
            result = self.text[self.index : end]
            self.index = end + 5
            return result
        if self.index < len(self.text) and self.text[self.index] in "{[":
            start = self.text[self.index]
            closing = "}" if start == "{" else "]"
            result = {} if start == "{" else []
            self.index += 1
            self.space()
            if self.text[self.index : self.index + 1] == closing:
                self.index += 1
                return result
            while True:
                if start == "{":
                    self.space()
                    match = re.match(r"[A-Za-z_][A-Za-z0-9_]*", self.text[self.index :])
                    if match:
                        key = match[0]
                        self.index += len(key)
                    else:
                        key = self.value(depth + 1)
                    self.space()
                    if (
                        not isinstance(key, str)
                        or key in result
                        or self.text[self.index : self.index + 1] != ":"
                    ):
                        raise ValueError("Chave inválida na ferramenta.")
                    self.index += 1
                    result[key] = self.value(depth + 1)
                else:
                    result.append(self.value(depth + 1))
                self.space()
                token = self.text[self.index : self.index + 1]
                self.index += 1
                if token == closing:
                    return result
                if token != ",":
                    raise ValueError("Objeto de ferramenta incompleto.")
        try:
            result, end = json.JSONDecoder().raw_decode(self.text, self.index)
        except ValueError as exc:
            raise ValueError("Valor inválido na ferramenta.") from exc
        if isinstance(result, float) and not __import__("math").isfinite(result):
            raise ValueError("Número inválido na ferramenta.")
        self.index = end
        return result


def gemma_tool_calls(text: str, allowed: set[str]) -> list[dict]:
    if "<|tool_call>" not in text:
        return []
    if len(text) > 1024 * 1024:
        raise ValueError("Chamada de ferramenta excede o limite.")
    calls: list[dict] = []
    pattern = r"<\|tool_call>\s*call:([A-Za-z_][A-Za-z0-9_]*)\s*(.*?)<tool_call\|>"
    matches = list(re.finditer(pattern, text, re.S))
    if not matches or len(matches) != text.count("<|tool_call>"):
        raise ValueError("Chamada nativa de ferramenta incompleta.")
    for match in matches:
        name, payload = match.groups()
        if name not in allowed:
            raise ValueError("Modelo solicitou uma ferramenta não oferecida.")
        parser = _GemmaValue(payload)
        arguments = parser.value()
        parser.space()
        if not isinstance(arguments, dict) or parser.index != len(payload):
            raise ValueError("Argumentos de ferramenta inválidos.")
        calls.append(
            {
                "id": f"gemma_call_{len(calls)}",
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(arguments, ensure_ascii=False, allow_nan=False),
                },
            }
        )
    return calls


def qwen_tool_calls(text: str, allowed: set[str]) -> list[dict]:
    if "<tool_call>" not in text:
        return []
    if len(text) > 1024 * 1024:
        raise ValueError("Chamada de ferramenta excede o limite.")
    blocks = re.findall(r"<tool_call>\s*(.*?)\s*</tool_call>", text, re.S)
    if len(blocks) != text.count("<tool_call>"):
        raise ValueError("Chamada de ferramenta incompleta.")
    calls: list[dict] = []
    for block in blocks:
        match = re.fullmatch(r"<function=([A-Za-z_][\w.-]*)>\s*(.*?)\s*</function>", block, re.S)
        if match:
            name, body = match.groups()
            arguments = {}
            parameters = list(
                re.finditer(r"<parameter=([A-Za-z_][\w.-]*)>\s*(.*?)\s*</parameter>", body, re.S)
            )
            remainder = body
            for parameter in reversed(parameters):
                remainder = remainder[: parameter.start()] + remainder[parameter.end() :]
            if remainder.strip():
                raise ValueError("Parâmetros de ferramenta inválidos.")
            for parameter in parameters:
                key, value = parameter.groups()
                if key in arguments:
                    raise ValueError("Parâmetro de ferramenta repetido.")
                try:
                    arguments[key] = json.loads(value)
                except ValueError:
                    arguments[key] = value
        else:
            payload = json.loads(block)
            function = payload.get("function", payload)
            name, arguments = function.get("name"), function.get("arguments")
            if isinstance(arguments, str):
                arguments = json.loads(arguments)
        if name not in allowed or not isinstance(arguments, dict):
            raise ValueError("Ferramenta não oferecida ou argumentos inválidos.")
        calls.append(
            {
                "id": f"qwen_call_{len(calls)}",
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(arguments, ensure_ascii=False, allow_nan=False),
                },
            }
        )
    return calls


def adapt_tool_response(
    response, tools: list[dict], *, stream: bool, protocol: str, should_cancel=None, deadline=None
):
    allowed = {tool.get("function", {}).get("name") for tool in tools}
    decode = gemma_tool_calls if protocol == "gemma4" else qwen_tool_calls
    if not stream:
        choices = response.get("choices", [])
        if not choices:
            return response
        message = choices[0].get("message", {})
        if message.get("tool_calls"):
            return response
        calls = decode(message.get("content") or "", allowed)
        if not calls:
            return response
        response = copy.deepcopy(response)
        response["choices"][0]["message"].update(content=None, tool_calls=calls)
        response["choices"][0]["finish_reason"] = "tool_calls"
        return response

    def converted():
        from core.operation_control import check_control

        try:
            chunks = []
            for chunk in response:
                check_control(should_cancel, deadline)
                chunks.append(chunk)
            text = "".join(
                choice.get("delta", {}).get("content") or ""
                for chunk in chunks
                for choice in chunk.get("choices", [])
            )
            native = any(
                choice.get("delta", {}).get("tool_calls")
                for chunk in chunks
                for choice in chunk.get("choices", [])
            )
            calls = [] if native else decode(text, allowed)
            if calls:
                chunk = {k: v for k, v in chunks[-1].items() if k != "choices"}
                yield {
                    **chunk,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {
                                "role": "assistant",
                                "tool_calls": [dict(call, index=i) for i, call in enumerate(calls)],
                            },
                            "finish_reason": None,
                        }
                    ],
                }
                yield {
                    **chunk,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}],
                }
            else:
                yield from chunks
        finally:
            close = getattr(response, "close", None)
            if close:
                close()

    return converted()
