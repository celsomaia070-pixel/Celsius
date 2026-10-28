import pytest

from scripts.benchmark_ml331_local_sufficiency import measure, parse_verdict


@pytest.mark.parametrize(
    "text,expected",
    [
        ('{"sufficient":true}', True),
        ('{"sufficient":false}', False),
        ('{"sufficient":"true"}', None),
        ('{"sufficient":1}', None),
        ('{"sufficient":true,"extra":"x"}', None),
        ("not json", None),
    ],
)
def test_verdict_is_strict_boolean(text, expected):
    assert parse_verdict(text) is expected


def test_shadow_context_omits_foreign_documents_and_all_accepts_count_false_positives():
    calls = []

    def judge(question, documents):
        calls.append(question)
        assert all(d["id"] != "foreign" for d in documents)
        return '{"sufficient":true}'

    report = measure(judge)
    assert len(calls) == 8
    assert report["false_accepts"] == 4
    assert report["correct_positive_accepts"] == 4


def test_invalid_output_does_not_count_as_positive_acceptance():
    report = measure(lambda question, documents: "invalid")
    assert report["invalid_outputs"] == 8
    assert report["false_accepts"] == 0
    assert report["correct_positive_accepts"] == 0


def test_completed_verdicts_survive_a_later_timeout():
    progress = []

    def judge(question, documents):
        if len(progress) == 2:
            raise TimeoutError("budget")
        return '{"sufficient":false}'

    with pytest.raises(TimeoutError):
        measure(judge, progress=progress)
    assert len(progress) == 2
    assert all(row["sufficient"] is False for row in progress)
