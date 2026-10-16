"""Conclui somente a redação truncada, com teto total e sem novas ferramentas."""

import contextlib

from ai.context_budget import prepare_agent_context
from core.operation_control import OperationTimeoutError, check_control
from core.turn_metrics import current_metrics


def complete_response_stream(
    model, kwargs, *, total_tokens, num_ctx, enabled=True, fn_status=None, first_stream=None
):
    options = dict(kwargs)
    options["max_tokens"] = min(options["max_tokens"], total_tokens)
    remaining = total_tokens
    previous = ""
    for attempt in range(3 if enabled else 1):
        finish = None
        raw = ""
        has_tools = False
        held = ""
        failed = False
        stream = first_stream if attempt == 0 else None
        try:
            check_control(options.get("should_cancel"), options.get("deadline"))
            if stream is None:
                try:
                    stream = model.create_chat_completion(**options)
                except OperationTimeoutError:
                    raise
                except Exception:
                    if not attempt:
                        raise
                    check_control(options.get("should_cancel"), options.get("deadline"))
                    yield {"choices": [{"delta": {}, "finish_reason": "length"}]}
                    return
            for chunk in stream:
                check_control(options.get("should_cancel"), options.get("deadline"))
                choice = chunk["choices"][0]
                delta = choice.get("delta", {})
                finish = choice.get("finish_reason") or finish
                content = delta.get("content") or ""
                raw += content
                has_tools = (
                    has_tools
                    or bool(delta.get("tool_calls"))
                    or any(marker in raw for marker in ("<tool_call", "<function="))
                )
                if attempt and has_tools:
                    finish = "length"
                    break
                if attempt and not held and raw == content and previous.startswith(raw):
                    held = content
                    continue
                if held:
                    held += content
                    if previous.startswith(held):
                        if len(held) >= min(256, len(previous)):
                            finish = "length"
                            break
                        continue
                    delta = {**delta, "content": held}
                    chunk = {**chunk, "choices": [{**choice, "delta": delta}]}
                    held = ""
                # O limite intermediário fica privado; só o desfecho final vai ao consumidor.
                if finish == "length":
                    if delta:
                        yield {**chunk, "choices": [{**choice, "finish_reason": None}]}
                else:
                    yield chunk
        except OperationTimeoutError:
            raise
        except Exception:
            if not attempt:
                raise
            finish, failed = "length", True
        finally:
            close = getattr(stream, "close", None)
            if close:
                with contextlib.suppress(Exception):
                    close()
        check_control(options.get("should_cancel"), options.get("deadline"))
        remaining -= options["max_tokens"]
        if attempt and not raw.strip():
            finish = "length"
        open_reasoning = raw.count("<think>") > raw.count("</think>")
        if (
            finish != "length"
            or not raw.strip()
            or has_tools
            or open_reasoning
            or held
            or failed
            or remaining < 128
            or attempt == (2 if enabled else 0)
        ):
            if finish == "length":
                yield {"choices": [{"delta": {}, "finish_reason": "length"}]}
            return
        messages = [
            *options["messages"],
            {"role": "assistant", "content": raw},
            {
                "role": "user",
                "content": "Continue exatamente do ponto interrompido, sem repetir o texto, tabelas ou ações. "
                "Apenas conclua a redação com as evidências já disponíveis. Não chame ferramentas, "
                "não invente dados ausentes e não reinicie a resposta.",
            },
        ]
        prepared, available, _ = prepare_agent_context(
            messages,
            [],
            model,
            min(options["max_tokens"], remaining),
            num_ctx=num_ctx,
            should_cancel=options.get("should_cancel"),
            deadline=options.get("deadline"),
            preserve_history=True,
        )
        if available < 128:
            yield {"choices": [{"delta": {}, "finish_reason": "length"}]}
            return
        options = {
            key: value for key, value in options.items() if key not in {"tools", "tool_choice"}
        }
        options.update(messages=prepared, max_tokens=available, allow_reasoning=False)
        previous = raw
        metrics = current_metrics()
        if metrics:
            metrics.response_budget["continuations"] = attempt + 1
        if fn_status:
            fn_status("Concluindo a resposta, sem repetir as ações já realizadas…")
