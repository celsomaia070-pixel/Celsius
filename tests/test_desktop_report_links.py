"""O link da entrega local abre apenas o relatório validado, sem navegar por texto arbitrário."""

from unittest.mock import Mock

import pytest
from PySide6.QtCore import QUrl

from core.resource_access import Principal, bind_principal
from workers.report_open_worker import ReportOpenWorker, resolve_report_link


@pytest.fixture
def report(tmp_path, monkeypatch):
    from core.settings import Settings

    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    path = settings.data_dir / "reports" / "entrega.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"%PDF-1.4\n")
    service = Mock()
    service.report_file.return_value = path
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr("core.workflows.get_workflow_service", lambda: service)
    return path, service


def test_report_link_resolves_only_its_record(report):
    path, service = report
    assert resolve_report_link("/api/v1/reports/abcd1234/download") == path
    service.report_file.assert_called_once_with("abcd1234")


@pytest.mark.parametrize(
    "link",
    [
        "file:///C:/Windows/system.ini",
        "https://example.invalid/api/v1/reports/abcd1234/download",
        "/api/v1/reports/../../secret/download",
        "/api/v1/reports/abcd1234/download?path=secret",
        "/api/v1/reports/abcd1234/download#secret",
        "javascript:alert(1)",
    ],
)
def test_untrusted_links_never_reach_file_resolution(report, link):
    path, service = report
    with pytest.raises(ValueError):
        resolve_report_link(link)
    service.report_file.assert_not_called()


@pytest.mark.parametrize("extension", [".exe", ".py", ".bat"])
def test_executables_are_not_report_deliveries(report, extension):
    path, service = report
    executable = path.with_suffix(extension)
    executable.write_bytes(b"example")
    service.report_file.return_value = executable
    with pytest.raises(ValueError):
        resolve_report_link("/api/v1/reports/abcd1234/download")


def test_paths_outside_report_storage_are_refused(report, tmp_path):
    path, service = report
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"%PDF")
    service.report_file.return_value = outside
    with pytest.raises(PermissionError):
        resolve_report_link("/api/v1/reports/abcd1234/download")


def test_permission_denial_happens_before_record_lookup(report):
    path, service = report
    with (
        bind_principal(Principal(id="denied", permissions=(("reports", ()),))),
        pytest.raises(PermissionError),
    ):
        resolve_report_link("/api/v1/reports/abcd1234/download")
    service.report_file.assert_not_called()


def test_worker_revalidates_permissions_after_submission(report, qapp):
    from types import SimpleNamespace

    path, service = report
    resolver = Mock(
        return_value=SimpleNamespace(
            id="reader",
            is_active=True,
            role=SimpleNamespace(value="user"),
            module_permissions={"reports": []},
            module_permissions_version=1,
        )
    )
    with bind_principal(Principal(id="reader"), resolver):
        worker = ReportOpenWorker("/api/v1/reports/abcd1234/download")
    results = []
    worker.signals.finished.connect(lambda path, error: results.append((path, error)))
    worker.run()
    assert results and results[0][0] == "" and results[0][1]
    service.report_file.assert_not_called()


@pytest.mark.parametrize("streaming", [False, True])
def test_chat_bubbles_forward_report_clicks_without_automatic_navigation(
    qtbot, monkeypatch, streaming
):
    from ui.chat.chat_view import ModernChatView

    # O contrato de links não depende de animações que sobrevivam ao widget de teste.
    monkeypatch.setattr("ui.animations.fade_in", lambda *_args, **_kwargs: None)
    view = ModernChatView()
    qtbot.addWidget(view)
    bubble = view.start_streaming() if streaming else view.add_assistant_message("Relatório")
    requests = []
    view.report_open_requested.connect(requests.append)
    assert not bubble.content_label.openLinks()
    assert not bubble.content_label.openExternalLinks()
    bubble.content_label.anchorClicked.emit(QUrl("/api/v1/reports/abcd1234/download"))
    bubble.content_label.anchorClicked.emit(QUrl("file:///C:/Windows/system.ini"))
    assert requests == ["/api/v1/reports/abcd1234/download"]
    bubble.finish_streaming()
