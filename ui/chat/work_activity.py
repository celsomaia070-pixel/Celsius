"""Atividade dos agentes sob a conversa, como no composer web."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ui.icons import icon
from ui.theme import LIGHT_SCHEME


class WorkActivity(QWidget):
    details_requested = Signal()
    stop_requested = Signal()

    def __init__(self, scheme=None, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self._scheme = scheme or LIGHT_SCHEME
        self._entries = []
        self._enabled = False
        self.setObjectName("workActivity")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 4, 12, 4)
        layout.setSpacing(6)
        header = QHBoxLayout()
        self.toggle = QPushButton("Atividade dos agentes")
        self.toggle.setCheckable(True)
        self.toggle.setCursor(Qt.PointingHandCursor)
        self.toggle.setAccessibleName("Ver atividade dos agentes")
        self.toggle.toggled.connect(self.set_expanded)
        header.addWidget(self.toggle)
        self.status_label = QLabel("Aguardando tarefa")
        self.status_label.setTextFormat(Qt.PlainText)
        self.status_label.setMinimumWidth(0)
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        header.addWidget(self.status_label, 1)
        self.stop_button = QPushButton("Interromper")
        self.stop_button.setCursor(Qt.PointingHandCursor)
        self.stop_button.clicked.connect(self.stop_requested.emit)
        self.stop_button.hide()
        header.addWidget(self.stop_button)
        layout.addLayout(header)
        self.details = QWidget()
        details_layout = QVBoxLayout(self.details)
        details_layout.setContentsMargins(8, 0, 8, 4)
        details_layout.setSpacing(6)
        self.timeline = QLabel("As etapas aparecerão aqui quando o Celsius trabalhar.")
        self.timeline.setTextFormat(Qt.PlainText)
        self.timeline.setWordWrap(True)
        details_layout.addWidget(self.timeline)
        self.record_button = QPushButton("Ver registro da tarefa")
        self.record_button.setCheckable(True)
        self.record_button.setCursor(Qt.PointingHandCursor)
        self.record_button.toggled.connect(self._toggle_record)
        details_layout.addWidget(self.record_button, 0, Qt.AlignLeft)
        self.record = QScrollArea()
        self.record.setWidgetResizable(True)
        self.record.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.record.setFixedHeight(230)
        self.record.hide()
        details_layout.addWidget(self.record)
        self.details.hide()
        layout.addWidget(self.details)
        self.set_scheme(self._scheme)
        self.hide()

    def set_task_panel(self, panel):
        self.record.setWidget(panel)

    def set_enabled(self, enabled: bool):
        if enabled != self._enabled:
            self.reset()
        self._enabled = enabled
        self.setVisible(enabled)

    def set_expanded(self, expanded: bool):
        self.toggle.setChecked(expanded)
        self.details.setVisible(expanded)
        if not expanded:
            self.record_button.setChecked(False)
        self.toggle.setAccessibleName(
            "Recolher atividade dos agentes" if expanded else "Ver atividade dos agentes"
        )
        self.toggle.setIcon(
            icon("chevron-down" if expanded else "chevron-right", self._scheme.text_secondary)
        )

    def _toggle_record(self, expanded: bool):
        if expanded:
            self.details_requested.emit()
        self.record.setVisible(expanded)
        self.record_button.setText(
            "Fechar registro da tarefa" if expanded else "Ver registro da tarefa"
        )

    def reset(self):
        self.set_expanded(False)
        self._entries.clear()
        self.status_label.setText("Aguardando tarefa")
        self.timeline.setText("As etapas aparecerão aqui quando o Celsius trabalhar.")
        self.set_busy(False)

    def set_busy(self, busy: bool):
        self.stop_button.setVisible(busy)

    def add_status(self, text: str):
        text = " ".join(text.split())[:180]
        if not text:
            return
        self.status_label.setText(text)
        self.status_label.setToolTip(text)
        if not self._entries or self._entries[-1] != text:
            self._entries = (self._entries + [text])[-6:]
            self.timeline.setText("\n".join(f"• {entry}" for entry in self._entries))

    def set_scheme(self, scheme):
        self._scheme = scheme
        self.setStyleSheet(f"""
            #workActivity {{ background: {scheme.bg_secondary}; border: 1px solid {scheme.border_default}; border-radius: 10px; }}
            #workActivity QWidget {{ background: transparent; border: none; }}
            #workActivity QLabel {{ color: {scheme.text_secondary}; font-size: 12px; }}
            #workActivity QPushButton {{ background: transparent; border: none; color: {scheme.accent_primary}; padding: 5px 8px; font-size: 12px; }}
            #workActivity QPushButton:hover {{ background: {scheme.accent_subtle}; }}
        """)
        self.set_expanded(self.toggle.isChecked())
