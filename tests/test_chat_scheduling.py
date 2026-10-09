"""Política pura: prioridade não pode causar fome nem cruzar ordem de cada usuário."""

from types import SimpleNamespace

import pytest

from core.chat_scheduling import QueueScheduler, queue_priority


def job(owner, intent="general", age=0):
    return SimpleNamespace(
        principal=SimpleNamespace(id=owner), intent=intent, enqueued_at=100 - age
    )


def test_general_goes_ahead_of_queued_task_but_not_forever():
    scheduler = QueueScheduler(clock=lambda: 100)
    jobs = [job("task", "task"), job("a"), job("b"), job("c")]
    assert scheduler.next_index(jobs) == 1
    scheduler.dispatched(jobs.pop(1))
    assert scheduler.next_index(jobs) == 1
    scheduler.dispatched(jobs.pop(1))
    assert scheduler.next_index(jobs) == 0
    scheduler.dispatched(jobs.pop(0))
    assert scheduler.next_index(jobs) == 0


def test_aged_task_wins_even_without_interactive_burst():
    scheduler = QueueScheduler(clock=lambda: 100)
    assert scheduler.next_index([job("task", "task", age=30), job("a")]) == 0


def test_aging_also_protects_old_interactive_owner():
    scheduler = QueueScheduler(clock=lambda: 100)
    scheduler.dispatched(job("a"))
    assert scheduler.next_index([job("a", age=31), job("b")]) == 0


def test_round_robin_keeps_fifo_for_one_identity_in_each_class():
    scheduler = QueueScheduler(clock=lambda: 100)
    scheduler.dispatched(job("a"))
    jobs = [job("a", age=5), job("a", age=3), job("b", age=1)]
    assert scheduler.next_index(jobs) == 2
    scheduler.dispatched(jobs.pop(2))
    assert scheduler.next_index(jobs) == 0


def test_only_one_class_continues_without_artificial_waits():
    scheduler = QueueScheduler(clock=lambda: 100)
    for _ in range(10):
        request = job("a")
        assert scheduler.next_index([request]) == 0
        scheduler.dispatched(request)
    assert scheduler.next_index([job("a", "task"), job("b")]) == 0


@pytest.mark.parametrize("intent", ["task", "control", "tools"])
def test_only_general_chat_is_interactive(intent):
    assert queue_priority(job("a", intent)) == "task"


@pytest.mark.parametrize(
    "kwargs", [{"max_interactive_burst": 0}, {"aging_seconds": 0}, {"aging_seconds": 301}]
)
def test_invalid_limits_are_rejected(kwargs):
    with pytest.raises(ValueError):
        QueueScheduler(**kwargs)
