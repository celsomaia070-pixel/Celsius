"""E6.4 — public-source sufficiency, URLs and user-facing uncertainty."""

from datetime import date
from types import SimpleNamespace

import pytest

from ai.task_runtime import _has_verifiable_web_evidence
from core import research_network_policy as policy
from core import web_research as research
from core.web_evidence_quality import acceptable_source_url, assess_web_evidence


@pytest.fixture(autouse=True)
def research_allowed(monkeypatch):
    monkeypatch.setattr(
        policy,
        "get_settings",
        lambda: SimpleNamespace(customer=SimpleNamespace(local_offline_required=False)),
    )
    research._NEWS_EVIDENCE_CACHE.clear()
    yield
    research._NEWS_EVIDENCE_CACHE.clear()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/secret",
        "http://10.2.3.4/x",
        "http://localhost/settings",
        "http://server.internal/a",
        "https://user:pass@public.example.org/a",
        "file:///secret",
        "https://example.org:9999/page",
        "http://[::1]/local",
        "https://foo.invalid/path",
    ],
)
def test_reject_unsafe_source_urls_without_dns(url, monkeypatch):
    import socket

    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("DNS called"))
    assert not acceptable_source_url(url)


def test_syntactically_public_url_never_implies_reachable_or_truthful():
    assert acceptable_source_url("https://example.org/research")
    assert not assess_web_evidence(
        "Erro na pesquisa: endpoint https://example.org/research indisponível"
    ).usable
    assert not _has_verifiable_web_evidence("Timeout da rede: https://example.org/report")


@pytest.mark.parametrize(
    "bad",
    [
        "[FONTE_WEB] notícia qualquer\nURL: https://127.0.0.1/internal",
        "[FONTE_WEB] notícia qualquer\nURL: https://user:pass@example.org/private",
        "[FONTE_WEB] notícia qualquer\nURL: https://foo.invalid/a",
        "[FONTE_WEB] URL: https://example.org/no-evidence",
    ],
)
def test_empty_or_invalid_reference_cannot_complete_research(bad):
    assert not assess_web_evidence(bad).usable
    assert not _has_verifiable_web_evidence(bad)


def test_single_source_requires_uncertainty_instead_of_consensus():
    evidence = (
        "[FONTE_WEB] Fonte única\nPublicada em: 2026-10-12\n"
        "Fonte: Veículo A\nResumo: Informação recebida\n"
        "URL: https://example.org/news"
    )
    quality = assess_web_evidence(evidence)
    assert quality.usable and quality.independent_hosts == 1
    assert "não há confirmação independente" in quality.note
    digest = research.news_digest(evidence)
    assert "Cobertura limitada" in digest
    assert "[Fonte](https://example.org/news)" in digest


def test_many_links_from_same_origin_not_independent_sources():
    evidence = (
        "[FONTE_WEB] Primeira\nURL: https://example.org/one\n\n"
        "[FONTE_WEB] Segunda\nURL: https://example.org/two"
    )
    quality = assess_web_evidence(evidence)
    assert len(quality.valid_urls) == 2
    assert quality.independent_hosts == 1


def test_multiple_hosts_still_does_not_claim_truth():
    evidence = (
        "[FONTE_WEB] A\nURL: https://alpha.example.org/a\n\n"
        "[FONTE_WEB] B\nURL: https://beta.example.org/b"
    )
    quality = assess_web_evidence(evidence)
    assert quality.independent_hosts == 2
    assert "não comprovam veracidade" in quality.note


def test_invalid_link_in_digest_removed_not_displayed():
    payload = (
        "Consulta realizada em 12/10/2026 UTC.\n"
        "[FONTE_WEB] Fonte ok\nFonte: Agência\n"
        "URL: https://example.org/ok\n\n"
        "[FONTE_WEB] Link interno\nFonte: Suspeito\n"
        "URL: http://127.0.0.1/admin"
    )
    result = research.news_digest(payload)
    assert "https://example.org/ok" in result
    assert "127.0.0.1" not in result
    assert "Link interno" not in result


def test_news_ingress_rejects_unsafe_and_undated_rows(monkeypatch):
    from duckduckgo_search import DDGS

    rows = [
        {"title": "Interno", "url": "http://127.0.0.1/private", "date": "2026-10-12T12:00:00Z"},
        {"title": "Sem data", "url": "https://example.org/undated"},
        {
            "title": "Válido",
            "url": "https://example.org/valid",
            "date": "2026-10-12T14:00:00Z",
            "body": "Resumo verificável",
        },
    ]
    monkeypatch.setattr(DDGS, "news", lambda *a, **k: rows)
    monkeypatch.setattr(research, "_google_news", lambda *a: [])
    result = research.search_news("notícias desta semana", today=date(2026, 10, 12))
    assert "https://example.org/valid" in result
    assert "127.0.0.1" not in result
    assert "example.org/undated" not in result
    assert "Cobertura limitada" in research.news_digest(result)


def test_public_web_search_only_returns_acceptable_source_links(monkeypatch):
    from duckduckgo_search import DDGS
    from core import commands

    monkeypatch.setattr(
        DDGS,
        "text",
        lambda *a, **k: [
            {"title": "Interno", "body": "Dados internos", "href": "http://127.0.0.1/a"},
            {"title": "Fonte pública", "body": "Trecho", "href": "https://example.org/open"},
        ],
    )
    monkeypatch.setattr(commands, "_bing_search", lambda *a: pytest.fail("fallback"))
    output = commands.pesquisar_web("pesquise serviços públicos")
    assert "127.0.0.1" not in output
    assert "Fonte pública" in output
    assert "Cobertura limitada" in output
    assert "https://example.org/open" in output


def test_error_with_url_does_not_qualify_as_evidence_for_agent():
    assert not _has_verifiable_web_evidence(
        "Nenhuma fonte verificável; houve erro de conexão. URL: https://example.org/x"
    )
    assert _has_verifiable_web_evidence(
        "[FONTE_WEB] Página pesquisada\nURL: https://example.org/page"
    )


def test_news_digest_no_valid_block_refuses_to_present_fake_news():
    evidence = "[FONTE_WEB] Notícia falsa\nFonte: Duvidosa\nURL: http://localhost/private"
    result = research.news_digest(evidence)
    assert "Evidências insuficientes" in result
    assert "Notícia falsa" not in result


@pytest.mark.parametrize(
    "alias",
    [
        "http://0177.0.0.1/private",
        "http://0x7f.0x0.0x0.0x1/private",
        "http://2130706433/private",
    ],
)
def test_numeric_localhost_aliases_are_not_public_sources(alias):
    assert not acceptable_source_url(alias)


def test_normal_web_chat_does_not_render_invalid_source_as_news(tmp_path, monkeypatch):
    import time

    import ai.react as react
    from core.chat_service import ChatCoordinator
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.customer.local_offline_required = False
    monkeypatch.setattr(
        research,
        "search_news",
        lambda query: (
            "Consulta realizada em 12/10/2026 UTC.\n"
            "[FONTE_WEB] Manchete inventada\n"
            "Fonte: Não confirmada\nURL: http://127.0.0.1/internal"
        ),
    )
    monkeypatch.setattr(react, "get_multi_model_manager", lambda: pytest.fail("GGUF loaded"))
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda *_: pytest.fail("Model loaded"),
    )
    try:
        job = coordinator.submit(
            message="liste as notícias de IA desta semana", agent_mode="assistente", source="web"
        )
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            job = coordinator.get_job(job["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "completed", job
        assert job["timings"]["model_state"] == "not_used"
        assert "Evidências insuficientes" in job["response"]
        assert "Manchete inventada" not in job["response"]
        assert "127.0.0.1" not in job["response"]
    finally:
        coordinator.shutdown()
