"""Defensive parsing for bounded public RSS news results.

Reject declarations/embedded entities, large payloads and deeply nested or
unexpected XML. Public RSS titles/descriptions remain untrusted text.
"""

from __future__ import annotations

import re

from defusedxml import ElementTree

# Preserve the module alias used by tests/integrations, now backed by defusedxml.
ET = ElementTree

MAX_RSS_BYTES = 512_000
MAX_RSS_ITEMS = 30
MAX_RSS_ELEMENTS = 6_000
MAX_RSS_DEPTH = 24

_UNSAFE_XML_DECLARATION = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)


def parse_public_news_rss(payload: bytes) -> list[dict[str, str]]:
    if not isinstance(payload, bytes) or not payload:
        raise ValueError("Feed RSS público vazio ou inválido.")
    if len(payload) > MAX_RSS_BYTES:
        raise ValueError("Feed RSS excede o limite de leitura.")
    # An XML declaration encoded as UTF-16 bypasses byte-level ASCII checks.
    # Google News serves UTF-8; reject other encodings and embedded NULs.
    if b"\x00" in payload:
        raise ValueError("Feed RSS usa codificação XML não permitida.")
    try:
        xml_text = payload.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("Feed RSS deve usar codificação UTF-8.") from exc
    if _UNSAFE_XML_DECLARATION.search(payload):
        raise ValueError("Feed RSS contém declaração XML não permitida.")

    root = ET.fromstring(xml_text)
    if root.tag != "rss" or root.find("./channel") is None:
        raise ValueError("Resposta XML não corresponde a feed RSS esperado.")

    # Limit nesting/element count regardless of byte length, before decoding fields.
    pending = [(root, 1)]
    count = 0
    while pending:
        element, depth = pending.pop()
        count += 1
        if count > MAX_RSS_ELEMENTS or depth > MAX_RSS_DEPTH:
            raise ValueError("Estrutura do feed RSS excede limites de segurança.")
        pending.extend((child, depth + 1) for child in element)

    rows = []
    for item in root.findall("./channel/item")[:MAX_RSS_ITEMS]:
        source = item.find("source")
        rows.append(
            {
                "title": item.findtext("title", ""),
                "url": item.findtext("link", ""),
                "body": item.findtext("description", ""),
                "date": item.findtext("pubDate", ""),
                "source": (source.text or "Google Notícias")
                if source is not None
                else "Google Notícias",
            }
        )
    return rows
