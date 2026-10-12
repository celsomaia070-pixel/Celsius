"""E6.2: public research honors the real offline preference before any I/O.

These tests never contact the internet or operate on the user's data.
"""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core import research_network_policy as policy


@pytest.fixture
def research_settings(monkeypatch):
    settings = SimpleNamespace(customer=SimpleNamespace(local_offline_required=True))
    monkeypatch.setattr(policy, "get_settings", lambda: settings)
    return settings


def forbidden(*args, **kwargs):
    pytest.fail("An offline request tried to use the external network or browser")


def test_policy_defaults_to_deny_without_opt_in(research_settings):
    assert policy.public_research_allowed() is False
    with pytest.raises(policy.ResearchOfflineError, match="offline"):
        policy.require_public_research()
    research_settings.customer.local_offline_required = False
    assert policy.public_research_allowed() is True
    policy.require_public_research()


def test_news_offline_does_not_invoke_search_providers(monkeypatch, research_settings):
    from duckduckgo_search import DDGS
    from core import web_research as research

    monkeypatch.setattr(DDGS, "news", forbidden)
    monkeypatch.setattr(research, "_google_news", forbidden)
    result = research.search_news("notícias desta semana")
    assert result == policy.OFFLINE_RESEARCH_MESSAGE
    assert "[FONTE_WEB]" not in result


def test_generic_web_and_weather_offline_do_not_contact_network(monkeypatch, research_settings):
    from duckduckgo_search import DDGS
    from core import commands

    monkeypatch.setattr(DDGS, "text", forbidden)
    monkeypatch.setattr(commands, "_bing_search", forbidden)
    monkeypatch.setattr(commands.urllib.request, "urlopen", forbidden)
    for query in ("pesquise o mercado solar hoje", "previsão do tempo em Marília"):
        assert commands.pesquisar_web(query) == policy.OFFLINE_RESEARCH_MESSAGE
    assert (
        commands._weather_forecast("previsão do tempo em Marília")
        == policy.OFFLINE_RESEARCH_MESSAGE
    )


def test_low_level_public_fetch_is_rejected_before_dns_or_url_validation(
    monkeypatch, research_settings
):
    from core import web_research as research

    monkeypatch.setattr(research, "validate_public_http_url", forbidden)
    monkeypatch.setattr(research.urllib.request, "build_opener", forbidden)
    with pytest.raises(policy.ResearchOfflineError):
        research.fetch_public("https://example.org/page")


def test_bing_fallback_is_rejected_before_open(monkeypatch, research_settings):
    from core import commands

    monkeypatch.setattr(commands.urllib.request, "urlopen", forbidden)
    with pytest.raises(policy.ResearchOfflineError):
        commands._bing_search("current technology")


def test_browser_offline_skips_breaker_and_browser_start(monkeypatch, research_settings):
    import importlib.util
    from pathlib import Path

    # Some unrelated tests replace ai.browser in sys.modules with a dummy;
    # load the actual implementation independently, as the browser suite does.
    path = Path(__file__).resolve().parents[1] / "ai/browser.py"
    spec = importlib.util.spec_from_file_location("browser_offline_e62", path)
    browser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(browser)
    monkeypatch.setattr(browser._browser_navigate_cb, "allow_request", forbidden)
    monkeypatch.setattr(browser.BrowserAgent, "start", forbidden)
    assert browser.navegar_web("https://example.org/page") == policy.OFFLINE_RESEARCH_MESSAGE


def test_google_and_legacy_news_tools_offline_do_not_call_external_path(
    monkeypatch, research_settings
):
    import ai.browser as browser
    import ai.tools as tools

    monkeypatch.setattr(browser, "navegar_web", forbidden)
    assert tools._tool_pesquisar_google("news") == policy.OFFLINE_RESEARCH_MESSAGE
    assert tools._tool_pesquisar_web("notícias atuais") == policy.OFFLINE_RESEARCH_MESSAGE
    assert tools._tool_pesquisar_noticias("notícias atuais") == policy.OFFLINE_RESEARCH_MESSAGE


def test_legacy_feed_offline_refuses_before_feedparser(monkeypatch, research_settings):
    import feedparser
    import ai.tools as tools

    monkeypatch.setattr(feedparser, "parse", forbidden)
    assert tools._get_ultimas_noticias_gerais() == policy.OFFLINE_RESEARCH_MESSAGE


def test_online_research_only_when_explicitly_permitted(monkeypatch, research_settings):
    from duckduckgo_search import DDGS
    from core import commands, web_research as research

    research_settings.customer.local_offline_required = False
    monkeypatch.setattr(
        DDGS,
        "text",
        lambda self, *args, **kwargs: [
            {
                "title": "Resultado com fonte",
                "body": "Texto curto",
                "href": "https://example.org/item",
            }
        ],
    )
    result = commands.pesquisar_web("pesquise energia solar")
    assert "[FONTE_WEB] Resultado com fonte" in result
    assert "https://example.org/item" in result

    monkeypatch.setattr(
        DDGS,
        "news",
        lambda *args, **kwargs: [
            {
                "title": "Estudo publicado",
                "date": "2026-10-12T12:00:00Z",
                "url": "https://example.org/study",
                "body": "Síntese publicada",
            }
        ],
    )
    monkeypatch.setattr(research, "_google_news", lambda *args: [])
    from datetime import date

    news = research.search_news("notícias desta semana", today=date(2026, 10, 12))
    assert "[FONTE_WEB] Estudo publicado" in news
    assert "2026-10-12" in news


def test_web_failure_never_includes_provider_exception_details(monkeypatch, research_settings):
    from duckduckgo_search import DDGS
    from core import commands

    research_settings.customer.local_offline_required = False
    monkeypatch.setattr(
        DDGS,
        "text",
        lambda *a, **k: (_ for _ in ()).throw(
            OSError("PRIVATE_HOST=192.0.2.55 TOKEN=not-a-real-token")
        ),
    )
    monkeypatch.setattr(
        commands,
        "_bing_search",
        lambda *a, **k: (_ for _ in ()).throw(TimeoutError("sensitive-route-info")),
    )
    result = commands.pesquisar_web("pesquise atualizações técnicas")
    assert "Não foi possível consultar" in result
    assert "PRIVATE_HOST" not in result
    assert "not-a-real-token" not in result
    assert "sensitive-route-info" not in result
    assert "[FONTE_WEB]" not in result


def test_weather_provider_exception_is_redacted(monkeypatch, research_settings):
    from core import commands

    research_settings.customer.local_offline_required = False
    monkeypatch.setattr(
        commands.urllib.request,
        "urlopen",
        lambda *a, **k: (_ for _ in ()).throw(OSError("private-network-secret")),
    )
    result = commands._weather_forecast("previsão do tempo em Marília")
    assert "Não foi possível consultar" in result
    assert "private-network-secret" not in result
    assert "[FONTE_WEB]" not in result


def test_normal_web_chat_offline_uses_no_gguf_or_web_connections(
    tmp_path, monkeypatch, research_settings
):
    import time
    from duckduckgo_search import DDGS

    from core.chat_service import ChatCoordinator
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.customer.local_offline_required = True
    monkeypatch.setattr(policy, "get_settings", lambda: settings)
    monkeypatch.setattr(DDGS, "news", forbidden)
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda *_: pytest.fail("O chat normal não deve carregar GGUF"),
    )
    try:
        job = coordinator.submit(
            message="liste as notícias de IA desta semana", agent_mode="assistente"
        )
        timeout = time.monotonic() + 10
        while time.monotonic() < timeout:
            job = coordinator.get_job(job["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "completed", job
        assert "modo local/offline" in job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert "[FONTE_WEB]" not in job["response"]
    finally:
        coordinator.shutdown()
