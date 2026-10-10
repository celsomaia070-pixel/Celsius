"""Datas rápidas devem manter a semântica antiga, inclusive erros e formas legadas."""

from datetime import date, datetime

import pytest

import core.agenda as agenda


@pytest.mark.parametrize(
    "value,expected",
    [
        ("31/07/2026 09:15", datetime(2026, 7, 31, 9, 15)),
        ("31/07/2026 09:15:03", datetime(2026, 7, 31, 9, 15, 3)),
        ("31/07/2026", datetime(2026, 7, 31)),
        ("2026-07-31 09:15", datetime(2026, 7, 31, 9, 15)),
        ("2026-07-31T09:15:03", datetime(2026, 7, 31, 9, 15, 3)),
        ("2026-07-31", datetime(2026, 7, 31)),
        ("31/07/26 09:15", datetime(2026, 7, 31, 9, 15)),
        ("1/2/2026 3:4", datetime(2026, 2, 1, 3, 4)),
        ("2026-2-1 3:4:5", datetime(2026, 2, 1, 3, 4, 5)),
        ("2026-02- 1 03:04", datetime(2026, 2, 1, 3, 4)),
        ("31/07/2026 às 09:15", datetime(2026, 7, 31, 9, 15)),
        ("31/07/2026    09:15", datetime(2026, 7, 31, 9, 15)),
        ("\n31/07/2026 09:15\n", datetime(2026, 7, 31, 9, 15)),
        ("2024-02-29", datetime(2024, 2, 29)),
        ("09:15", datetime(2026, 10, 10, 9, 15)),
        ("2:3", datetime(2026, 10, 10, 2, 3)),
        ("31/12/68 00:00", datetime(2068, 12, 31)),
        ("31/12/69 00:00", datetime(1969, 12, 31)),
        ("31/07/26", None),
        ("31/07/26 09:15:03", None),
        ("2026-02-29", None),
        ("31/02/2026 15:30", None),
        ("00/07/2026", None),
        ("31/00/2026", None),
        ("2026-07-31 24:00", None),
        ("2026-07-31 09:60", None),
        ("2026-07-31 09:15:60", None),
        ("0000-07-31", None),
        ("2026-07-31T09:15:03.500", None),
        ("2026-07-31T09:15:03Z", None),
        ("2026-07-31T09:15:03-03:00", None),
        ("09:15:03", None),
        ("24:00", None),
        ("amanhã", None),
        ("", None),
        (None, None),
    ],
)
def test_date_contract(value, expected):
    assert agenda.parse_agenda_datetime(value, today=date(2026, 10, 10)) == expected


@pytest.mark.parametrize(
    "value",
    [
        "31/07/2026 09:15",
        "31/07/2026 09:15:03",
        "31/07/2026",
        "2026-07-31",
        "2026-07-31T09:15",
        "2026-07-31T09:15:03",
        "09:15",
        "31/02/2026 15:30",
        "24:00",
    ],
)
def test_common_formats_do_not_try_strptime(monkeypatch, value):
    class WithoutStrptime(datetime):
        @classmethod
        def strptime(cls, *_args):
            raise AssertionError("Formato comum não deve tentar vários formatos.")

    monkeypatch.setattr(agenda, "datetime", WithoutStrptime)
    agenda.parse_agenda_datetime(value, today=date(2026, 10, 10))


def test_time_only_uses_each_requests_day():
    assert agenda.parse_agenda_datetime("09:15", today=date(2026, 10, 10)) == datetime(
        2026, 10, 10, 9, 15
    )
    assert agenda.parse_agenda_datetime("09:15", today=date(2026, 10, 11)) == datetime(
        2026, 10, 11, 9, 15
    )
