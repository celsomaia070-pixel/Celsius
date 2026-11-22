"""Controlled P0 regressions; no live credentials, models or customer data."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from core.settings import Settings
from core.web_api import create_app


@pytest.fixture
def workspace(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.voice.enabled = False
    settings.features.memory = False
    settings.mobile.pairing_token = "synthetic-secret-never-return"
    app = create_app(settings=settings)
    users = app.state.user_service
    admin = users.register("admin@synthetic.test", "synthetic-password")
    member = users.register("member@synthetic.test", "synthetic-password")
    headers = {
        role: {
            "Authorization": f"Bearer {users.authenticate(user.email, 'synthetic-password').access_token}"
        }
        for role, user in (("admin", admin), ("member", member))
    }
    return app, settings, headers


@pytest.mark.parametrize("role", ["admin", "member"])
def test_settings_never_return_mobile_bearer(workspace, role):
    app, settings, headers = workspace
    with TestClient(app) as client:
        response = client.get("/api/v1/settings", headers=headers[role])
    assert response.status_code == 200
    assert settings.mobile.pairing_token not in response.text
    assert response.json()["mobile"]["pairing_token"] == ""


@pytest.mark.parametrize(
    "path,method",
    [
        ("/api/v1/mobile/pairing", "GET"),
        ("/api/v1/mobile/restart", "POST"),
        ("/api/v1/mobile/token/regenerate", "POST"),
        ("/mobile", "GET"),
    ],
)
def test_member_cannot_pair_restart_or_rotate(workspace, path, method):
    app, _, headers = workspace
    app.state.ensure_mobile_access = Mock(
        return_value=SimpleNamespace(
            url="https://127.0.0.1:8787/?pair=synthetic-once",
            use_https=True,
            port=8787,
        )
    )
    with TestClient(app) as client:
        response = client.request(method, path, headers=headers["member"], follow_redirects=False)
    assert response.status_code == 403
    app.state.ensure_mobile_access.assert_not_called()


def test_admin_settings_roundtrip_keeps_hidden_token(workspace):
    app, settings, headers = workspace
    original = settings.mobile.pairing_token
    with TestClient(app) as client:
        payload = client.get("/api/v1/settings", headers=headers["admin"]).json()
        payload["mobile"]["pairing_token"] = ""
        response = client.put("/api/v1/settings", headers=headers["admin"], json=payload)
    assert response.status_code == 200
    assert settings.mobile.pairing_token == original


def test_effective_executor_rechecks_bound_mode(monkeypatch):
    from ai import tools
    from core.module_access_context import bind_agent_mode

    target = Mock(return_value="must never execute")
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: SimpleNamespace(funcao=target))
    monkeypatch.setattr(tools, "_validate_tool_args", lambda *_: (True, ""))
    with bind_agent_mode("assistente"):
        result = tools.executar_ferramenta("executar_codigo", {"codigo": "synthetic"})
    assert not result.ok
    target.assert_not_called()


def test_effective_executor_keeps_allowed_local_read(monkeypatch):
    from ai import tools
    from core.module_access_context import bind_agent_mode

    target = Mock(return_value="synthetic inventory")
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: SimpleNamespace(funcao=target))
    monkeypatch.setattr(tools, "_validate_tool_args", lambda *_: (True, ""))
    with bind_agent_mode("assistente"):
        result = tools.executar_ferramenta("listar_estoque", {})
    assert result.ok
    target.assert_called_once_with()


def test_administrator_can_still_pair(workspace):
    app, _, headers = workspace
    companion = SimpleNamespace(
        url="https://127.0.0.1:8787/?pair=synthetic-once",
        use_https=True,
        port=8787,
    )
    app.state.ensure_mobile_access = Mock(return_value=companion)
    with TestClient(app) as client:
        response = client.get("/api/v1/mobile/pairing", headers=headers["admin"])
    assert response.status_code == 200
    assert response.json()["url"] == companion.url
    app.state.ensure_mobile_access.assert_called_once_with(allow_lan=True)


def test_rotation_replaces_even_fresh_token_and_revokes_sessions(workspace):
    from core.mobile_access import MobileAccessServer

    app, settings, headers = workspace
    original = settings.mobile.pairing_token
    server = MobileAccessServer("127.0.0.1", 0, original, lambda *_: None)
    app.state.mobile_server = server
    mobile_code = server.pairing_code
    mobile_session = server._exchange_pairing_code(mobile_code)
    unused_mobile_code = server.pairing_code
    admin = app.state.user_service.validate_token(headers["admin"]["Authorization"][7:])
    browser_code = app.state.browser_sessions.issue_pairing_code(
        owner_id=admin.id, auth_version=admin.auth_version
    )
    browser_session = app.state.browser_sessions.issue_session(
        owner_id=admin.id, auth_version=admin.auth_version
    )
    assert server._valid_session(mobile_session)
    with TestClient(app) as client:
        response = client.post("/api/v1/mobile/token/regenerate", headers=headers["admin"])
    assert response.status_code == 200
    assert settings.mobile.pairing_token != original
    assert settings.mobile.pairing_token not in response.text
    assert app.state.access_token == server.token == settings.mobile.pairing_token
    assert not server._valid_session(mobile_session)
    assert not server._exchange_pairing_code(unused_mobile_code)
    assert not app.state.browser_sessions.is_valid(browser_session)
    assert not app.state.browser_sessions.exchange_pairing_code(browser_code)
    assert server._exchange_pairing_code(server.pairing_code)


def test_settings_reject_token_injection_before_mutation(workspace):
    app, settings, headers = workspace
    original = settings.mobile.pairing_token
    company = settings.customer.company_name
    with TestClient(app) as client:
        payload = client.get("/api/v1/settings", headers=headers["admin"]).json()
        payload["mobile"]["pairing_token"] = "injected-secret"
        payload["customer"]["company_name"] = "must not persist"
        assert (
            client.put("/api/v1/settings", headers=headers["admin"], json=payload).status_code
            == 422
        )
    assert settings.mobile.pairing_token == original
    assert settings.customer.company_name == company


def test_selected_work_modes_keep_their_authorized_union(monkeypatch):
    from ai import tools
    from core.module_access_context import bind_agent_mode

    target = Mock(return_value="synthetic developer result")
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: SimpleNamespace(funcao=target))
    monkeypatch.setattr(tools, "_validate_tool_args", lambda *_: (True, ""))
    with bind_agent_mode("assistente", work_agents=("assistente", "desenvolvedor")):
        result = tools.executar_ferramenta("executar_codigo", {"codigo": "synthetic"})
    assert not result.ok
    assert result.error.code.value == "approval_required"
    target.assert_not_called()


def test_sensitive_execution_requests_approval_by_default(monkeypatch):
    from ai import tools
    from core.module_access_context import bind_agent_mode

    target = Mock(return_value="must not mutate")
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: SimpleNamespace(funcao=target))
    monkeypatch.setattr(tools, "_validate_tool_args", lambda *_: (True, ""))
    with bind_agent_mode("executor"):
        result = tools.executar_ferramenta(
            "saida_estoque", {"item_id": "synthetic", "quantidade": 1}
        )
    assert not result.ok
    assert result.error.code.value == "approval_required"
    target.assert_not_called()


def test_validated_approval_consumer_can_execute_legitimate_effect(monkeypatch):
    from ai import tools
    from core.module_access_context import bind_agent_mode

    target = Mock(return_value="synthetic effect")
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: SimpleNamespace(funcao=target))
    monkeypatch.setattr(tools, "_validate_tool_args", lambda *_: (True, ""))
    with bind_agent_mode("executor"):
        result = tools.executar_ferramenta(
            "saida_estoque",
            {"item_id": "synthetic", "quantidade": 1},
            require_approval=False,
        )
    assert result.ok
    target.assert_called_once_with(item_id="synthetic", quantidade=1)


def test_failed_rotation_does_not_revoke_or_replace_active_credentials(workspace, monkeypatch):
    app, settings, headers = workspace
    original = settings.mobile.pairing_token
    admin = app.state.user_service.validate_token(headers["admin"]["Authorization"][7:])
    session = app.state.browser_sessions.issue_session(
        owner_id=admin.id, auth_version=admin.auth_version
    )
    monkeypatch.setattr(
        type(settings), "save_local_preferences", Mock(side_effect=OSError("synthetic"))
    )
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/v1/mobile/token/regenerate", headers=headers["admin"])
    assert response.status_code == 500
    assert settings.mobile.pairing_token == original
    assert app.state.access_token == original
    assert app.state.browser_sessions.is_valid(session)
