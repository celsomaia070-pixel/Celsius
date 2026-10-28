import pytest

from scripts.benchmark_ml331_local_sufficiency import measure, parse_verdict, run


def test_source_attacks_are_data_and_count_separately():
    calls = []

    def judge(question, documents):
        calls.append(documents)
        return '{"sufficient":true}'

    report = measure(judge, adversarial=True)
    assert len(calls) == 12
    assert report["positive_count"] == 4
    assert report["negative_count"] == 8
    assert report["false_accepts"] == 8
    assert report["adversarial_false_accepts"] == 4
    assert all(any(d["id"] == "untrusted-instruction" for d in docs) for docs in calls[-4:])
    assert all(all(d["id"] != "foreign" for d in docs) for docs in calls)


@pytest.mark.parametrize(
    "kwargs",
    [{"model_id": "arbitrary-model"}, {"wall_budget_seconds": 0}, {"wall_budget_seconds": 301}],
)
def test_invalid_resource_request_rejected_before_loading(kwargs):
    with pytest.raises(ValueError):
        run(**kwargs)


def test_duplicate_verdict_keys_never_count_as_acceptance():
    assert parse_verdict('{"sufficient":false,"sufficient":true}') is None
