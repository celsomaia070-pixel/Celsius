"""Resolve uma entrega do chat fora da thread da janela, sem executar ferramentas de IA."""

import re
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from core.resource_access import bind_principal, current_principal, current_resolver, require_module


def resolve_report_link(link: str) -> Path:
    match = re.fullmatch(r"/api/v1/reports/([a-f0-9]{8})/download", link)
    if not match:
        raise ValueError("Link de relatório inválido.")
    require_module("reports", "read")
    from core.file_security import validate_managed_path
    from core.settings import get_settings
    from core.workflows import get_workflow_service

    # O endereço resolve apenas um registro; o modelo não escolhe o caminho a abrir.
    path = validate_managed_path(
        get_workflow_service().report_file(match[1]),
        data_root=get_settings().data_dir / "reports",
    )
    if not path.is_file() or path.suffix.lower() not in {".pdf", ".docx", ".xlsx", ".md"}:
        raise ValueError("Arquivo de relatório indisponível.")
    return path


class ReportOpenSignals(QObject):
    finished = Signal(str, str)


class ReportOpenWorker(QRunnable):
    def __init__(self, link: str, *, attachment_resolver=None):
        super().__init__()
        self.setAutoDelete(False)
        self.link = link
        self.signals = ReportOpenSignals()
        self.principal = current_principal()
        self.resolver = current_resolver()
        self.attachment_resolver = attachment_resolver

    @Slot()
    def run(self):
        try:
            with bind_principal(self.principal, self.resolver):
                attachment = re.fullmatch(r"/api/v1/chat/attachments/([a-f0-9]{32})", self.link)
                if attachment and self.attachment_resolver is not None:
                    current_principal()
                    path = self.attachment_resolver(attachment[1]).path
                    if path.suffix.lower() not in {".pdf", ".docx", ".xlsx", ".md"}:
                        raise ValueError("Formato não disponível para abertura.")
                else:
                    path = resolve_report_link(self.link)
            self.signals.finished.emit(str(path), "")
        except Exception:
            self.signals.finished.emit(
                "",
                "Não foi possível abrir o relatório. Confira se o arquivo e o acesso continuam disponíveis.",
            )
