"""E6.7 read-only live public-research acceptance smoke (explicit opt-in).

Usage: python scripts/smoke_public_research_e67.py --online
Only public destinations; no personal documents, WhatsApp messages or GGUF.
"""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from core import research_network_policy, web_research
from core.chat_service import ChatCoordinator
from core.settings import Settings
from core.web_api.events import EventHub


def _timed_probe(fn):
    start = time.monotonic()
    try:
        result = fn()
    except Exception as error:
        result = {"ok": False, "error_type": type(error).__name__}
    result["duration_seconds"] = round(time.monotonic() - start, 2)
    return result


def _normal_chat(settings):
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda *_: (_ for _ in ()).throw(
            AssertionError("Pesquisa simples nunca deve carregar o modelo.")
        ),
    )
    try:
        job = coordinator.submit(
            message="liste noticias de inteligencia artificial desta semana",
            agent_mode="assistente",
            source="web",
        )
        start = time.monotonic()
        while time.monotonic() - start < 25:
            job = coordinator.get_job(job["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.02)
        response = str(job.get("response") or "")
        model_state = (job.get("timings") or {}).get("model_state")
        source_links = response.count("[Fonte](")
        return {
            "ok": job["status"] == "completed" and model_state == "not_used" and source_links > 0,
            "job_status": job["status"],
            "model_state": model_state,
            "source_links": source_links,
            "reported_unavailable": "Não foi possível consultar as fontes" in response,
        }
    finally:
        coordinator.shutdown()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--online",
        action="store_true",
        help="Permitir consultas apenas a fontes públicas nesta execução isolada.",
    )
    args = parser.parse_args()
    if not args.online:
        parser.error("Execução online exige --online; nenhum acesso externo foi realizado.")

    with tempfile.TemporaryDirectory(prefix="celsius-e67-") as temporary:
        settings = Settings(
            _env_file=None,
            base_dir=Path(temporary),
            data_dir=Path(temporary) / "data",
        )
        settings.customer.local_offline_required = False
        settings.features.memory = False
        # Process-local test scope: never touch the user's offline preference or data.
        original_get_settings = research_network_policy.get_settings
        research_network_policy.get_settings = lambda: settings
        web_research._NEWS_EVIDENCE_CACHE.clear()
        try:

            def static_page():
                url, payload = web_research.fetch_public(
                    "https://example.com/", timeout=6, max_bytes=100_000
                )
                return {"ok": url.startswith("https://example.com/"), "bytes": len(payload)}

            def rss():
                rows = web_research._google_news(
                    "inteligencia artificial",
                    date.today() - timedelta(days=7),
                    date.today() + timedelta(days=1),
                )
                dated = sum(
                    bool(web_research._publication_date(row.get("date", ""))) for row in rows
                )
                return {"ok": dated > 0, "items": len(rows), "dated_items": dated}

            report = {
                "static_https": _timed_probe(static_page),
                "google_news_rss": _timed_probe(rss),
                "normal_web_chat": _timed_probe(lambda: _normal_chat(settings)),
            }
        finally:
            research_network_policy.get_settings = original_get_settings
        report["all_passed"] = all(item["ok"] for item in report.values())
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
