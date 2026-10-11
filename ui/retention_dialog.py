"""Diálogo PySide6 E4.4d.2: simulação assíncrona e não destrutiva."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from core.resource_access import current_principal


class RetentionPreviewDialog(QDialog):
    """Consultas de arquivos em worker para não bloquear eventos do Qt."""

    def __init__(self, *, workflow_service, parent=None):
        super().__init__(parent)
        self.service = workflow_service
        self._owner = current_principal().id
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="retention-preview")
        self._future: Future | None = None
        self._running = False
        self.setWindowTitle("Simulação de retenção — Celsius")
        self.resize(620, 510)
        self.setMinimumSize(320, 350)

        root = QVBoxLayout(self)
        heading = QLabel("Simulação de retenção de exportações")
        heading.setWordWrap(True)
        root.addWidget(heading)
        disclaimer = QLabel("Somente leitura: nenhum PDF, DOCX ou manifesto será alterado.")
        disclaimer.setWordWrap(True)
        root.addWidget(disclaimer)
        root.addWidget(QLabel("Prazo hipotético de guarda (dias)"))
        self.days = QLineEdit()
        self.days.setMaxLength(5)
        self.days.setValidator(QIntValidator(1, 36500, self))
        self.days.setPlaceholderText("Informe um prazo; não existe valor padrão aprovado")
        root.addWidget(self.days)
        self.duplicates = QCheckBox("Incluir duplicatas para revisão manual")
        root.addWidget(self.duplicates)
        actions = QHBoxLayout()
        self.simulate = QPushButton("Simular")
        self.close_button = QPushButton("Fechar")
        actions.addWidget(self.simulate)
        actions.addWidget(self.close_button)
        actions.addStretch()
        root.addLayout(actions)
        self.status = QLabel("Aguardando prazo para simulação.")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.result = QTextEdit()
        self.result.setReadOnly(True)
        self.result.setPlaceholderText("O inventário será mostrado nesta área.")
        root.addWidget(self.result, 1)
        warning = QLabel(
            "Descarte bloqueado: requer política aprovada, backup, "
            "restauração e autorização independente."
        )
        warning.setWordWrap(True)
        root.addWidget(warning)
        self._poller = QTimer(self)
        self._poller.setInterval(80)
        self._poller.timeout.connect(self._poll)
        self.simulate.clicked.connect(self._simulate)
        self.close_button.clicked.connect(self.reject)

    def _simulate(self):
        if self._running:
            return
        if self._owner != current_principal().id or current_principal().role != "admin":
            self.status.setText("Sessão administrativa não está disponível.")
            return
        raw = self.days.text().strip()
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 5 or not 1 <= int(raw) <= 36500:
            self.status.setText("Informe um prazo entre 1 e 36500 dias.")
            return
        self._running = True
        self.simulate.setEnabled(False)
        self.result.clear()
        self.status.setText("Analisando até 50 entradas locais sem bloquear a janela...")
        context = copy_context()
        self._future = self._executor.submit(
            context.run,
            self.service.simulate_quote_retention,
            min_age_days=int(raw),
            include_duplicate_review=self.duplicates.isChecked(),
            limit=50,
            offset=0,
        )
        self._poller.start()

    def _poll(self):
        future = self._future
        if future is None or not future.done():
            return
        self._poller.stop()
        self._running = False
        self.simulate.setEnabled(True)
        self._future = None
        if self._owner != current_principal().id or current_principal().role != "admin":
            self.status.setText("Conta mudou. Resultado descartado.")
            return
        try:
            preview = future.result()
            if (
                preview["can_apply"] is not False
                or preview["execution_enabled"] is not False
                or preview["mode"] != "simulation_only"
            ):
                raise ValueError("Resposta inválida: execução não está bloqueada.")
        except Exception as exc:
            # Uma falha do worker nunca deve derrubar a janela do usuário.
            self.status.setText(f"Simulação indisponível: {exc}")
            return
        self.status.setText("Simulação concluída sem alterar documentos.")
        counts = preview["counts"]
        lines = [
            f"Prazo hipotético: {preview['min_age_days_hypothetical']} dias",
            f"Revisão por prazo: {counts['review_retention']}",
            f"Revisão de duplicatas: {counts['review_duplicate']}",
            f"Investigar: {counts['manual_investigation']}",
            f"Preservar: {counts['hold']}",
            "",
        ]
        for item in preview["items"]:
            age = "idade desconhecida" if item["age_days"] is None else f"{item['age_days']} dias"
            lines.append(
                f"{item['format'] or 'Documento'} · {item['status']} · {age} · {item['decision']}"
            )
        if preview["truncated"]:
            lines.append("\nINVENTÁRIO PARCIAL. Outros documentos podem não ter sido analisados.")
        lines.append("\nDESCARTE BLOQUEADO. Pendências:")
        lines.extend(f"• {requirement}" for requirement in preview["missing_prerequisites"])
        self.result.setPlainText("\n".join(lines))

    def done(self, code):
        self._poller.stop()
        if self._future is not None:
            self._future.cancel()
            self._future = None
        self._executor.shutdown(wait=False, cancel_futures=True)
        super().done(code)
