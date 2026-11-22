"""Real ASGI requests must progress while queued cancellation persists its result."""

from scripts.benchmark_web_cancel_responsiveness import replay_case


def test_web_cancel_keeps_event_loop_and_owner_context(tmp_path):
    result = replay_case(tmp_path)

    assert result["contract_pass"], result
    assert result["save_released_by_probe"] is True
