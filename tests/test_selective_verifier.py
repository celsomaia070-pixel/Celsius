from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from core.rag_verification import SelectiveVerifier


def request(controller, **overrides):
    options = {
        "needs_evidence": True,
        "source_count": 2,
        "evidence_state": "unverified",
        "remaining_seconds": 1,
        "authorize": lambda: True,
        "is_resident": lambda: True,
        "infer": lambda deadline: True,
    }
    options.update(overrides)
    return controller.verify(**options)


def ready(**overrides):
    options = {
        "enabled": True,
        "profile_validated": True,
        "estimated_seconds": 0.1,
        "max_seconds": 1,
    }
    options.update(overrides)
    return SelectiveVerifier(**options)


@pytest.mark.parametrize(
    "options,status",
    [
        ({"needs_evidence": False}, "not_required"),
        ({"source_count": 0}, "missing_evidence"),
        ({"evidence_state": "contradictory"}, "conflicting_evidence"),
        ({"remaining_seconds": 0.01}, "insufficient_budget"),
    ],
)
def test_known_fallbacks_do_not_touch_backend(options, status):
    forbidden = lambda *args: pytest.fail("Backend touched")
    result = request(ready(), is_resident=forbidden, infer=forbidden, **options)
    assert result.status == status
    assert not result.invoked and not result.answer_authorized


def test_current_slow_profiles_cannot_fit_two_second_budget():
    controller = ready(estimated_seconds=15, max_seconds=2)
    result = request(
        controller, remaining_seconds=30, is_resident=lambda: pytest.fail("Resource check")
    )
    assert result.status == "insufficient_budget"


def test_default_and_unvalidated_controllers_never_infer():
    forbidden = lambda deadline: pytest.fail("Inference")
    assert request(SelectiveVerifier(), infer=forbidden).status == "disabled"
    assert request(ready(profile_validated=False), infer=forbidden).status == "unvalidated_profile"


def test_cold_model_is_not_loaded():
    assert (
        request(
            ready(),
            is_resident=lambda: False,
            infer=lambda deadline: pytest.fail("Cold model loaded"),
        ).status
        == "not_resident"
    )


def test_revocation_during_inference_blocks_positive_delivery_and_releases_lock():
    allowed = [True]
    controller = ready()

    def infer(deadline):
        allowed[0] = False
        return True

    with pytest.raises(PermissionError):
        request(controller, authorize=lambda: allowed[0], infer=infer)
    allowed[0] = True
    assert request(controller).candidate_supported is True


def test_busy_controller_returns_immediately_without_a_second_inference():
    started, release = Event(), Event()
    controller = ready(max_seconds=10)

    def infer(deadline):
        started.set()
        assert release.wait(3)
        return True

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(request, controller, infer=infer, remaining_seconds=10)
        try:
            assert started.wait(3)
            result = request(controller, infer=lambda deadline: pytest.fail("Duplicate inference"))
            assert result.status == "busy"
        finally:
            release.set()
        assert not future.result().answer_authorized


def test_late_result_is_discarded_without_claiming_hard_interrupt():
    now = [0.0]
    controller = ready(clock=lambda: now[0])

    def infer(deadline):
        now[0] = deadline + 10
        return True

    result = request(controller, infer=infer)
    assert result.status == "deadline_exceeded" and result.invoked
    assert result.candidate_supported is None and not result.answer_authorized


@pytest.mark.parametrize("value", [1, "true", None])
def test_nonboolean_verdicts_never_count_as_support(value):
    result = request(ready(), infer=lambda deadline: value)
    assert result.status == "invalid_verdict" and not result.answer_authorized


def test_backend_error_is_unverified_and_does_not_keep_lock():
    controller = ready()

    def fail(deadline):
        raise RuntimeError("backend unavailable")

    assert request(controller, infer=fail).status == "backend_error"
    assert request(controller).status == "candidate_supported"


def test_residency_check_failure_is_safe_fallback():
    def fail():
        raise RuntimeError("resident handle unavailable")

    controller = ready()
    assert request(controller, is_resident=fail).status == "backend_unavailable"
    assert request(controller).candidate_supported is True


def test_cancellation_during_inference_does_not_return_a_positive_verdict():
    from core.operation_control import OperationCancelled, bind_control

    cancelled = [False]
    controller = ready()

    def infer(deadline):
        cancelled[0] = True
        return True

    with bind_control(lambda: cancelled[0]), pytest.raises(OperationCancelled):
        request(controller, infer=infer)
    assert request(controller).candidate_supported is True


def test_device_guard_is_rechecked_after_inference():
    from core.device_access import bind_device_guard

    active = [True]

    def infer(deadline):
        active[0] = False
        return True

    with bind_device_guard(lambda: active[0]), pytest.raises(PermissionError):
        request(ready(), infer=infer)


def test_nonboolean_authorization_is_denied_before_backend():
    with pytest.raises(PermissionError):
        request(
            ready(),
            authorize=lambda: 1,
            infer=lambda deadline: pytest.fail("Unauthorized inference"),
        )
