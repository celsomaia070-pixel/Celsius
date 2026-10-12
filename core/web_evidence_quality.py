"""Conservative checks for public research source references (E6.4).

No DNS or network requests. A link alone never proves a claim or a read.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

_MARKER = re.compile(r"(?m)^\[FONTE_WEB\](?:[ \t]|$)")
_LINK = re.compile(r"(?m)^URL:\s*(https?://[^\s<>]+)\s*$", re.I)
_LOCAL_SUFFIXES = (".local", ".internal", ".localhost", ".test", ".invalid")


def acceptable_source_url(value: str) -> bool:
    url = str(value or "").strip()
    if not url or len(url) > 2048 or any(ord(c) < 33 for c in url):
        return False
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").strip(".").casefold()
        port = parsed.port
    except ValueError:
        return False
    if (
        parsed.scheme not in {"http", "https"}
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or port not in {None, 80, 443}
        or host in {"localhost", "local", "internal"}
        or host.endswith(_LOCAL_SUFFIXES)
        or "." not in host
    ):
        return False
    # Numeric and alternate hexadecimal/octal IPv4 notations can resolve
    # to loopback even when ipaddress does not recognize their spelling.
    if re.fullmatch(r"[0-9a-fx.]+", host) and re.search(r"\d", host):
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return False
    else:
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return True
    return ip.is_global and not ip.is_multicast and not ip.is_unspecified


@dataclass(frozen=True)
class WebEvidenceQuality:
    valid_urls: tuple[str, ...]
    independent_hosts: int
    discarded: int

    @property
    def usable(self) -> bool:
        return bool(self.valid_urls)

    @property
    def note(self) -> str:
        if not self.usable:
            return (
                "Evidências insuficientes: nenhum resultado com bloco de fonte "
                "e URL pública válida. Não conclua fatos atuais deste retorno."
            )
        if self.independent_hosts < 2:
            return (
                "Cobertura limitada: apenas uma origem pública identificada; "
                "não há confirmação independente. Links e resumos não "
                "comprovam leitura integral dos artigos."
            )
        return (
            f"Foram identificadas {self.independent_hosts} origens de links distintas. "
            "Origens distintas não comprovam veracidade; títulos e resumos "
            "não substituem leitura integral."
        )


def assess_web_evidence(payload: object) -> WebEvidenceQuality:
    """Only dedicated source blocks count, not URLs in error or generic text."""
    blocks = _MARKER.split(str(payload or ""))
    if len(blocks) < 2:
        return WebEvidenceQuality((), 0, 0)
    urls = []
    seen = set()
    hosts = set()
    discarded = 0
    for block in blocks[1:]:
        lines = block.strip().splitlines()
        link = _LINK.search(block)
        content = [
            s.strip() for s in lines if s.strip() and not s.lstrip().lower().startswith("url:")
        ]
        if link and content and acceptable_source_url(link.group(1)):
            url = link.group(1)
            if url not in seen:
                seen.add(url)
                urls.append(url)
                hosts.add((urlsplit(url).hostname or "").casefold())
        else:
            discarded += 1
    return WebEvidenceQuality(tuple(urls), len(hosts), discarded)
