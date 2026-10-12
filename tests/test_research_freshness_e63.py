"""E6.3: dated, account-scoped, expiring public news evidence.

Tests are synthetic; they make no network requests and never read user data.
"""

from datetime import date
from types import SimpleNamespace

import pytest

from core import research_evidence_cache as cache_mod
from core import research_network_policy as policy
from core import web_research as research
from core.resource_access import Principal, bind_principal

TODAY = date(2026, 10, 12)
QUESTION = "notícias de IA desta semana"


@pytest.fixture(autouse=True)
def no_cross_test_cache(monkeypatch):
    research._NEWS_EVIDENCE_CACHE.clear()
    settings = SimpleNamespace(customer=SimpleNamespace(local_offline_required=False))
    monkeypatch.setattr(policy, "get_settings", lambda: settings)
    yield settings
    research._NEWS_EVIDENCE_CACHE.clear()


@pytest.fixture
def news_provider(monkeypatch):
    from duckduckgo_search import DDGS

    calls = []
    data = [
        {
            "title": "Cientistas anunciam avanço A",
            "date": "2026-10-12T14:00:00Z",
            "url": "https://example.org/a",
            "source": "Agência A",
            "body": "Pesquisa verificada A",
        },
        {
            "title": "Cientistas anunciam avanço B",
            "date": "2026-10-12T13:00:00Z",
            "url": "https://example.org/b",
            "source": "Agência B",
            "body": "Pesquisa verificada B",
        },
        {
            "title": "Cientistas anunciam avanço C",
            "date": "2026-10-12T12:00:00Z",
            "url": "https://example.org/c",
            "source": "Agência C",
            "body": "Pesquisa verificada C",
        },
    ]

    def fetch(*args, **kwargs):
        calls.append(1)
        return list(data)

    monkeypatch.setattr(DDGS, "news", fetch)
    monkeypatch.setattr(research, "_google_news", lambda *args: pytest.fail("Unneeded RSS request"))
    return calls, data


def test_first_request_includes_distinct_publication_and_consultation_times(news_provider):
    calls, _ = news_provider
    result = research.search_news(QUESTION, today=TODAY)
    assert len(calls) == 1
    assert "Consulta realizada em " in result
    assert "UTC" in result
    assert "Publicada em: 2026-10-12" in result
    assert "[FONTE_WEB]" in result
    assert "artigos completos não foram lidos" in result


def test_cached_request_declares_it_did_not_refresh_live_sources(news_provider):
    calls, _ = news_provider
    first = research.search_news(QUESTION, today=TODAY)
    second = research.search_news(QUESTION, today=TODAY)
    assert len(calls) == 1
    assert first != second
    assert "reutilizado do cache local, sem nova consulta" in second
    assert "validade do cache" in second
    assert "não comprova que a notícia continua atual" in second
    assert "https://example.org/a" in second
    digest = research.news_digest(second)
    assert "cache" in digest and "[Fonte](https://example.org/a)" in digest


def test_cache_expires_at_ttl_and_reissues_the_query(monkeypatch, news_provider):
    calls, _ = news_provider
    clock = [200.0]
    monkeypatch.setattr(cache_mod, "monotonic", lambda: clock[0])
    research.search_news(QUESTION, today=TODAY)
    clock[0] += 119
    cached = research.search_news(QUESTION, today=TODAY)
    assert "cache local" in cached and len(calls) == 1
    clock[0] += 1
    refreshed = research.search_news(QUESTION, today=TODAY)
    assert len(calls) == 2
    assert "Consulta realizada" in refreshed and "reutilizado" not in refreshed


def test_cache_scoped_to_authenticated_account(news_provider):
    calls, _ = news_provider
    with bind_principal(Principal(id="cliente-a")):
        research.search_news(QUESTION, today=TODAY)
        research.search_news(QUESTION, today=TODAY)
    with bind_principal(Principal(id="cliente-b")):
        result = research.search_news(QUESTION, today=TODAY)
    assert len(calls) == 2
    assert "Consulta realizada" in result


def test_offline_gate_precedes_valid_cached_hit(monkeypatch, news_provider, no_cross_test_cache):
    calls, _ = news_provider
    research.search_news(QUESTION, today=TODAY)
    no_cross_test_cache.customer.local_offline_required = True
    response = research.search_news(QUESTION, today=TODAY)
    assert response == policy.OFFLINE_RESEARCH_MESSAGE
    assert len(calls) == 1
    assert "[FONTE_WEB]" not in response


def test_date_window_always_part_of_cache_key(news_provider):
    calls, _ = news_provider
    research.search_news(QUESTION, today=TODAY)
    # Same words but a different date must not reuse a previous calendar window.
    research.search_news(QUESTION, today=date(2026, 10, 13))
    assert len(calls) == 2


def test_different_news_queries_do_not_mix_evidence(news_provider):
    calls, _ = news_provider
    research.search_news(QUESTION, today=TODAY)
    research.search_news("notícias sobre semicondutores desta semana", today=TODAY)
    assert len(calls) == 2


def test_empty_result_is_never_cached(monkeypatch):
    from duckduckgo_search import DDGS

    counter = []
    monkeypatch.setattr(DDGS, "news", lambda *a, **k: counter.append(1) or [])
    monkeypatch.setattr(research, "_google_news", lambda *a: [])
    first = research.search_news(QUESTION, today=TODAY)
    second = research.search_news(QUESTION, today=TODAY)
    assert len(counter) == 2
    assert "Nenhuma notícia com data verificável" in first
    assert "cache" not in second


def test_provider_failure_is_never_cached(monkeypatch):
    from duckduckgo_search import DDGS

    counter = []

    def broken(*args, **kwargs):
        counter.append(1)
        raise OSError("provider down")

    monkeypatch.setattr(DDGS, "news", broken)
    monkeypatch.setattr(research, "_google_news", broken)
    first = research.search_news(QUESTION, today=TODAY)
    research.search_news(QUESTION, today=TODAY)
    # Two providers were attempted on each of the two uncached requests.
    assert len(counter) == 4
    assert "Não foi possível" in first


def test_partial_provider_result_is_never_cached(monkeypatch):
    from duckduckgo_search import DDGS

    counter = []

    def broken(*args, **kwargs):
        counter.append(1)
        raise TimeoutError()

    monkeypatch.setattr(DDGS, "news", broken)
    monkeypatch.setattr(
        research,
        "_google_news",
        lambda *a: [
            {
                "title": "Evento parcial",
                "date": "2026-10-12T10:00:00Z",
                "url": "https://example.org/partial",
                "body": "Resumo",
            }
        ],
    )
    first = research.search_news(QUESTION, today=TODAY)
    second = research.search_news(QUESTION, today=TODAY)
    assert len(counter) == 2
    assert "Cobertura parcial" in first
    assert "reutilizado" not in second


def test_cache_bounded_and_refuses_unverified_content():
    cache = cache_mod.VerifiedNewsCache(ttl_seconds=10, max_entries=2)
    with pytest.raises(ValueError):
        cache.put(("bad",), "Texto sem fonte")
    for i in range(3):
        cache.put((str(i),), f"[FONTE_WEB] fonte {i}")
    assert cache.get(("0",)) is None
    assert cache.get(("1",)) is not None
    assert cache.get(("2",)) is not None


def test_generic_public_search_carries_timestamp_without_fake_article_verification(
    monkeypatch, no_cross_test_cache
):
    from duckduckgo_search import DDGS
    from core import commands

    monkeypatch.setattr(
        DDGS,
        "text",
        lambda *a, **k: [
            {"title": "Fonte A", "body": "Um resumo", "href": "https://example.org/source"}
        ],
    )
    result = commands.pesquisar_web("pesquise sobre materiais de laboratório")
    assert "Pesquisa realizada em " in result
    assert "não leitura integral das páginas" in result
    assert "[FONTE_WEB]" in result


def test_weather_timestamp_explicit_and_not_cached(monkeypatch, no_cross_test_cache):
    import json
    from core import commands

    calls = []

    class Response:
        def __init__(self, obj):
            self.obj = obj

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(self.obj).encode()

    def urlopen(*a, **k):
        calls.append(1)
        if len(calls) % 2:
            return Response(
                {
                    "results": [
                        {
                            "name": "Marília",
                            "admin1": "São Paulo",
                            "country_code": "BR",
                            "latitude": -22.2,
                            "longitude": -49.9,
                        }
                    ]
                }
            )
        return Response(
            {
                "daily": {
                    "time": ["2026-10-12"],
                    "temperature_2m_min": [20],
                    "temperature_2m_max": [28],
                    "precipitation_probability_max": [10],
                    "weather_code": [1],
                }
            }
        )

    monkeypatch.setattr(commands.urllib.request, "urlopen", urlopen)
    one = commands._weather_forecast("previsão do tempo em Marília")
    two = commands._weather_forecast("previsão do tempo em Marília")
    assert "Consulta meteorológica em " in one
    assert "[FONTE_WEB] Open-Meteo" in two
    assert len(calls) == 4


@pytest.mark.parametrize(
    "private_query",
    [
        "pesquise notícias nos meus documentos",
        "pesquise notícias no meu estoque",
        "busque notícias nas minhas memórias",
    ],
)
def test_private_local_source_never_sent_to_public_providers(
    private_query, monkeypatch, no_cross_test_cache
):
    from duckduckgo_search import DDGS
    from core import commands

    def forbidden(*args, **kwargs):
        pytest.fail("Private/local source terms were sent to the public web.")

    monkeypatch.setattr(DDGS, "news", forbidden)
    monkeypatch.setattr(DDGS, "text", forbidden)
    monkeypatch.setattr(research, "_google_news", forbidden)
    monkeypatch.setattr(commands, "_bing_search", forbidden)
    assert "nenhuma consulta pública" in research.search_news(private_query, today=TODAY)
    assert "nenhuma consulta pública" in commands.pesquisar_web(private_query)


def test_normal_web_chat_shows_cached_news_without_loading_gguf(
    monkeypatch, news_provider, no_cross_test_cache, tmp_path
):
    import time
    from core.chat_service import ChatCoordinator
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.customer.local_offline_required = False
    monkeypatch.setattr(policy, "get_settings", lambda: settings)
    # News source fixtures are timestamped with the pinned test date, so
    # control the calendar window when the normal Web chat invokes search.
    real_news = research.search_news

    def dated_news(query):
        return real_news(query, today=TODAY)

    monkeypatch.setattr(research, "search_news", dated_news)
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda *_: pytest.fail("Chat normal should not load GGUF"),
    )

    def send():
        job = coordinator.submit(
            message="liste as notícias de IA desta semana",
            agent_mode="assistente",
            source="web",
        )
        expires = time.monotonic() + 10
        while time.monotonic() < expires:
            job = coordinator.get_job(job["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "completed", job
        assert job["timings"]["model_state"] == "not_used"
        return job["response"]

    try:
        first = send()
        second = send()
        assert "Consulta realizada" in first
        assert "cache local" in second
        assert "[Fonte](https://example.org/a)" in second
        assert len(news_provider[0]) == 1
    finally:
        coordinator.shutdown()
