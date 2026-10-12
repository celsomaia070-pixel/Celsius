"""E6.7: provider recovery and malformed network responses, no live requests."""

from datetime import date
from types import SimpleNamespace

import pytest

from core import research_network_policy as policy
from core import web_research as research


@pytest.fixture(autouse=True)
def public_research_in_test_only(monkeypatch):
    research._NEWS_EVIDENCE_CACHE.clear()
    monkeypatch.setattr(
        policy,
        "get_settings",
        lambda: SimpleNamespace(customer=SimpleNamespace(local_offline_required=False)),
    )


def article(i):
    return {
        "title": f"Pesquisa publica numero {i}",
        "date": "Mon, 12 Oct 2026 12:00:00 GMT",
        "url": f"https://example.org/article-{i}",
        "source": f"Fonte {i}",
        "body": "Resumo verificavel",
    }


def test_malformed_primary_provider_is_marked_unavailable_and_fallback_used(monkeypatch):
    from duckduckgo_search import DDGS

    monkeypatch.setattr(DDGS, "news", lambda *a, **kw: [None, "unexpected result"])
    monkeypatch.setattr(research, "_google_news", lambda *a: [article(1)])
    result = research.search_news("noticias de tecnologia desta semana", today=date(2026, 10, 12))
    assert "Cobertura parcial" in result and "DuckDuckGo" in result
    assert "[FONTE_WEB] Pesquisa publica numero 1" in result
    assert "[FONTE_WEB] None" not in result


def test_failure_then_recovery_requeries_and_only_caches_success(monkeypatch):
    from duckduckgo_search import DDGS

    calls = []

    def news(*args, **kwargs):
        calls.append("attempt")
        if len(calls) == 1:
            raise TimeoutError("private network debug")
        return [article(i) for i in range(3)]

    monkeypatch.setattr(DDGS, "news", news)
    monkeypatch.setattr(
        research,
        "_google_news",
        lambda *a: (_ for _ in ()).throw(TimeoutError("private rss diagnostics")),
    )
    query = "noticias de tecnologia desta semana"
    first = research.search_news(query, today=date(2026, 10, 12))
    assert "Não foi possível consultar as fontes" in first
    assert "private" not in first
    second = research.search_news(query, today=date(2026, 10, 12))
    assert "Pesquisa publica numero" in second
    assert "Não foi possível consultar" not in second
    third = research.search_news(query, today=date(2026, 10, 12))
    assert "cache local" in third
    assert len(calls) == 2


def test_provider_iterator_is_bounded_even_if_it_ignores_max_results(monkeypatch):
    from duckduckgo_search import DDGS

    produced = []

    def news(*args, **kwargs):
        def stream():
            for i in range(1000):
                produced.append(i)
                yield article(i)

        return stream()

    monkeypatch.setattr(DDGS, "news", news)
    monkeypatch.setattr(research, "_google_news", lambda *a: [])
    result = research.search_news("noticias de tecnologia desta semana", today=date(2026, 10, 12))
    assert "[FONTE_WEB]" in result
    assert len(produced) <= 12
