"""Estado do preparo sem diálogo bloqueante; não controla autorização de módulos."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget


class StartupStatus(QWidget):
    cancel_requested = Signal()
    retry_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.label = QLabel("Preparando o Celsius…")
        self.button = QPushButton("Cancelar preparação")
        self.button.clicked.connect(self._clicked)
        layout.addWidget(self.label)
        layout.addWidget(self.button)
        self.state = "preparing"

    def _clicked(self):
        if self.state == "preparing":
            self.cancel_requested.emit()
            self.button.setEnabled(False)
            self.label.setText("Interrompendo a preparação…")
        else:
            self.retry_requested.emit()

    def set_state(self, state, message):
        self.state = state
        self.label.setText(message)
        self.button.setVisible(state != "ready")
        self.button.setEnabled(True)
        self.button.setText("Cancelar preparação" if state == "preparing" else "Tentar novamente")
