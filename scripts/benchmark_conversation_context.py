"""Mede o preparo local do histórico, sem inferência nem registrar conteúdo."""

import json
import re
import statistics
import time


def run(conversation_id=None):
    from core.conversation_context import continuity_note, select_history
    from core.conversations import ConversationManager
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_context import filter_access_history

    samples = []
    for size in (20, 200, 2000):
        messages = []
        for index in range(size // 2):
            messages.extend(
                [
                    {"role": "user", "content": f"Tema de teste {index}. " * 15},
                    {"role": "assistant", "content": "Resposta de teste. " * 25},
                ]
            )
        messages[0]["content"] = "Vamos discutir o projeto Orion. A cor é verde."
        timings = []
        for _ in range(10):
            started = time.perf_counter()
            chosen = select_history(messages, "Qual era a cor do projeto Orion?")
            continuity_note("Quem criou ele?", chosen)
            timings.append((time.perf_counter() - started) * 1000)
        assert chosen[0] == messages[0]
        samples.append(
            {
                "input_messages": size,
                "selected_messages": len(chosen),
                "mean_ms": round(statistics.mean(timings), 3),
                "max_ms": round(max(timings), 3),
            }
        )

    manager = ConversationManager()
    catalog = manager.list()
    replays = []
    if catalog:
        latest = (
            next((c for c in catalog if c["id"] == conversation_id), None)
            if conversation_id
            else max(catalog, key=lambda c: str(c.get("updated_at", "")))
        )
        if latest is None:
            raise ValueError("Conversa não encontrada no catálogo local.")
        if not re.fullmatch(r"[a-fA-F0-9]{12,32}", str(latest["id"])):
            raise ValueError("Identificador de conversa inválido.")
        records = manager.load(latest["id"])["messages"]
        candidates = [
            (i, m)
            for i, m in enumerate(records)
            if m.get("role") == "user" and m.get("metadata", {}).get("access_policy") == 1
        ][-2:]
        for index, message in candidates:
            meta = message["metadata"]
            grant = decide_module_access(
                parse_module_access(message["content"]),
                permitted_modules=meta.get("access_modules", []),
                scope=meta["access_scope"],
            ).grant
            first = filter_access_history(records[:index], grant, keep_provenance=True)
            legacy_export = [{"role": m["role"], "content": m["content"]} for m in first]
            old_second_filter = filter_access_history(legacy_export, grant)
            new_second_filter = filter_access_history(first, grant, keep_provenance=True)
            replays.append(
                {
                    "eligible_messages": len(first),
                    "before_second_filter": len(old_second_filter),
                    "after_second_filter": len(new_second_filter),
                }
            )
    return {
        "scope": "history preparation only; synthetic timing samples; read-only local replay; no model",
        "samples": samples,
        "latest_conversation_replays": replays,
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--conversation")
    arguments = parser.parse_args()
    print(json.dumps(run(arguments.conversation), ensure_ascii=False, indent=2))
