"""E6.6: bounded RSS parsing and resilient news-provider failures, offline tests."""

from datetime import date
from types import SimpleNamespace
import xml.etree.ElementTree as ET

import pytest

from core import research_network_policy as policy
from core import web_research as research
from core import web_rss_safety as safe


@pytest.fixture(autouse=True)
def enabled_public_research(monkeypatch):
    research._NEWS_EVIDENCE_CACHE.clear()
    monkeypatch.setattr(
        policy,
        "get_settings",
        lambda: SimpleNamespace(customer=SimpleNamespace(local_offline_required=False)),
    )


def rss(items: str) -> bytes:
    return (
        "<?xml version='1.0'?><rss version='2.0'><channel>"
        "<title>Notícias públicas</title>" + items + "</channel></rss>"
    ).encode()


def item(title="Pesquisa publicada", url="https://example.org/a") -> str:
    return (
        f"<item><title>{title}</title><link>{url}</link>"
        "<pubDate>Mon, 12 Oct 2026 12:00:00 GMT</pubDate>"
        "<description>Resumo público</description>"
        "<source>Jornal científico</source></item>"
    )


def test_valid_rss_returns_bounded_source_metadata():
    parsed = safe.parse_public_news_rss(rss(item()))
    assert len(parsed) == 1
    assert parsed[0]["url"] == "https://example.org/a"
    assert parsed[0]["source"] == "Jornal científico"
    assert parsed[0]["date"].startswith("Mon, 12 Oct")


def test_news_reader_passes_size_timeout_and_does_not_fetch_twice(monkeypatch):
    calls = []

    def fake_fetch(url, **kwargs):
        calls.append((url, kwargs))
        return url, rss(item())

    monkeypatch.setattr(research, "fetch_public", fake_fetch)
    parsed = research._google_news(
        "inteligência artificial", date(2026, 10, 12), date(2026, 10, 13)
    )
    assert parsed[0]["title"] == "Pesquisa publicada"
    assert len(calls) == 1
    assert calls[0][1] == {"timeout": 8, "max_bytes": safe.MAX_RSS_BYTES}
    assert "news.google.com" in calls[0][0]


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"<html><body>error</body></html>",
        b"<rss><channel>",
        b"<rss/>",
        b"<?xml version='1.0'?><!DOCTYPE rss [<!ENTITY x 'B'>]>"
        b"<rss><channel><item><title>&x;</title></item></channel></rss>",
        b"<!DOCTYPE rss SYSTEM 'file:///C:/private'><rss><channel/></rss>",
        b"<!EnTiTy secret SYSTEM 'http://127.0.0.1/admin'><rss><channel/></rss>",
    ],
)
def test_rejects_empty_malformed_unexpected_or_declared_entities(payload):
    with pytest.raises((ValueError, ET.ParseError)):
        safe.parse_public_news_rss(payload)


def test_rejects_large_feed_without_parsing(monkeypatch):
    def bad_parse(_):
        pytest.fail("Oversized RSS must not be parsed")

    monkeypatch.setattr(safe.ET, "fromstring", bad_parse)
    with pytest.raises(ValueError, match="limite"):
        safe.parse_public_news_rss(b"x" * (safe.MAX_RSS_BYTES + 1))


def test_feed_element_limit_rejects_xml_structure_bomb():
    feed = rss("<unused/>" * (safe.MAX_RSS_ELEMENTS + 1))
    with pytest.raises(ValueError, match="Estrutura"):
        safe.parse_public_news_rss(feed)


def test_feed_depth_limit_rejects_nested_xml():
    depth = safe.MAX_RSS_DEPTH + 2
    data = rss("<node>" * depth + "</node>" * depth)
    with pytest.raises(ValueError, match="Estrutura"):
        safe.parse_public_news_rss(data)


def test_feed_only_reads_first_thirty_items():
    data = rss("".join(item(f"Notícia número {i}") for i in range(42)))
    parsed = safe.parse_public_news_rss(data)
    assert len(parsed) == 30
    assert parsed[-1]["title"] == "Notícia número 29"


def test_invalid_news_feed_does_not_become_fake_empty_result(monkeypatch):
    from duckduckgo_search import DDGS

    monkeypatch.setattr(DDGS, "news", lambda *a, **kw: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(
        research,
        "fetch_public",
        lambda *a, **kw: ("https://news.google.com/rss/", rss("<node>" * 35 + "</node>" * 35)),
    )
    result = research.search_news("notícias de IA desta semana", today=date(2026, 10, 12))
    assert "Não foi possível consultar as fontes" in result
    assert "Nenhuma notícia foi verificada" in result
    assert "[FONTE_WEB]" not in result


def test_web_fetch_rejects_bad_limits_before_dns(monkeypatch):
    monkeypatch.setattr(research, "validate_public_http_url", lambda *_: pytest.fail("DNS"))
    with pytest.raises(ValueError):
        research.fetch_public("https://example.org/", timeout=0)
    with pytest.raises(ValueError):
        research.fetch_public("https://example.org/", timeout=1000)
    with pytest.raises(ValueError):
        research.fetch_public("https://example.org/", max_bytes=5_000_000)
    with pytest.raises(ValueError):
        research.fetch_public("https://example.org/", max_bytes=-1)


def test_normal_web_chat_invalid_rss_does_not_invent_news_or_load_model(monkeypatch, tmp_path):
    import time
    from duckduckgo_search import DDGS

    from core.chat_service import ChatCoordinator
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.customer.local_offline_required = False
    monkeypatch.setattr(
        DDGS, "news", lambda *args, **kwargs: (_ for _ in ()).throw(OSError("provider unavailable"))
    )
    monkeypatch.setattr(
        research,
        "fetch_public",
        lambda *args, **kwargs: (
            "https://news.google.com/rss/",
            b"<!DOCTYPE rss><rss><channel/></rss>",
        ),
    )
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda *_: pytest.fail("No GGUF fallback is allowed"),
    )
    try:
        job = coordinator.submit(
            message="liste as notícias de IA desta semana",
            agent_mode="assistente",
            source="web",
        )
        end = time.monotonic() + 10
        while time.monotonic() < end:
            job = coordinator.get_job(job["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "completed", job
        assert "Não foi possível consultar as fontes" in job["response"]
        assert "Nenhuma notícia foi verificada" in job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert "[FONTE_WEB]" not in job["response"]
    finally:
        coordinator.shutdown()


@pytest.mark.parametrize("encoding", ["utf-16", "utf-16-le", "utf-16-be", "utf-32"])
def test_encoded_doctype_cannot_bypass_xml_declaration_check(encoding):
    document = (
        "<?xml version='1.0' encoding='UTF-16'?>"
        "<!DOCTYPE rss [<!ENTITY expanded 'untrusted'>]>"
        "<rss><channel><item><title>&expanded;</title></item></channel></rss>"
    )
    with pytest.raises((ValueError, ET.ParseError)):
        safe.parse_public_news_rss(document.encode(encoding))


def test_utf8_bom_feed_remains_supported():
    assert (
        safe.parse_public_news_rss(b"\xef\xbb\xbf" + rss(item()))[0]["title"]
        == "Pesquisa publicada"
    )
