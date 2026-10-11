"""Editor nativo de orçamentos; única fonte monetária: core.quote_lines/BusinessWorkflowService."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.module_tool_access import require_sources
from core.quote_lines import QuoteLinesError, calculate_lines
from core.resource_access import current_principal, require_module
from core.workflows import QuoteConflictError, WorkflowError, get_workflow_service
from ui.theme.schemes import get_scheme


class QuoteDialog(QDialog):
    """Recorte desktop E4.4b.2; nenhuma regra de soma é implementada em Qt."""

    page_size = 50
    statuses = ("Rascunho", "Enviado", "Aprovado", "Recusado", "Expirado")

    def __init__(self, *, workflow_service=None, scheme=None, parent=None):
        super().__init__(parent)
        self.service = workflow_service if workflow_service is not None else get_workflow_service()
        self.scheme = scheme or get_scheme()
        self._visible = {}
        self._offset = 0
        self._has_more = False
        self._record_id = ""
        self._revision = None
        self._principal_id = ""
        self._was_structured = False
        self._loading = False
        self._dirty = False
        self.setWindowTitle("Orçamentos · Celsius")
        self.setMinimumSize(930, 620)
        self.resize(1080, 700)
        self._setup_ui()
        self._apply_theme()
        self._refresh()

    def _setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(10)
        heading = QLabel("Orçamentos e propostas")
        heading.setObjectName("quote-heading")
        root.addWidget(heading)

        columns = QHBoxLayout()
        root.addLayout(columns, 1)
        left = QVBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Pesquisar propostas")
        self.entries = QListWidget()
        self.entries.setMinimumWidth(230)
        self.entries.setWordWrap(True)
        self.entries.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left.addWidget(self.search)
        left.addWidget(self.entries, 1)
        nav = QHBoxLayout()
        self.previous = QPushButton("Anterior")
        self.next = QPushButton("Próxima")
        nav.addWidget(self.previous)
        nav.addWidget(self.next)
        left.addLayout(nav)
        self.page_label = QLabel("")
        left.addWidget(self.page_label)
        columns.addLayout(left, 1)

        panel_widget = QWidget()
        panel = QVBoxLayout(panel_widget)
        panel.setContentsMargins(4, 0, 6, 0)
        form = QFormLayout()
        self.number = QLineEdit()
        self.number.setReadOnly(True)
        self.title_input = QLineEdit()
        self.customer = QLineEdit()
        self.valid_until = QLineEdit()
        self.valid_until.setPlaceholderText("AAAA-MM-DD")
        self.responsible = QLineEdit()
        self.status = QComboBox()
        self.status.addItems(self.statuses)
        self.margin = QLineEdit()
        for title, field in (
            ("Número", self.number),
            ("Título *", self.title_input),
            ("Cliente", self.customer),
            ("Validade", self.valid_until),
            ("Responsável", self.responsible),
            ("Etapa", self.status),
            ("Margem estimada", self.margin),
        ):
            form.addRow(title, field)
        panel.addLayout(form)

        self.structured = QCheckBox("Itens calculados (Decimal, sem ajuste manual do total)")
        panel.addWidget(self.structured)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ("Descrição", "Quantidade", "Preço unitário", "Subtotal")
        )
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setMinimumHeight(155)
        self.table.setAlternatingRowColors(True)
        panel.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.add_line = QPushButton("Adicionar item")
        self.remove_line = QPushButton("Remover item")
        buttons.addWidget(self.add_line)
        buttons.addWidget(self.remove_line)
        buttons.addStretch()
        panel.addLayout(buttons)
        self.total = QLineEdit()
        self.total.setPlaceholderText("0,00")
        panel.addWidget(QLabel("Valor total (calculado no modo estruturado)"))
        panel.addWidget(self.total)
        self.items_note = QTextEdit()
        self.items_note.setPlaceholderText(
            "Descrição livre do orçamento legado / observações dos itens"
        )
        self.items_note.setMaximumHeight(62)
        self.notes = QTextEdit()
        self.notes.setMaximumHeight(62)
        panel.addWidget(QLabel("Itens/serviços em texto livre"))
        panel.addWidget(self.items_note)
        panel.addWidget(QLabel("Observações"))
        panel.addWidget(self.notes)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(panel_widget)
        columns.addWidget(scroll, 3)

        actions = QHBoxLayout()
        self.new = QPushButton("Novo")
        self.save = QPushButton("Salvar")
        self.delete = QPushButton("Excluir")
        self.pdf = QPushButton("Exportar PDF")
        self.docx = QPushButton("Exportar DOCX")
        self.history_button = QPushButton("Histórico")
        self.retention_button = QPushButton("Simular retenção")
        self.close_button = QPushButton("Fechar")
        for button in (
            self.new,
            self.save,
            self.delete,
            self.pdf,
            self.docx,
            self.history_button,
            self.retention_button,
        ):
            actions.addWidget(button)
        actions.addStretch()
        actions.addWidget(self.close_button)
        root.addLayout(actions)
        self.feedback = QLabel("Cálculos e documentos gerados localmente.")
        self.feedback.setWordWrap(True)
        root.addWidget(self.feedback)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(250)
        self.search.textChanged.connect(self._search_changed)
        self.search_timer.timeout.connect(self._search_refresh)
        self.entries.currentItemChanged.connect(self._selection_changed)
        self.previous.clicked.connect(lambda: self._move_page(-1))
        self.next.clicked.connect(lambda: self._move_page(1))
        self.new.clicked.connect(self._new_quote)
        self.save.clicked.connect(self._save_quote)
        self.delete.clicked.connect(self._delete_quote)
        self.pdf.clicked.connect(lambda: self._export("pdf"))
        self.docx.clicked.connect(lambda: self._export("docx"))
        self.history_button.clicked.connect(self._show_history)
        self.retention_button.clicked.connect(self._show_retention)
        self.close_button.clicked.connect(self.accept)
        self.add_line.clicked.connect(self._add_line)
        self.remove_line.clicked.connect(self._remove_line)
        self.structured.toggled.connect(self._mode_changed)
        self.table.cellChanged.connect(self._table_changed)
        for input_widget in (
            self.title_input,
            self.customer,
            self.valid_until,
            self.responsible,
            self.margin,
            self.total,
        ):
            input_widget.textChanged.connect(self._mark_dirty)
        self.status.currentTextChanged.connect(self._mark_dirty)
        self.items_note.textChanged.connect(self._mark_dirty)
        self.notes.textChanged.connect(self._mark_dirty)

    def _apply_theme(self):
        s = self.scheme
        self.setStyleSheet(
            f"QDialog {{background:{s.bg_primary};color:{s.text_primary};}}"
            f"QLabel {{color:{s.text_primary};}}"
            f"QLabel#quote-heading {{font-size:20px;font-weight:700;}}"
            f"QLineEdit,QTextEdit,QListWidget,QTableWidget,QComboBox {{"
            f"background:{s.bg_secondary};color:{s.text_primary};"
            f"border:1px solid {s.border_default};border-radius:6px;padding:4px;}}"
            f"QPushButton {{color:{s.text_primary};background:{s.bg_tertiary};"
            f"border:1px solid {s.border_default};border-radius:6px;padding:7px;}}"
            f"QPushButton:disabled {{color:{s.text_secondary};}}"
        )

    def _mark_dirty(self, *_):
        if not self._loading:
            self._dirty = True

    def _search_changed(self, *_):
        self.search_timer.start()

    def _search_refresh(self):
        if not self._confirm_discard():
            return
        self._offset = 0
        self._refresh()

    def _move_page(self, direction):
        if not self._confirm_discard():
            return
        next_offset = self._offset + direction * self.page_size
        if next_offset < 0 or (direction > 0 and not self._has_more):
            return
        self._offset = next_offset
        self._refresh()

    def _confirm_discard(self):
        if not self._dirty:
            return True
        return (
            QMessageBox.question(
                self,
                "Alterações pendentes",
                "Descartar alterações não salvas?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            == QMessageBox.Yes
        )

    def _refresh(self, select_id=None):
        try:
            require_sources("quotes")
            require_module("quotes", "read")
            result = self.service.record_service.search_page(
                "quotes", self.search.text(), limit=self.page_size, offset=self._offset
            )
            items = [self.service._quote_item(record) for record in result.items]
        except (PermissionError, WorkflowError, ValueError) as exc:
            self._visible = {}
            with QSignalBlocker(self.entries):
                self.entries.clear()
            self.feedback.setText(f"Consulta indisponível: {exc}")
            self._reset_fields()
            self._enable_actions(False)
            return
        self._visible = {item["id"]: item for item in items}
        self._has_more = result.has_more
        with QSignalBlocker(self.entries):
            self.entries.clear()
            for quote in items:
                list_item = QListWidgetItem(
                    f"{quote['number']} · {quote['title']}\n"
                    f"{quote['status']} | R$ {quote['total_exact']}"
                )
                list_item.setData(Qt.UserRole, quote["id"])
                self.entries.addItem(list_item)
                if quote["id"] == select_id:
                    self.entries.setCurrentItem(list_item)
        self.previous.setEnabled(self._offset > 0)
        self.next.setEnabled(self._has_more)
        self.page_label.setText(
            f"Registros {self._offset + 1}–{self._offset + len(items)}"
            if items
            else "Sem resultados"
        )
        self._reset_fields()
        if select_id in self._visible:
            self._load_quote(self._visible[select_id])
        self._enable_actions(True)

    def _enable_actions(self, available):
        writable = available and current_principal().allows("quotes", "write")
        executable = available and current_principal().allows("quotes", "execute")
        self.new.setEnabled(writable)
        self.save.setEnabled(writable)
        self.delete.setEnabled(writable and bool(self._record_id))
        self.pdf.setEnabled(executable and self._was_structured and bool(self._record_id))
        self.docx.setEnabled(executable and self._was_structured and bool(self._record_id))
        self.history_button.setEnabled(available and bool(self._record_id))
        self.retention_button.setVisible(current_principal().role == "admin")
        self.retention_button.setEnabled(available and current_principal().role == "admin")
        self.add_line.setEnabled(writable and self.structured.isChecked())
        self.remove_line.setEnabled(writable and self.structured.isChecked())
        for widget in (
            self.title_input,
            self.customer,
            self.valid_until,
            self.responsible,
            self.status,
            self.margin,
            self.total,
            self.items_note,
            self.notes,
            self.structured,
            self.table,
        ):
            widget.setEnabled(writable)
        self.structured.setEnabled(writable and not self._was_structured)
        self.total.setReadOnly(self.structured.isChecked())

    def _selection_changed(self, selected, _old):
        if selected is None or self._loading:
            return
        record_id = selected.data(Qt.UserRole)
        if record_id == self._record_id:
            return
        if not self._confirm_discard():
            with QSignalBlocker(self.entries):
                for i in range(self.entries.count()):
                    item = self.entries.item(i)
                    if item.data(Qt.UserRole) == self._record_id:
                        self.entries.setCurrentItem(item)
                        break
                else:
                    self.entries.clearSelection()
            return
        quote = self._visible.get(record_id)
        if quote is not None:
            self._load_quote(quote)

    def _reset_fields(self):
        self._loading = True
        try:
            self._record_id = ""
            self._revision = None
            self._principal_id = current_principal().id
            self._was_structured = False
            for edit in (
                self.number,
                self.title_input,
                self.customer,
                self.valid_until,
                self.responsible,
                self.margin,
                self.total,
            ):
                edit.clear()
            self.status.setCurrentText("Rascunho")
            self.structured.setChecked(False)
            self.table.setRowCount(0)
            self.items_note.clear()
            self.notes.clear()
            self._dirty = False
        finally:
            self._loading = False
        self._mode_changed()
        self._dirty = False

    def _load_quote(self, quote):
        self._reset_fields()
        self._loading = True
        try:
            self._record_id = quote["id"]
            self._revision = quote["revision"]
            self._principal_id = current_principal().id
            self._was_structured = quote["reconciled"]
            fields = (
                (self.number, "number"),
                (self.title_input, "title"),
                (self.customer, "customer"),
                (self.valid_until, "valid_until"),
                (self.responsible, "responsible"),
                (self.margin, "margin"),
                (self.total, "value"),
            )
            for widget, key in fields:
                widget.setText(quote.get(key, ""))
            if self.status.findText(quote["status"]) < 0:
                self.status.addItem(quote["status"])
            self.status.setCurrentText(quote["status"])
            self.items_note.setPlainText(quote.get("items", ""))
            self.notes.setPlainText(quote.get("notes", ""))
            self.structured.setChecked(self._was_structured)
            self.table.setRowCount(0)
            for line in quote.get("line_items", []):
                self._add_line(line)
            self._dirty = False
        finally:
            self._loading = False
        self._mode_changed()
        self._dirty = False
        self._enable_actions(True)

    def _new_quote(self):
        if not self._confirm_discard():
            return
        with QSignalBlocker(self.entries):
            self.entries.clearSelection()
        self._reset_fields()
        self._enable_actions(True)

    def _mode_changed(self, *_):
        structured = self.structured.isChecked()
        self.table.setVisible(structured)
        self.add_line.setVisible(structured)
        self.remove_line.setVisible(structured)
        self.total.setReadOnly(structured)
        if structured and self.table.rowCount() == 0:
            self._add_line()
        self._update_total()
        self._enable_actions(True)
        self._mark_dirty()

    def _add_line(self, line=None):
        if self.table.rowCount() >= 100:
            return
        line = line or {"description": "", "quantity": "1", "unit_price": ""}
        was_loading = self._loading
        self._loading = True
        try:
            index = self.table.rowCount()
            self.table.insertRow(index)
            for col, key in enumerate(("description", "quantity", "unit_price")):
                item = QTableWidgetItem(str(line.get(key, "")))
                self.table.setItem(index, col, item)
            subtotal = QTableWidgetItem(line.get("line_total", ""))
            subtotal.setFlags(subtotal.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(index, 3, subtotal)
        finally:
            self._loading = was_loading
        self._mark_dirty()
        self._update_total()

    def _remove_line(self):
        index = self.table.currentRow()
        if index < 0:
            return
        self.table.removeRow(index)
        self._mark_dirty()
        self._update_total()

    def _table_changed(self, *_):
        if not self._loading:
            self._mark_dirty()
            self._update_total()

    def _line_items(self):
        lines = []
        for row in range(self.table.rowCount()):
            lines.append(
                {
                    key: self.table.item(row, column).text() if self.table.item(row, column) else ""
                    for column, key in enumerate(("description", "quantity", "unit_price"))
                }
            )
        return lines

    def _update_total(self):
        if not self.structured.isChecked():
            self.feedback.setText("Modo legado: valor digitado, sem conciliação automática.")
            return
        try:
            normalized, total = calculate_lines(self._line_items())
        except QuoteLinesError as exc:
            self.feedback.setText(f"Itens pendentes: {exc}")
            self.total.clear()
            return
        with QSignalBlocker(self.table):
            for row, line in enumerate(normalized):
                cell = self.table.item(row, 3)
                if cell:
                    cell.setText(line["line_total"])
        self.total.setText(total)
        self.feedback.setText("Valor conferido por Decimal; será validado novamente ao salvar.")

    def _quote_values(self):
        payload = {
            "titulo": self.title_input.text().strip(),
            "cliente": self.customer.text().strip(),
            "validade": self.valid_until.text().strip(),
            "responsavel": self.responsible.text().strip(),
            "margem": self.margin.text().strip(),
            "status": self.status.currentText(),
            "itens": self.items_note.toPlainText(),
            "observacoes": self.notes.toPlainText(),
        }
        if not payload["titulo"]:
            raise WorkflowError("Informe o título do orçamento.")
        if self._record_id:
            payload["revision"] = self._revision
        if self.structured.isChecked():
            _, total = calculate_lines(self._line_items())
            payload["line_items"] = self._line_items()
            payload["valor"] = total
        else:
            payload["valor"] = self.total.text().strip()
        return payload

    def _save_quote(self):
        if self._principal_id != current_principal().id:
            self.feedback.setText("Conta alterada. Feche e reabra o orçamento.")
            return
        try:
            require_sources("quotes")
            require_module("quotes", "write")
            payload = self._quote_values()
            saved = self.service.save_quote(payload, self._record_id)
        except (
            QuoteConflictError,
            QuoteLinesError,
            WorkflowError,
            PermissionError,
            ValueError,
        ) as exc:
            self.feedback.setText(f"Não foi salvo: {exc}")
            return
        self._dirty = False
        self._offset = 0
        self._refresh(select_id=saved["id"])
        self.feedback.setText(f"Orçamento salvo na revisão {saved['revision']}.")

    def _delete_quote(self):
        if not self._record_id or self._principal_id != current_principal().id:
            return
        if (
            QMessageBox.question(
                self,
                "Excluir proposta",
                "Excluir esta proposta do banco local?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return
        try:
            require_sources("quotes")
            require_module("quotes", "write")
            self.service.delete_quote(self._record_id, revision=self._revision)
        except (WorkflowError, PermissionError, ValueError) as exc:
            self.feedback.setText(f"Não foi excluído: {exc}")
            return
        self._dirty = False
        self._refresh()
        self.feedback.setText("Orçamento excluído.")

    def _export(self, kind):
        if not self._record_id or not self._was_structured or self._dirty:
            self.feedback.setText("Salve a proposta estruturada antes de exportar.")
            return
        if self._principal_id != current_principal().id:
            self.feedback.setText("A conta mudou. Reabra o orçamento.")
            return
        destination, _ = QFileDialog.getSaveFileName(
            self,
            f"Salvar proposta {kind.upper()}",
            f"orcamento.{kind}",
            "PDF (*.pdf)" if kind == "pdf" else "Documento Word (*.docx)",
        )
        if not destination:
            return
        path = Path(destination)
        if path.suffix.lower() != f".{kind}":
            self.feedback.setText("Selecione a extensão do arquivo correspondente.")
            return
        temp_path = None
        try:
            require_sources("quotes")
            require_module("quotes", "execute")
            result = self.service.export_quote(
                self._record_id, output_format=kind, revision=self._revision
            )
            original = self.service.quote_export_file(self._record_id, result["export_id"])
            with tempfile.NamedTemporaryFile(
                dir=path.parent, prefix=".celsius-proposta-", suffix=".tmp", delete=False
            ) as output:
                temp_path = Path(output.name)
                with original.open("rb") as source:
                    shutil.copyfileobj(source, output)
                output.flush()
                os.fsync(output.fileno())
            # Revalida após copiar antes de substituir o destino escolhido.
            self.service.quote_export_file(self._record_id, result["export_id"])
            require_module("quotes", "execute")
            if self._principal_id != current_principal().id:
                raise PermissionError("Conta mudou durante a exportação.")
            os.replace(temp_path, path)
            temp_path = None
        except (QuoteConflictError, WorkflowError, PermissionError, ValueError, OSError) as exc:
            self.feedback.setText(f"Exportação indisponível: {exc}")
            return
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
        self.feedback.setText(f"Documento {kind.upper()} salvo no caminho escolhido.")

    def _show_history(self):
        if not self._record_id or self._principal_id != current_principal().id:
            return
        try:
            require_sources("quotes")
            require_module("quotes", "read")
            report = self.service.quote_export_history(self._record_id, limit=50)
        except (WorkflowError, PermissionError, ValueError) as exc:
            self.feedback.setText(f"Histórico indisponível: {exc}")
            return
        names = {
            "current": "Atual e íntegro",
            "stale_revision": "Versão anterior",
            "stale_snapshot": "Fonte alterada sem nova revisão",
            "missing_file": "Documento ausente",
            "tampered": "Documento alterado",
            "unsafe_link": "Caminho inseguro",
            "unreadable_file": "Arquivo ilegível",
            "unreconciled_source": "Fonte não conciliada",
            "requires_manual_verification": "Revisão manual necessária",
            "unsupported_policy": "Política futura desconhecida",
        }
        details = []
        for item in report["items"]:
            status = names.get(item["status"], "Revisão manual necessária")
            suffix = " · duplicata" if item.get("duplicate_of") else ""
            details.append(
                f"{item['format'].upper()} · revisão {item['revision']} "
                f"· {item['created_at'][:19]} · {status}{suffix}"
            )
        if not details:
            details.append("Nenhum documento exportado para esta conta.")
        if report["truncated"] or report["next_offset"] is not None:
            details.append("Histórico parcial; consulte o inventário paginado.")
        QMessageBox.information(
            self,
            "Histórico de exportações",
            "Retenção v1: preservar tudo. Sem exclusão automática.\n\n" + "\n".join(details),
        )

    def _show_retention(self):
        if current_principal().role != "admin":
            self.feedback.setText("Simulação restrita ao administrador.")
            return
        try:
            require_sources("quotes")
            require_module("quotes", "read")
        except PermissionError as exc:
            self.feedback.setText(f"Simulação indisponível: {exc}")
            return
        from ui.retention_dialog import RetentionPreviewDialog

        dialog = RetentionPreviewDialog(workflow_service=self.service, parent=self)
        dialog.exec()
