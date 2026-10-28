"""Terminal metadata is retained by the real coordinator and conversation store."""

import pytest

from core.turn_metrics import current_metrics
from scripts import benchmark_chat_terminal_states as replay


@pytest.mark.parametrize("source", replay.SOURCES)
@pytest.mark.parametrize("scenario", replay.SCENARIOS)
def test_terminal_metadata_survives_persistence(tmp_path, source, scenario):
    result = replay.replay_case(tmp_path, source, scenario)

    assert result["contract_pass"], result


@pytest.mark.parametrize("scenario", ["timeout", "failure", "cancel_running"])
def test_interruption_overrides_prior_success_state(tmp_path, monkeypatch, scenario):
    original_coordinator = replay.ChatCoordinator

    def coordinator_with_prior_success(**kwargs):
        responder = kwargs["responder"]

        def respond(*args, **response_kwargs):
            current_metrics().response_state = "complete"
            return responder(*args, **response_kwargs)

        kwargs["responder"] = respond
        return original_coordinator(**kwargs)

    monkeypatch.setattr(replay, "ChatCoordinator", coordinator_with_prior_success)
    result = replay.replay_case(tmp_path, "whatsapp", scenario)

    assert result["contract_pass"], result
