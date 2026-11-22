"""Validação de URLs de saída usada pelo navegador e leitores multimodais."""

from __future__ import annotations

import http.client
import ipaddress
import socket
import urllib.request
from urllib.parse import urlsplit


class UnsafeNetworkTargetError(ValueError):
    """Sinaliza quando uma URL de saída alcança rede local ou privilegiada."""


def _is_public_address(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return bool(ip.is_global and not ip.is_multicast and not ip.is_unspecified)


def validate_public_http_url(url: str) -> str:
    """Permite só destinos HTTP(S) públicos e barra credenciais e DNS privado."""
    parsed = urlsplit(str(url or "").strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        raise UnsafeNetworkTargetError("Somente URLs http ou https sao permitidas.")
    if not parsed.hostname:
        raise UnsafeNetworkTargetError("A URL precisa informar um host valido.")
    if parsed.username is not None or parsed.password is not None:
        raise UnsafeNetworkTargetError("URLs com credenciais incorporadas nao sao permitidas.")

    try:
        addresses = {
            str(item[4][0])
            for item in socket.getaddrinfo(
                parsed.hostname,
                parsed.port or (443 if parsed.scheme.lower() == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        }
    except socket.gaierror as error:
        raise UnsafeNetworkTargetError(
            f"Nao foi possivel resolver o host: {parsed.hostname}"
        ) from error
    if not addresses or any(not _is_public_address(address) for address in addresses):
        raise UnsafeNetworkTargetError(
            "Acesso a enderecos locais, privados ou reservados foi bloqueado."
        )
    return parsed.geturl()


def _connect_public_address(
    endpoint: tuple[str, int],
    timeout: float | object = socket._GLOBAL_DEFAULT_TIMEOUT,
    source_address: tuple[str, int] | None = None,
) -> socket.socket:
    """Resolve and CONNECT to the same vetted DNS result, never re-resolving a hostname.

    The hostname is preserved on the HTTP Host header and TLS SNI/certificate check.
    An IP returned by DNS is used directly as a numeric sockaddr, avoiding rebinding
    between an earlier URL validation and the actual connection.
    """
    host, port = endpoint
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeNetworkTargetError("Falha ao resolver o destino publico.") from exc
    if not records or any(not _is_public_address(row[4][0]) for row in records):
        raise UnsafeNetworkTargetError("Conexao bloqueada para endereco nao publico.")
    last_error: OSError | None = None
    for family, socktype, proto, _canon, sockaddr in records:
        candidate = None
        try:
            candidate = socket.socket(family, socktype, proto)
            if timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                candidate.settimeout(timeout)
            if source_address is not None:
                candidate.bind(source_address)
            candidate.connect(sockaddr)
            return candidate
        except OSError as exc:
            last_error = exc
            if candidate is not None:
                candidate.close()
    raise OSError("Nenhum endereco publico respondeu a conexao.") from last_error


class _PinnedConnection:
    """Replace urllib's socket creation only; retain native HTTPS SNI verification."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_public_address


class _PublicHTTPConnection(_PinnedConnection, http.client.HTTPConnection):
    pass


class _PublicHTTPSConnection(_PinnedConnection, http.client.HTTPSConnection):
    pass


class _PublicHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, request):
        return self.do_open(_PublicHTTPConnection, request)


class _PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(_PublicHTTPSConnection, request, context=self._context)


class _PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_public_http_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_public_http(request: urllib.request.Request, *, timeout: float = 8):
    """Open a public HTTP URL without environment proxies or DNS rebinding.

    Redirects are validated independently; every actual connection pins a public
    DNS result to the created socket. Caller must bound response bytes and time.
    """
    validate_public_http_url(request.full_url)
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _PublicHTTPHandler(),
        _PublicHTTPSHandler(),
        _PublicRedirect(),
    )
    return opener.open(request, timeout=timeout)
