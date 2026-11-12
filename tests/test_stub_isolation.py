"""Regression: shared heavyweight stubs survive repeated test monkeypatches."""

import sys
from unittest.mock import MagicMock

import pytest


@pytest.mark.parametrize(
    ("module_name", "attribute"),
    [
        ("core.llama_cpp", "get_llama_manager"),
        ("ai.agents", "classificar_tarefa"),
        ("ai.agents", "_compute_agent_embeddings"),
        ("sentence_transformers", "SentenceTransformer"),
    ],
)
def test_shared_stub_attribute_is_restored_after_monkeypatch(module_name, attribute):
    module = sys.modules[module_name]
    assert isinstance(module, MagicMock)
    # The baseline MUST be a real attribute, not just a MagicMock auto-child:
    # monkeypatch undo may delete the latter, leaking state across tests.
    assert attribute in vars(module)
    baseline = vars(module)[attribute]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, attribute, lambda *args, **kwargs: None)
        assert getattr(module, attribute) is not baseline
    assert getattr(module, attribute) is baseline
