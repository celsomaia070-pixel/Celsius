"""E4.4b.2: testes reais de widgets PySide6, sem abrir janela da instalação."""

import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox, QTableWidgetItem

from core.business_records import BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.workflows import BusinessWorkflowService
from ui.quote_dialog import QuoteDialog


@pytest.fixture(scope="module")
def app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    existing = QApplication.instance()
    return existing if existing is not None else QApplication([])


@pytest.fixture
def setup_quotes(tmp_path, app):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    records = BusinessRecordService(data_file=tmp_path / "business_records.json", settings=settings)
    service = BusinessWorkflowService(
        settings=settings,
        record_service=records,
        operations_service=object(),
        relationship_service=object(),
    )
    return settings, records, service


def edit_row(dialog, row, description, quantity, price):
    for column, value in enumerate((description, quantity, price)):
        dialog.table.setItem(row, column, QTableWidgetItem(value))


def test_structured_quote_is_calculated_and_saved_through_shared_service(setup_quotes):
    _, records, service = setup_quotes
    dialog = QuoteDialog(workflow_service=service)
    assert not dialog._dirty
    assert dialog.entries.count() == 0
    dialog.title_input.setText("Instalação elétrica")
    dialog.customer.setText("Cliente fictício")
    dialog.structured.setChecked(True)
    assert dialog.table.rowCount() == 1
    edit_row(dialog, 0, "Instalação", "3", "1.200,45")
    dialog._add_line()
    edit_row(dialog, 1, "Peça", "0,125", "10,10")
    assert dialog.total.text() == "3602.61"
    assert dialog.total.isReadOnly()
    dialog._save_quote()
    entries = service.list_quotes()
    assert len(entries) == 1
    quote = entries[0]
    assert quote["total_exact"] == "3602.61"
    assert quote["line_items"][1]["line_total"] == "1.26"
    assert quote["revision"] == 1
    assert dialog._record_id == quote["id"]
    assert dialog._revision == 1
    assert dialog.structured.isChecked()
    assert not dialog.structured.isEnabled()
    assert not dialog._dirty
    assert records.get(quote["id"]).fields["itens_estruturados"]
    dialog.close()


def test_legacy_data_stays_free_text_and_editable(setup_quotes):
    _, records, service = setup_quotes
    old = service.save_quote(
        {
            "titulo": "Orçamento legado",
            "itens": "Serviços diversos",
            "valor": "1.250,50",
            "cliente": "Empresa teste",
        }
    )
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    assert dialog._record_id == old["id"]
    assert dialog.total.text() == "1.250,50"
    assert not dialog.structured.isChecked()
    assert dialog.items_note.toPlainText() == "Serviços diversos"
    dialog.title_input.setText("Orçamento legado atualizado")
    dialog._save_quote()
    changed = service.list_quotes()[0]
    assert changed["revision"] == old["revision"] + 1
    assert changed["reconciled"] is False
    assert records.get(old["id"]).fields["itens"] == "Serviços diversos"
    dialog.close()


def test_stale_dialog_cannot_silently_overwrite_newer_revision(setup_quotes):
    _, records, service = setup_quotes
    first = service.save_quote(
        {
            "titulo": "Proposta original",
            "line_items": [{"description": "Produto", "quantity": "1", "unit_price": "9,90"}],
        }
    )
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    assert not dialog._dirty
    service.save_quote(
        {
            "titulo": "Edição por outra sessão",
            "revision": first["revision"],
            "valor": first["value"],
        },
        first["id"],
    )
    dialog.title_input.setText("Sobrescrever?")
    dialog._save_quote()
    assert "outra sessao" in dialog.feedback.text()
    assert service.list_quotes()[0]["title"] == "Edição por outra sessão"
    assert dialog._dirty
    dialog.close()


def test_invalid_decimal_fields_leave_storage_unchanged(setup_quotes):
    _, _, service = setup_quotes
    dialog = QuoteDialog(workflow_service=service)
    dialog.title_input.setText("Orçamento inválido")
    dialog.structured.setChecked(True)
    edit_row(dialog, 0, "Produto", "0.00001", "10,50")
    assert not dialog.total.text()
    dialog._save_quote()
    assert "Não foi salvo" in dialog.feedback.text()
    assert not service.list_quotes()
    dialog.close()


def test_readonly_principal_cannot_modify_or_export(setup_quotes):
    _, _, service = setup_quotes
    quote = service.save_quote(
        {
            "titulo": "Visível apenas",
            "line_items": [{"description": "Serviço", "quantity": "1", "unit_price": "40"}],
        }
    )
    with bind_principal(Principal("reader", "viewer", (("quotes", ("read",)),))):
        dialog = QuoteDialog(workflow_service=service)
        dialog.entries.setCurrentRow(0)
        assert dialog.title_input.text() == "Visível apenas"
        assert not dialog.save.isEnabled()
        assert not dialog.delete.isEnabled()
        assert not dialog.pdf.isEnabled()
        dialog.title_input.setText("Mudança ilegal")
        dialog._save_quote()
        assert "permissão" in dialog.feedback.text().lower()
        assert service.list_quotes()[0]["title"] == "Visível apenas"
        dialog.close()


def test_module_access_gate_does_not_grant_permission_from_navigation(setup_quotes):
    settings, _, service = setup_quotes
    service.save_quote({"titulo": "Privado", "valor": "10,00"})
    with bind_principal(Principal("reader", "user", (("quotes", ("read", "write", "execute")),))):
        denied = preflight_access("mostre propostas", settings=settings, scope="desktop-quotes")
        with bind_module_access(denied):
            dialog = QuoteDialog(workflow_service=service)
            assert not dialog.save.isEnabled()
            assert dialog.entries.count() == 0
            dialog.close()
        granted = preflight_access(
            "acesse orcamentos e mostre propostas",
            settings=settings,
            scope="desktop-quotes",
        )
        with bind_module_access(granted):
            dialog = QuoteDialog(workflow_service=service)
            assert dialog.entries.count() == 1
            dialog.close()


def test_native_pdf_and_docx_use_existing_reconciled_service(setup_quotes, monkeypatch, tmp_path):
    _, _, service = setup_quotes
    created = service.save_quote(
        {
            "titulo": "Documento local",
            "line_items": [{"description": "Serviço", "quantity": "2", "unit_price": "10,25"}],
        }
    )
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    assert dialog.pdf.isEnabled()
    assert dialog.docx.isEnabled()
    destinations = {"pdf": tmp_path / "proposta.pdf", "docx": tmp_path / "proposta.docx"}
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda parent, title, suggested, filter: (
            str(destinations[suggested.split(".")[-1]]),
            filter,
        ),
    )
    dialog._export("pdf")
    dialog._export("docx")
    assert destinations["pdf"].read_bytes().startswith(b"%PDF")
    assert destinations["docx"].read_bytes().startswith(b"PK")
    assert service.preview_quote(created["id"])["total_exact"] == "20.50"
    dialog.close()


def test_unsaved_changes_require_confirmation_before_switch(setup_quotes, monkeypatch):
    _, _, service = setup_quotes
    service.save_quote({"titulo": "Primeira", "valor": "1"})
    service.save_quote({"titulo": "Segunda", "valor": "2"})
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    old_id = dialog._record_id
    dialog.title_input.setText("Alteração")
    dialog._mark_dirty()
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.No)
    dialog.entries.setCurrentRow(1)
    assert dialog._record_id == old_id
    assert dialog.title_input.text() == "Alteração"
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.Yes)
    dialog.entries.setCurrentRow(1)
    assert dialog._record_id != old_id
    assert not dialog._dirty
    dialog.close()


def test_stale_qt_delete_cannot_remove_newer_proposal(setup_quotes, monkeypatch):
    _, records, service = setup_quotes
    created = service.save_quote(
        {
            "titulo": "Não excluir atualização",
            "line_items": [{"description": "Produto", "quantity": "1", "unit_price": "15,50"}],
        }
    )
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    assert dialog._revision == created["revision"]
    service.save_quote(
        {
            "titulo": "Atualizado por outra sessão",
            "revision": created["revision"],
            "valor": created["value"],
        },
        created["id"],
    )
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.Yes)
    dialog._delete_quote()
    assert "outra sessao" in dialog.feedback.text()
    assert records.get(created["id"]).title == "Atualizado por outra sessão"
    dialog.close()


def test_qt_search_is_paged_at_50_items(setup_quotes):
    _, _, service = setup_quotes
    for index in range(54):
        service.save_quote({"titulo": f"Proposta {index:02d}", "valor": "1,00"})
    dialog = QuoteDialog(workflow_service=service)
    assert dialog.entries.count() == 50
    assert dialog.next.isEnabled()
    dialog._move_page(1)
    assert dialog.entries.count() == 4
    assert dialog.previous.isEnabled()
    assert not dialog.next.isEnabled()
    dialog.close()


def test_native_window_routes_only_quotes_to_specialized_dialog(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from ui.window import ModernChatWindow
    import ui.dialogs
    import ui.quote_dialog

    quotes = Mock()
    generic = Mock()
    monkeypatch.setattr(ui.quote_dialog, "QuoteDialog", quotes)
    monkeypatch.setattr(ui.dialogs, "ModuloRegistrosDialog", generic)
    fake_window = SimpleNamespace(
        _theme_mode=SimpleNamespace(value="dark"),
    )
    ModernChatWindow._show_module_records_dialog(fake_window, "quotes")
    assert quotes.call_count == 1
    assert generic.call_count == 0
    ModernChatWindow._show_module_records_dialog(fake_window, "finance")
    assert generic.call_count == 1


def test_failed_qt_export_does_not_replace_selected_file(setup_quotes, monkeypatch, tmp_path):
    from core.workflows import WorkflowError

    _, _, service = setup_quotes
    service.save_quote(
        {
            "titulo": "Documento imutável",
            "line_items": [{"description": "Peça", "quantity": "1", "unit_price": "12,34"}],
        }
    )
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    destination = tmp_path / "proposta.pdf"
    destination.write_bytes(b"conteudo anterior")
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *args: (str(destination), "PDF (*.pdf)"),
    )
    real = service.quote_export_file
    calls = []

    def revalidate(quote_id, export_id):
        calls.append(export_id)
        if len(calls) == 2:
            raise WorkflowError("Fonte atualizada durante exportação")
        return real(quote_id, export_id)

    monkeypatch.setattr(service, "quote_export_file", revalidate)
    dialog._export("pdf")
    assert len(calls) == 2
    assert destination.read_bytes() == b"conteudo anterior"
    assert list(tmp_path.glob(".celsius-proposta-*.tmp")) == []
    assert "indisponível" in dialog.feedback.text()
    dialog.close()


def test_delete_checks_authorization_before_revision_to_avoid_leak(setup_quotes):
    _, records, service = setup_quotes
    quote = service.save_quote(
        {
            "titulo": "Registro restrito",
            "line_items": [{"description": "Peça", "quantity": "1", "unit_price": "10.00"}],
        }
    )
    with (
        bind_principal(Principal("viewer", "viewer", (("quotes", ("read",)),))),
        pytest.raises(PermissionError),
    ):
        records.delete(quote["id"], expected_quote_revision="0")
    assert records.get(quote["id"]) is not None


def test_qt_history_is_read_only_and_available_to_viewer(setup_quotes, monkeypatch):
    _, _, service = setup_quotes
    quote = service.save_quote(
        {
            "titulo": "Historico Qt",
            "line_items": [{"description": "Item", "quantity": "1", "unit_price": "9,99"}],
        }
    )
    service.export_quote(quote["id"], output_format="pdf", revision=quote["revision"])
    messages = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda _parent, title, message: messages.append((title, message)),
    )
    with bind_principal(Principal("viewer", "viewer", (("quotes", ("read",)),))):
        dialog = QuoteDialog(workflow_service=service)
        dialog.entries.setCurrentRow(0)
        assert dialog.history_button.isEnabled()
        assert not dialog.save.isEnabled()
        dialog._show_history()
        dialog.close()
    assert len(messages) == 1
    assert "Retenção v1" in messages[0][1]
    assert "Atual e íntegro" not in messages[0][1]  # Outra conta não vê exportações locais.


def test_qt_history_displays_current_documents_for_owner(setup_quotes, monkeypatch):
    _, _, service = setup_quotes
    quote = service.save_quote(
        {
            "titulo": "Historico local",
            "line_items": [{"description": "Item", "quantity": "1", "unit_price": "8,88"}],
        }
    )
    service.export_quote(quote["id"], output_format="pdf", revision=quote["revision"])
    messages = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda _parent, title, message: messages.append(message),
    )
    dialog = QuoteDialog(workflow_service=service)
    dialog.entries.setCurrentRow(0)
    dialog._show_history()
    assert messages and "Atual e íntegro" in messages[0]
    assert "PDF" in messages[0]
    dialog.close()


def test_retention_dialog_remains_responsive_during_slow_simulation(setup_quotes, app, monkeypatch):
    import time

    from ui.retention_dialog import RetentionPreviewDialog
    from core.quote_retention_simulation import simulate_retention

    _, _, service = setup_quotes
    call_log = []

    def slow_simulation(*, min_age_days, include_duplicate_review, limit, offset):
        call_log.append((min_age_days, include_duplicate_review, limit, offset))
        time.sleep(0.35)
        return simulate_retention(
            {
                "items": [],
                "scanned": 0,
                "status_counts": {},
                "truncated": False,
                "next_offset": None,
                "limit": limit,
                "offset": offset,
            },
            min_age_days=min_age_days,
        )

    monkeypatch.setattr(service, "simulate_quote_retention", slow_simulation)
    dialog = RetentionPreviewDialog(workflow_service=service)
    dialog.days.setText("90")
    dialog.resize(320, 390)
    dialog.show()
    app.processEvents()
    before = time.perf_counter()
    dialog._simulate()
    assert time.perf_counter() - before < 0.20
    assert dialog._running
    assert not dialog.simulate.isEnabled()
    assert dialog.close_button.isEnabled()
    assert "Analisando" in dialog.status.text()
    future = dialog._future
    assert future is not None
    future.result(timeout=3)
    dialog._poll()
    assert not dialog._running
    assert dialog.simulate.isEnabled()
    assert "concluída" in dialog.status.text()
    assert "DESCARTE BLOQUEADO" in dialog.result.toPlainText()
    assert call_log == [(90, False, 50, 0)]
    dialog.reject()


def test_qt_retention_admin_only_and_requires_hypothetical_days(setup_quotes, app):
    from ui.retention_dialog import RetentionPreviewDialog

    _, _, service = setup_quotes
    with bind_principal(Principal("viewer", "viewer", (("quotes", ("read",)),))):
        quote_dialog = QuoteDialog(workflow_service=service)
        assert not quote_dialog.retention_button.isVisible()
        quote_dialog.close()
        retention_dialog = RetentionPreviewDialog(workflow_service=service)
        retention_dialog.days.setText("90")
        retention_dialog._simulate()
        assert "administrativa" in retention_dialog.status.text()
        retention_dialog.close()
    retention_dialog = RetentionPreviewDialog(workflow_service=service)
    retention_dialog._simulate()
    assert "prazo" in retention_dialog.status.text()
    retention_dialog.days.setText("0")
    retention_dialog._simulate()
    assert "36500" in retention_dialog.status.text()
    retention_dialog.close()


def test_qt_retention_rejects_massive_invalid_input_without_freezing(setup_quotes):
    from ui.retention_dialog import RetentionPreviewDialog

    _, _, service = setup_quotes
    dialog = RetentionPreviewDialog(workflow_service=service)
    dialog.days.setText("9" * 6000)
    assert len(dialog.days.text()) <= 5
    dialog._simulate()
    assert not dialog._running
    assert "36500" in dialog.status.text()
    dialog.close()
