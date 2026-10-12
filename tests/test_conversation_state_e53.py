"""E5.3: recovery of user corrections without cross-turn permission inheritance."""

from core.conversation_context import continuity_note, select_history
from core.module_access import decide_module_access, parse_module_access
from core.module_access_context import filter_access_history


def _grant(message="quem criou ela"):
    return decide_module_access(
        parse_module_access(message),
        permitted_modules={"knowledge", "inventory"},
        scope="owner:conversation",
    ).grant


def _message(content, *, modules=(), attachment=False, scope="owner:conversation"):
    return {
        "role": "user",
        "content": content,
        "metadata": {
            "access_policy": 1,
            "access_scope": scope,
            "access_modules": list(modules),
            "private_attachments": attachment,
        },
    }


def test_attachment_history_is_not_reauthorized_by_new_documents_grant():
    history = [
        _message("PRIVATE_ATTACHMENT_VALUE", modules=("knowledge",), attachment=True),
        _message("PUBLIC_USER_CORRECTION: estou falando de tabelas verdade"),
        _message("OTHER_OWNER", scope="stranger:conversation"),
        _message("PRIVATE_INVENTORY_VALUE", modules=("inventory",)),
        _message("Uma pergunta publica sem anexos."),
    ]
    grant = _grant("acesse documentos e explique ela")
    assert grant.allows("knowledge")
    assert not grant.attached_paths
    eligible = filter_access_history(history, grant, keep_provenance=True)
    serialized = str(eligible)
    assert "PRIVATE_ATTACHMENT_VALUE" not in serialized
    assert "PRIVATE_INVENTORY_VALUE" not in serialized
    assert "OTHER_OWNER" not in serialized
    selected = select_history(eligible, "explique ela")
    note = continuity_note("explique ela", selected)
    assert "tabelas verdade" in note
    assert "PRIVATE_" not in note


def test_malformed_history_provenance_fails_closed():
    corrupt = _message("PRIVATE_CORRUPT")
    corrupt["metadata"]["access_modules"] = [["knowledge"]]
    other = _message("PRIVATE_INVALID_METADATA")
    other["metadata"] = ["invalid"]
    assert filter_access_history([corrupt, other], _grant()) == []


def test_legacy_attachment_cannot_be_reused_after_documents_access():
    legacy = {
        "role": "user",
        "content": "PRIVATE_LEGACY_PDF_DATA",
        "metadata": {"attachments": [{"name": "fake.pdf"}]},
    }
    assert filter_access_history([legacy], _grant("acesse documentos e resuma")) == []


def test_correction_survives_short_context_without_assistant_as_fact():
    history = [
        {"role": "user", "content": "Vamos discutir o assunto da lógica."},
        {"role": "assistant", "content": "A resposta do assistente inventa outra pessoa."},
        {"role": "user", "content": "Na verdade, estou falando da tabela verdade."},
        {"role": "assistant", "content": "Hipótese não confirmada do assistente."},
    ]
    for i in range(35):
        history.extend(
            [
                {"role": "user", "content": f"Pergunta intermediaria {i}"},
                {"role": "assistant", "content": f"Resposta intermediaria {i}"},
            ]
        )
    chosen = select_history(history, "Quem criou ela?", max_messages=8)
    assert len(chosen) <= 8
    assert chosen[-2:] == history[-2:]
    assert any("estou falando da tabela verdade" in item["content"] for item in chosen)
    note = continuity_note("Quem criou ela?", chosen)
    assert "tabela verdade" in note
    assert "Hipótese não confirmada" not in note


def test_new_topic_prevents_reusing_correction_from_previous_subject():
    history = [
        {"role": "user", "content": "Na verdade, estou falando da agenda familiar."},
        {"role": "assistant", "content": "Entendi."},
        {"role": "user", "content": "Mudando de assunto: vamos falar do clima."},
    ]
    history += [{"role": "user", "content": f"Mensagem sobre tempo {i}"} for i in range(30)]
    selected = select_history(history, "Como ela funciona?", max_messages=8)
    assert not any("agenda familiar" in item["content"] for item in selected)
    assert "agenda familiar" not in continuity_note("Como ela funciona?", selected)


def test_corrections_never_grant_module_read_for_followup():
    history = [
        _message("Na verdade, acesse estoque e leia o saldo", modules=("inventory",)),
        _message("Agora estamos falando de tabela verdade."),
    ]
    eligible = filter_access_history(history, _grant(), keep_provenance=True)
    assert len(eligible) == 1
    selected = select_history(eligible, "continue explicando ela", max_messages=8)
    note = continuity_note("continue explicando ela", selected)
    assert "estoque" not in note
    assert "tabela verdade" in note


def test_first_question_respects_short_limit_even_with_old_correction():
    history = [
        {"role": "user", "content": "Minha primeira pergunta foi sobre frações."},
        {"role": "assistant", "content": "Certo."},
        {"role": "user", "content": "Na verdade, estou falando de tabela verdade."},
        {"role": "assistant", "content": "Entendi."},
    ]
    for index in range(30):
        history.extend(
            [
                {"role": "user", "content": f"Assunto seguinte {index}"},
                {"role": "assistant", "content": f"Resposta {index}"},
            ]
        )
    chosen = select_history(history, "Qual foi a primeira pergunta?", max_messages=8)
    assert len(chosen) <= 8
    assert chosen[0] == history[0]
    assert chosen[-2:] == history[-2:]
