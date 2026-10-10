"""Navegação de cadastros sem carregar a coleção inteira nem bloquear a thread Qt."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
)

from core.resource_access import current_principal
from workers.page_query import PageQuery


class PagedRecordsMixin:
    page_size = 50

    def add_page_navigation(self, layout):
        row = QHBoxLayout()
        self.btn_page_previous = QPushButton("Anterior")
        self.btn_page_next = QPushButton("Próxima")
        self.btn_page_refresh = QPushButton("Atualizar")
        for button in (self.btn_page_previous, self.btn_page_next, self.btn_page_refresh):
            button.setMinimumWidth(0)
            row.addWidget(button)
        self.page_status = QLabel("Carregando…")
        self.page_status.setWordWrap(True)
        layout.addLayout(row)
        layout.addWidget(self.page_status)

    def init_paging(self, source, list_widget, service_attribute, selection_id):
        self._page_offset = 0
        self._page_has_more = False
        self._page_list = list_widget
        self._page_service_attribute = service_attribute
        self._page_selection_id = selection_id
        self._visible_records = {}
        self._page_failed = False
        self._page_query = PageQuery(source, self)
        self._page_query.ready.connect(self._page_ready)
        self._page_query.error.connect(self._page_error)
        self._page_debounce = QTimer(self)
        self._page_debounce.setSingleShot(True)
        self._page_debounce.setInterval(200)
        self._page_debounce.timeout.connect(self._request_page)
        self.btn_page_previous.clicked.connect(lambda: self._move_page(-1))
        self.btn_page_next.clicked.connect(lambda: self._move_page(1))
        self.btn_page_refresh.clicked.connect(lambda: self.refresh_records())
        self.finished.connect(self._close_paging)
        self.destroyed.connect(lambda: self._page_query.close())
        self._page_fields = []
        for kind in (QLineEdit, QComboBox, QTextEdit, QPlainTextEdit):
            self._page_fields.extend(
                w for w in self.findChildren(kind) if w is not self.input_search
            )

    def _set_page_loading(self, loading):
        for widget in self._page_fields:
            widget.setEnabled(not loading)
        can_write = not loading and self._page_query.in_context(
            lambda: current_principal().allows(self._page_query.source, "write")
        )
        for button in (self.btn_new, self.btn_save, self.btn_delete):
            button.setEnabled(can_write)
        self._page_list.setEnabled(not loading)
        self.btn_page_previous.setEnabled(not loading and self._page_offset > 0)
        self.btn_page_next.setEnabled(not loading and self._page_has_more)
        self.btn_page_refresh.setEnabled(not loading)
        if loading:
            self.page_status.setText("Carregando…")

    def _close_paging(self, *_args):
        self._page_query.close()
        self._page_debounce.stop()
        self._visible_records = {}
        previous = self._page_list.blockSignals(True)
        try:
            self._page_list.clear()
            self._clear_form()
        finally:
            self._page_list.blockSignals(previous)

    def closeEvent(self, event):
        # finished não é garantido para uma janela que ainda não chegou a aparecer.
        self._close_paging()
        super().closeEvent(event)

    def refresh_records(self, *args, select_id=None):
        self._page_query.cancel()
        if args and isinstance(args[0], str):
            self._page_offset = 0
            self._set_page_loading(True)
            self._page_debounce.start()
            return
        self._page_debounce.stop()
        if select_id:
            self._page_offset = 0
        self._request_page(select_id)

    def _move_page(self, step):
        if (step < 0 and self._page_offset == 0) or (step > 0 and not self._page_has_more):
            return
        self._page_offset = max(0, self._page_offset + step * self.page_size)
        self._page_list.setCurrentRow(-1)
        self.refresh_records()

    def _request_page(self, select_id=None):
        self._set_page_loading(True)
        selected = select_id or self._page_selection_id()
        query = self.input_search.text()
        offset = self._page_offset
        self._page_query.request(self.make_page_query(query, offset, selected))

    def _page_ready(self, payload):
        self._page_failed = False
        self._page_list.blockSignals(True)
        try:
            service, page, selected, selected_id, query = payload
            setattr(self, self._page_service_attribute, service)
            records = list(page.items)
            pinned = selected is not None and self.page_matches_search(selected, query)
            if pinned:
                records.insert(0, selected)
            self._visible_records = {record.id: record for record in records}
            self._page_offset, self._page_has_more = page.offset, page.has_more
            self.render_page_records(records, selected_id, selected.id if pinned else "")
            self._set_page_loading(False)
            if self._page_list.currentItem() is None:
                self._clear_form()
            else:
                self._load_selected()
            if self._page_failed:
                return
            count = len(page.items)
            if not count:
                message = (
                    "Página vazia. Volte à anterior."
                    if page.offset
                    else "Nenhum registro encontrado."
                )
            else:
                message = f"Registros {page.offset + 1} a {page.offset + count}."
            if page.has_more:
                message += " Há mais resultados."
            if pinned:
                message += " Seleção salva mostrada fora da página."
            self.page_status.setText(message)
        except Exception:
            self._page_error("Não foi possível mostrar esta página. Tente novamente.")
        finally:
            self._page_list.blockSignals(False)

    def _page_error(self, message):
        self._page_failed = True
        self._visible_records = {}
        previous = self._page_list.blockSignals(True)
        try:
            self._page_list.clear()
            self._clear_form()
        finally:
            self._page_list.blockSignals(previous)
        self._set_page_loading(True)
        self.btn_page_refresh.setEnabled(True)
        self.btn_page_previous.setEnabled(self._page_offset > 0)
        self.page_status.setText(message)

    def selected_page_record(self):
        try:
            return self._page_query.in_context(
                lambda: self._visible_records.get(self._page_selection_id())
            )
        except Exception:
            self._page_error("Acesso a este módulo não autorizado.")
            return None
