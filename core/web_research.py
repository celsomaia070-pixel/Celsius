"""Explicit web research with dated news and bounded, public-only retrieval."""

from __future__ import annotations

import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from itertools import islice

from core.message_intent import classify_intent, has_local_source, normalize_text, strip_task_prefix
from core.network_security import validate_public_http_url
from core.operation_control import check_control
from core.research_evidence_cache import VerifiedNewsCache
from core.resource_access import current_principal
from core.web_evidence_quality import acceptable_source_url, assess_web_evidence
from core.web_rss_safety import MAX_RSS_BYTES, parse_public_news_rss

# In-memory only. No private records and no stale response after the deadline.
_NEWS_EVIDENCE_CACHE = VerifiedNewsCache(ttl_seconds=120, max_entries=64)


def is_web_lookup(text: str) -> bool:
    words = normalize_text(text)
    if not classify_intent(text).operational:
        return False
    if has_local_source(text):
        return False
    if re.search(r"\b(?:informacoes atuais|mercado atual|webhook)\b", words) and not re.search(
        r"\b(?:estoque|inventario|meus?|minhas?|clientes?|fornecedores?|documentos?|anexos?)\b",
        words,
    ):
        return True
    if re.search(r"\b(?:noticias?|internet|web|previsao|meteorolog\w*|cotacao|clima)\b", words):
        return True
    return bool(re.search(r"\bpesquis\w*\b", words)) and not bool(
        re.search(
            r"\b(?:estoque|inventario|meus?|minhas?|clientes?|fornecedores?|base|documentos?|anexos?)\b",
            words,
        )
    )


def news_window(text: str, today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    words = normalize_text(text)
    monday = today - timedelta(days=today.weekday())
    if "semana passada" in words or "ultima semana" in words:
        return monday - timedelta(days=7), monday
    if "desta semana" in words or "essa semana" in words or "esta semana" in words:
        return monday, today + timedelta(days=1)
    days = re.search(r"ultimos (\d+) dias", words)
    return today - timedelta(days=min(int(days[1]), 90) if days else 7), today + timedelta(days=1)


def search_topic(text: str) -> str:
    words = normalize_text(strip_task_prefix(text))
    match = re.search(
        r"\bnoticias?\s+(?:(?:mais )?(?:relevantes|importantes)\s+)?(?:sobre |de |da |do )?(.+)",
        words,
    )
    if match:
        words = match[1]
    else:
        words = re.sub(
            r"^(?:pesquise|pesquisar|busque|buscar|procure|procurar) (?:na |no )?(?:web |internet )?",
            "",
            words,
        )
    words = re.sub(
        r"\b(?:desta|dessa|esta|essa|na|da)?\s*(?:semana passada|ultima semana|semana|ultimos \d+ dias)\b",
        "",
        words,
    )
    words = re.sub(
        r"\b(?:principais|mais relevantes|mais importantes|noticias|recentes)\b", "", words
    )
    words = re.sub(r"\bia\b", "inteligencia artificial", words)
    return " ".join(words.split()).strip() or "noticias"


def query_from_history(text: str, history: list[dict] | None) -> str:
    words = normalize_text(text)
    if re.search(r"\b(?:dessas noticias|essas noticias|desses resultados|dessas fontes)\b", words):
        for message in reversed(history or []):
            if message.get("role") == "user" and "noticia" in normalize_text(
                message.get("content", "")
            ):
                candidate = str(message.get("content", ""))
                if candidate != text and not re.search(
                    r"\b(?:dessas|essas) noticias\b", normalize_text(candidate)
                ):
                    return candidate
    return text


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_html(text: str) -> str:
    parser = _Text()
    parser.feed(str(text or ""))
    return " ".join(" ".join(parser.parts).split())


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_public_http_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public(url: str, *, timeout: int = 8, max_bytes: int = 2_000_000) -> tuple[str, bytes]:
    from core.research_network_policy import require_public_research

    require_public_research()
    check_control()
    if not isinstance(timeout, (int, float)) or not 1 <= timeout <= 30:
        raise ValueError("Timeout de pesquisa fora dos limites permitidos.")
    if not isinstance(max_bytes, int) or not 1 <= max_bytes <= 2_000_000:
        raise ValueError("Tamanho de leitura web fora dos limites permitidos.")
    url = validate_public_http_url(url)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 CelsiusResearch/1.0"})
    with urllib.request.build_opener(_SafeRedirect()).open(request, timeout=timeout) as response:
        payload = response.read(max_bytes + 1)
        if len(payload) > max_bytes:
            raise ValueError("Conteúdo web excede o limite de leitura.")
        final_url = validate_public_http_url(response.geturl())
    check_control()
    return final_url, payload


def _google_news(topic: str, start: date, end: date) -> list[dict]:
    query = f"{topic} after:{start.isoformat()} before:{end.isoformat()}"
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"}
    )
    _, payload = fetch_public(url, timeout=8, max_bytes=MAX_RSS_BYTES)
    check_control()
    return parse_public_news_rss(payload)


def _publication_date(value: str) -> datetime | None:
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        try:
            result = parsedate_to_datetime(str(value))
        except (ValueError, TypeError):
            return None
    return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result


def search_news(query: str, *, today: date | None = None) -> str:
    from duckduckgo_search import DDGS

    from core.research_network_policy import OFFLINE_RESEARCH_MESSAGE, public_research_allowed

    check_control()
    if not public_research_allowed():
        return OFFLINE_RESEARCH_MESSAGE
    if has_local_source(query):
        return (
            "Esta pesquisa menciona fontes locais ou privadas. "
            "Use o módulo autorizado do Celsius; nenhuma consulta pública foi realizada."
        )
    start, end = news_window(query, today)
    topic = search_topic(query)
    cache_key = (
        current_principal().id,
        normalize_text(query),
        topic,
        start.isoformat(),
        end.isoformat(),
    )
    if not has_local_source(query):
        cached = _NEWS_EVIDENCE_CACHE.get(cache_key)
        if cached is not None:
            check_control()
            return (
                "Resultado reutilizado do cache local, sem nova consulta à internet. "
                f"Obtido em {cached.fetched_at:%d/%m/%Y %H:%M:%S} UTC; "
                f"validade do cache até {cached.expires_at:%d/%m/%Y %H:%M:%S} UTC. "
                "A validade do cache não comprova que a notícia continua atual.\n" + cached.evidence
            )
    rows = []
    successful_providers = 0
    failed_providers = []
    try:
        age = ((today or date.today()) - start).days
        period = "w" if age <= 7 else "m" if age <= 30 else "y"
        candidate_rows = list(
            islice(
                DDGS(timeout=8).news(topic, region="br-pt", timelimit=period, max_results=12), 12
            )
        )
        if any(not isinstance(row, dict) for row in candidate_rows):
            raise ValueError("Resposta inválida do provedor de notícias.")
        rows = candidate_rows
        successful_providers += 1
    except Exception:
        rows = []
        check_control()
        failed_providers.append("DuckDuckGo")
    check_control()
    accepted = _dated_news(rows, start, end)
    if len(accepted) < 3:
        try:
            accepted.extend(_dated_news(_google_news(topic, start, end), start, end))
            successful_providers += 1
        except (OSError, ValueError, ET.ParseError):
            check_control()
            failed_providers.append("Google Notícias")
    unique = []
    seen = set()
    sources: dict[str, int] = {}
    priority_words = {
        "modelo",
        "pesquisa",
        "lancamento",
        "regulacao",
        "investimento",
        "bilhoes",
        "data center",
        "chips",
        "seguranca",
        "openai",
        "google",
    }

    def priority(row):
        headline = normalize_text(row["title"])
        return sum(word in headline for word in priority_words)

    for row in sorted(accepted, key=priority, reverse=True):
        headline = normalize_text(row["title"])
        source = row["source"] or urllib.parse.urlparse(row["url"]).netloc
        if row["url"] in seen or headline in seen or sources.get(source, 0) >= 2:
            continue
        seen.add(row["url"])
        seen.add(headline)
        sources[source] = sources.get(source, 0) + 1
        unique.append(row)
        if len(unique) >= 8:
            break
    if not unique:
        if not successful_providers:
            return (
                "Não foi possível consultar as fontes de notícias: os provedores "
                "estão indisponíveis ou houve falha de conexão. "
                "Nenhuma notícia foi verificada; tente novamente quando houver acesso. "
                "Não substitua por informações supostas ou pelo conhecimento do modelo."
            )
        return (
            f"Nenhuma notícia com data verificável foi encontrada entre {start:%d/%m/%Y} "
            f"e {end - timedelta(days=1):%d/%m/%Y}. Não substitua por notícias fora desse período."
        )
    lines = [
        f"Recorte verificado: {start:%d/%m/%Y} a {end - timedelta(days=1):%d/%m/%Y}.",
        "Evidência: títulos, datas e resumos do serviço de notícias; artigos completos não foram lidos.",
    ]
    if failed_providers:
        lines.append(
            "Cobertura parcial: "
            + ", ".join(failed_providers)
            + " indisponível(is); não foi possível conferir esse(s) provedor(es)."
        )
    for row in unique:
        lines.append(
            f"[FONTE_WEB] {row['title']}\nPublicada em: {row['published'].isoformat()}\n"
            f"Fonte: {row['source']}\nResumo: {row['body']}\nURL: {row['url']}"
        )
    evidence = "\n\n".join(lines)
    check_control()
    if not failed_providers and not has_local_source(query) and len(evidence) <= 50_000:
        cached = _NEWS_EVIDENCE_CACHE.put(cache_key, evidence)
        consulted_at = cached.fetched_at
    else:
        consulted_at = datetime.now(timezone.utc)
    return (
        f"Consulta realizada em {consulted_at:%d/%m/%Y %H:%M:%S} UTC. "
        "As publicações podem ter sido alteradas desde a consulta; "
        "data de publicação e data de consulta são distintas.\n" + evidence
    )


def news_digest(evidence: str) -> str:
    if "[FONTE_WEB]" not in evidence:
        return evidence
    header, *blocks = evidence.split("[FONTE_WEB] ")
    quality = assess_web_evidence(evidence)
    if not quality.usable:
        return quality.note
    parts = [
        "**Notícias encontradas**",
        header.strip(),
        quality.note,
        "Seleção por potencial impacto em tecnologia, pesquisa, investimento e regulação; até duas notícias por fonte.",
    ]
    for index, block in enumerate(blocks, 1):
        lines = block.strip().splitlines()
        values = dict(line.split(": ", 1) for line in lines[1:] if ": " in line)
        url = values.get("URL", "")
        if not lines or url not in quality.valid_urls:
            continue
        title = lines[0].replace("[", "(").replace("]", ")")
        parts.append(
            f"{index}. **{title}**\n"
            f"{values.get('Fonte', '')} — {values.get('Publicada em', '')[:10]}\n"
            f"{values.get('Resumo', '')}\n[Fonte]({url})"
        )
    return "\n\n".join(parts)


def _dated_news(rows: list[dict], start: date, end: date) -> list[dict]:
    accepted = []
    for row in rows:
        published = _publication_date(row.get("date", ""))
        url = str(row.get("url", row.get("href", "")))
        if not published or not start <= published.date() < end or not acceptable_source_url(url):
            continue
        title = clean_html(row.get("title", ""))
        if not title:
            continue
        accepted.append(
            {
                "title": title,
                "url": url,
                "published": published,
                "source": clean_html(row.get("source", "")),
                "body": clean_html(row.get("body", ""))[:550],
            }
        )
    return accepted
