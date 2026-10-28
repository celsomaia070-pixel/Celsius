from types import SimpleNamespace

import pytest

from ai.react import _attachment_only_question, _try_direct_stock_list
from core.model_router import MultiModelManager


@pytest.mark.parametrize(
    "question",
    [
        "Leia o PDF anexado. Informe o estoque inicial. Use apenas o anexo.",
        "Use somente o documento para informar o prazo.",
    ],
)
def test_attached_facts_do_not_request_live_business_tools(question):
    assert _attachment_only_question(question, {"documento": "Estoque inicial: 12. Prazo: 3 dias."})


@pytest.mark.parametrize(
    "question,prompt",
    [
        ("Use apenas o anexo.", {}),
        ("Leia o PDF anexado e atualize o estoque.", {"documento": "abc"}),
        ("Consulte o saldo atual no sistema.", {"documento": "abc"}),
    ],
)
def test_business_actions_and_missing_document_keep_the_tool_path(question, prompt):
    assert not _attachment_only_question(question, prompt)


def test_conversation_substring_does_not_trigger_stock_listing(monkeypatch):
    def unexpected():
        pytest.fail("A word containing ver must not trigger inventory access")

    monkeypatch.setattr("core.inventory.get_inventory_service", unexpected)
    assert (
        _try_direct_stock_list("Cenario ficticio para esta conversa: produto AZ71 tem saldo 37.")
        is None
    )


def test_single_resident_model_uses_one_manager_even_for_fast_role(monkeypatch):
    class Manager:
        def __init__(self, started=False):
            self._started, self.current_model_id = started, None
            self.stops = 0

        def stop(self):
            self._started = False
            self.stops += 1

        def start(self, model_id, **kwargs):
            self._started, self.current_model_id = True, model_id
            return True

        def configuration_matches(self, **kwargs):
            return False

    settings = SimpleNamespace(
        llm_model="qwen3.5-9b-q4km",
        fast_llm_model="qwen3.5-4b-q4km",
        model=SimpleNamespace(single_model_resident=True, n_batch=1024),
    )
    monkeypatch.setattr("core.model_router.get_settings", lambda: settings)
    manager = MultiModelManager.__new__(MultiModelManager)
    manager.main_manager, manager.fast_manager = Manager(True), Manager(True)
    assert manager.get_manager(settings.fast_llm_model) is manager.main_manager
    assert manager.fast_manager.stops == 1
    assert manager.get_manager("gemma4-e4b-q4_0") is manager.main_manager
    assert not manager.fast_manager._started
