from pathlib import Path

from pypdf import PdfReader

from scripts.benchmark_enterprise_firetest import create_pdf, exact_facts, stats


def test_ground_truth_does_not_accept_numeric_substrings():
    assert exact_facts("Saldo 7319 e total 20000", {"deadline": "7", "customers": "2000"}) == {
        "deadline": False,
        "customers": False,
    }
    assert exact_facts(
        "Total de 2.000 clientes; R$ 59.500,00", {"count": "2000", "sum": "59.500"}
    ) == {
        "count": True,
        "sum": True,
    }


def test_full_identifiers_are_required():
    assert exact_facts("FIM-802-983170", {"end": "FIM-802-98317"}) == {"end": False}
    assert exact_facts("Código FIM-802-98317.", {"end": "FIM-802-98317"}) == {"end": True}


def test_fixture_has_independent_begin_middle_end_ground_truth(tmp_path: Path):
    path = tmp_path / "manual.pdf"
    truth = create_pdf(path, 12, 802)
    pages = [page.extract_text() for page in PdfReader(path).pages]
    assert len(pages) == 12
    assert truth["begin"] in pages[0]
    assert truth["middle"] in pages[6]
    assert truth["end"] in pages[-1]
    assert truth["end"] not in "".join(pages[:-1])
    assert "98317 reais" in pages[-1]


def test_percentile_uses_nearest_rank_and_includes_sample_count():
    assert stats(list(range(1, 21))) == {
        "samples": 20,
        "p50_ms": 10.5,
        "p95_ms": 19,
        "max_ms": 20,
    }
