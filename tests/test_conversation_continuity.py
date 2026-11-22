"""Continuity and privacy tests; responses are scripted, never a quality benchmark."""

from pathlib import Path
from copy import deepcopy

import pytest

from ai.context_budget import ContextBudget, estimate_messages_tokens
from core.conversation_context import continuity_note, is_follow_up, select_history


@pytest.mark.parametrize(
    "question",
    [
        "sabe me dizer quem a criou e em que ano foi isso?",
        "estou falando da tabela verdade",
        "quem croiu ela",
        "me dê outro exemplo",
    ],
)
def test_follow_up_detects_pronouns_corrections_and_typo(question):
    assert is_follow_up(question)


def test_explicit_subject_change_does_not_reuse_old_focus():
    assert not is_follow_up("Mudando de assunto: quem criou Cinderela?")
    assert not is_follow_up("Quem criou Cinderela?")


def test_focus_comes_from_user_correction_not_assistant_claim():
    history = [
        {"role": "user", "content": "Você sabe o que é tabela verdade?"},
        {"role": "assistant", "content": "Eu fui criado pela empresa Errada."},
        {"role": "user", "content": "estou falando da tabela verdade"},
        {"role": "assistant", "content": "Vamos falar de Cinderela."},
    ]
    note = continuity_note("quem croiu ela", history)
    assert "estou falando da tabela verdade" in note
    assert "correção explícita" in note
    assert "empresa Errada" not in note and "Cinderela" not in note
    assert "não fatos confirmados" in note


def test_long_history_search_keeps_older_relevant_exchange():
    history = [
        {"role": "user", "content": "Projeto Órion terá a cor verde."},
        {"role": "assistant", "content": "Vamos considerar verde para Órion."},
    ]
    for index in range(100):
        history.extend(
            [
                {"role": "user", "content": f"Pergunta de outro assunto {index}"},
                {"role": "assistant", "content": f"Resposta {index}"},
            ]
        )
    chosen = select_history(history, "Qual era a cor combinada para Órion?")
    assert len(chosen) <= 40
    assert chosen[:2] == history[:2]
    assert chosen[-2:] == history[-2:]


def test_first_question_can_be_recovered_beyond_recent_window():
    history = [{"role": "user", "content": f"Pergunta {index}"} for index in range(150)]
    chosen = select_history(history, "Qual foi a primeira pergunta?")
    assert chosen[0] == history[0] and len(chosen) <= 40


def test_budget_protects_recent_exchange_by_time_not_sorted_relevance():
    budget = ContextBudget(num_ctx=1024)
    budget.history_max = 30
    history = [
        {"role": "tool", "content": "Dado antigo " * 150},
        {"role": "assistant", "content": "Resposta antiga " * 150},
        {"role": "user", "content": "Estou falando de lógica"},
        {"role": "assistant", "content": "Entendi"},
    ]
    retained = budget.trim_history(history)
    assert retained[-2:] == history[-2:]
    assert estimate_messages_tokens(retained) <= budget.history_max


def test_explicit_reduction_is_honored():
    budget = ContextBudget(num_ctx=16384)
    history = [{"role": "user", "content": "Linha de conversa " * 100} for _ in range(8)]
    before = estimate_messages_tokens(history)
    retained = budget.trim_history(history, target_reduction=1000)
    assert estimate_messages_tokens(retained) <= before - 1000


@pytest.mark.parametrize("source", ["web", "whatsapp"])
def test_real_chat_pipeline_delivers_recent_and_older_public_context(tmp_path, monkeypatch, source):
    import ai.react as react
    from core.chat_service import ChatCoordinator
    from core.chat_attachments import AttachmentStore
    from core.conversations import ConversationManager
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.features.memory = False
    settings.features.rag = False
    settings.decision.enabled = False
    settings.agent.reflection_enabled = False
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr(react, "get_settings", lambda: settings)
    captured = []

    class FakeLlama:
        def create_chat_completion(self, **kwargs):
            captured.append(
                {"messages": deepcopy(kwargs["messages"]), "tools": kwargs.get("tools")}
            )
            yield {"choices": [{"delta": {"content": "Resposta simulada sobre o conceito."}}]}
            yield {"choices": [{"delta": {}, "finish_reason": "stop"}]}

    class FakeManager:
        def route_and_invoke(self, *args, **kwargs):
            return "stub-model", FakeLlama()

        def get_last_decision(self):
            return None

        def get_current_complexity(self):
            return "simples"

    monkeypatch.setattr(react, "get_multi_model_manager", lambda: FakeManager())
    monkeypatch.setattr("ai.general_response.get_multi_model_manager", lambda: FakeManager())
    conversations = ConversationManager(tmp_path / "conversations")
    conversation = conversations.create()
    scope = "owner:" + conversation["id"]
    public = {"access_policy": 1, "access_scope": scope, "access_modules": []}
    records = conversation["messages"]
    records.extend(
        [
            {"role": "user", "content": "Você sabe o que é tabela verdade?", "metadata": public},
            {"role": "assistant", "content": "Um conceito de lógica.", "metadata": public},
            {"role": "user", "content": "estou falando da tabela verdade", "metadata": public},
        ]
    )
    # Former ingress cutoff took only these private messages, losing the public topic.
    for _ in range(60):
        records.append(
            {
                "role": "assistant",
                "content": "PRIVATE_STOCK_RECORD",
                "metadata": {
                    **public,
                    "access_modules": ["inventory"],
                },
            }
        )
    records.append(
        {"role": "assistant", "content": "Continuamos no tema de lógica.", "metadata": public}
    )
    conversations.save(conversation)
    chat = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        conversation_manager=conversations,
        attachment_store=AttachmentStore(
            tmp_path / "uploads", allowed_extensions=settings.all_extensions, max_size_mb=1
        ),
        ensure_model_ready=lambda on_status: None,
    )
    try:
        job = chat.submit(
            message="quem croiu ela",
            conversation_id=conversation["id"],
            access_identity="owner",
            source=source,
        )
        chat._jobs[job["id"]].future.result(timeout=5)
        assert chat.get_job(job["id"])["status"] == "completed", chat.get_job(job["id"])["error"]
        assert len(captured) == 1
        prompt = captured[0]["messages"]
        joined = "\n".join(m.get("content", "") for m in prompt)
        assert "tabela verdade" in joined
        assert "Continuidade da conversa" in prompt[0]["content"]
        assert "estou falando da tabela verdade" in prompt[0]["content"]
        assert "PRIVATE_STOCK_RECORD" not in joined
        assert prompt[-1]["role"] == "user"
        assert "quem croiu ela" in prompt[-1]["content"]
        assert prompt[-1]["content"].count("quem croiu ela") == 1
        assert captured[0].get("tools") in (None, [])
        assert chat.get_job(job["id"])["access_modules"] == []
        assert "conversation_context" in chat.get_job(job["id"])["timings"]["phases_ms"]
    finally:
        chat.shutdown()
        chat._executor.shutdown(wait=True)


def test_continuity_cannot_reintroduce_another_identity_or_ungranted_data():
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_context import filter_access_history

    grant = decide_module_access(
        parse_module_access("quem criou ela"),
        permitted_modules={"agenda"},
        scope="owner:conversation",
    ).grant
    messages = [
        {
            "role": "user",
            "content": "PRIVATE_AGENDA",
            "metadata": {
                "access_policy": 1,
                "access_scope": grant.scope,
                "access_modules": ["agenda"],
            },
        },
        {
            "role": "user",
            "content": "OTHER_OWNER",
            "metadata": {
                "access_policy": 1,
                "access_scope": "other:conversation",
                "access_modules": [],
            },
        },
    ]
    eligible = filter_access_history(messages, grant)
    assert eligible == []
    assert continuity_note("quem criou ela", select_history(eligible, "quem criou ela")) == ""
