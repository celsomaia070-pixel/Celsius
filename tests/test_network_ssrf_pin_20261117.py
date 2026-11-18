"""Regression probes for rebinding, egress controls and TLS host preservation."""

from __future__ import annotations

import socket
import urllib.request
from unittest.mock import Mock

import pytest

from core import network_security as policy


def _ip_result(address: str, port: int = 443):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    return [(family, socket.SOCK_STREAM, 6, "", (address, port))]


@pytest.mark.parametrize("private", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1"])
def test_dns_rebinding_between_validation_and_connect_fails_closed(monkeypatch, private):
    answers = iter([_ip_result("93.184.216.34"), _ip_result(private)])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_kw: next(answers))
    created = Mock(side_effect=AssertionError("must not create a private socket"))
    monkeypatch.setattr(socket, "socket", created)
    assert policy.validate_public_http_url("https://example.test/path")
    with pytest.raises(policy.UnsafeNetworkTargetError):
        policy._connect_public_address(("example.test", 443), timeout=2)
    created.assert_not_called()


def test_socket_connect_uses_exact_prevalidated_sockaddr(monkeypatch):
    def resolve(host, port, **kwargs):
        assert host == "safe.example.test"
        assert kwargs["type"] == socket.SOCK_STREAM
        return _ip_result("93.184.216.34", port)

    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    fake_socket = Mock()
    make_socket = Mock(return_value=fake_socket)
    monkeypatch.setattr(socket, "socket", make_socket)
    result = policy._connect_public_address(("safe.example.test", 443), timeout=3)
    assert result is fake_socket
    fake_socket.settimeout.assert_called_once_with(3)
    fake_socket.connect.assert_called_once_with(("93.184.216.34", 443))


def test_mixed_public_private_dns_records_rejected_without_connection(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *_a, **_kw: _ip_result("93.184.216.34") + _ip_result("10.0.0.3")
    )
    make_socket = Mock()
    monkeypatch.setattr(socket, "socket", make_socket)
    with pytest.raises(policy.UnsafeNetworkTargetError):
        policy._connect_public_address(("example.test", 443))
    make_socket.assert_not_called()


def test_http_https_handlers_keep_original_hostname_for_host_and_tls():
    http = policy._PublicHTTPConnection("www.example.org", timeout=3)
    https = policy._PublicHTTPSConnection("www.example.org", timeout=3)
    assert http.host == https.host == "www.example.org"
    assert https._context.check_hostname
    assert http._create_connection is policy._connect_public_address
    assert https._create_connection is policy._connect_public_address


def test_safe_opener_rejects_environment_proxy(monkeypatch):
    captured = {}

    def build(*handlers):
        captured["handlers"] = handlers
        result = Mock()
        result.open.return_value = "response"
        return result

    monkeypatch.setattr(urllib.request, "build_opener", build)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_kw: _ip_result("93.184.216.34"))
    req = urllib.request.Request("https://example.test/article")
    assert policy.open_public_http(req, timeout=5) == "response"
    assert any(
        isinstance(handler, urllib.request.ProxyHandler) and not handler.proxies
        for handler in captured["handlers"]
    )
    assert any(isinstance(handler, policy._PublicHTTPSHandler) for handler in captured["handlers"])


def test_redirect_to_metadata_host_is_rejected(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_kw: _ip_result("169.254.169.254"))
    with pytest.raises(policy.UnsafeNetworkTargetError):
        policy._PublicRedirect().redirect_request(
            urllib.request.Request("https://example.test"),
            None,
            302,
            "Found",
            {},
            "http://metadata.example.test/latest",
        )
