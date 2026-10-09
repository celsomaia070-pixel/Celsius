"""Testes de regressão que provam que o pipeline de documentos e os caminhos
críticos de privacidade ficam 100% locais: nenhum socket, http ou rede é permitido.

Estes testes bloqueiam todas as portas de rede conhecidas e verificam que os fluxos
principais ainda terminam com sucesso.
"""

from __future__ import annotations

import contextlib
import importlib
import urllib.request
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import numpy as np
import pytest


# ---------------------------------------------------------------------------
# Funções auxiliares
# ---------------------------------------------------------------------------

_NETWORK_MODULES = {
    "urllib3",
    "requests",
    "httpx",
    "aiohttp",
}

_BLOCKED_NAMES = {
    "socket": {"socket", "create_connection", "getaddrinfo", "socketpair"},
    "urllib.request": {"urlopen", "urlretrieve", "URLopener", "FancyURLopener"},
    "http.client": {"HTTPConnection", "HTTPSConnection"},
}


@contextlib.contextmanager
def _block_all_network():
    """Gerenciador de contexto que troca as portas de rede por falsos que lançam
    ``RuntimeError`` na hora.

    Qualquer uso inesperado de rede dentro do bloco `with` é falha de teste.

    Os clientes HTTP opcionais são carregados *antes* de remendar o `http.client`
    para que a herança deles use as classes reais.
    """
    originals: dict[tuple[str, str], Any] = {}

    def fake(*_args, **_kwargs):
        raise RuntimeError("RED FLAG: network call attempted in document pipeline / offline path")

    # Carrega primeiro os clientes HTTP opcionais para o uso de
    # socket/http reais nas subclasses no nível do módulo.
    for mod_name in _NETWORK_MODULES:
        with contextlib.suppress(ImportError):
            importlib.import_module(mod_name)

    try:
        for mod_name, attrs in _BLOCKED_NAMES.items():
            mod = importlib.import_module(mod_name)
            for attr in attrs:
                if hasattr(mod, attr):
                    originals[(mod_name, attr)] = getattr(mod, attr)
                    setattr(mod, attr, fake)

        # Atalhos de módulo (request/get/post/put/delete/head/patch) do requests/urllib3/httpx
        for mod_name in _NETWORK_MODULES:
            try:
                mod = importlib.import_module(mod_name)
            except ImportError:
                continue
            for attr in ("request", "get", "post", "put", "delete", "head", "patch"):
                if hasattr(mod, attr):
                    originals[(mod_name, attr)] = getattr(mod, attr)
                    setattr(mod, attr, fake)
        yield
    finally:
        for (mod_name, attr), orig in originals.items():
            mod = importlib.import_module(mod_name)
            setattr(mod, attr, orig)


class _FakeEmbedder:
    """Substituto leve do SentenceTransformer usado só nos testes."""

    def __init__(self, dim: int = 8):
        self.dim = dim

    def encode(self, texts: list[str], show_progress_bar: bool = False) -> np.ndarray:
        import hashlib
        import re

        vectors = []
        for text in texts:
            vec = np.zeros(self.dim, dtype=np.float32)
            for token in re.findall(r"[a-z0-9]+", text.lower()):
                seed = int(hashlib.sha256(token.encode("utf-8")).hexdigest()[:8], 16)
                vec[seed % self.dim] += 1.0
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            vectors.append(vec)
        return np.stack(vectors)


# ---------------------------------------------------------------------------
# Processador de texto
# ---------------------------------------------------------------------------


class TestTextProcessorOffline:
    def test_process_txt_without_network(self, tmp_path: Path):
        sample = tmp_path / "nota_fiscal.txt"
        sample.write_text("Item: caneta azul  Qtd: 12  Valor: R$ 3,50", encoding="utf-8")

        from processors import processar_arquivo

        with _block_all_network():
            result = processar_arquivo(str(sample), base_dir=tmp_path)

        assert "caneta azul" in result
        assert "R$ 3,50" in result


class TestDocxProcessorOffline:
    def test_process_docx_without_network(self, tmp_path: Path):
        try:
            from docx import Document as DocxDocument
        except ImportError:
            pytest.skip("python-docx not installed")

        sample = tmp_path / "contrato.docx"
        doc = DocxDocument()
        doc.add_paragraph("Clausula 1: O fornecedor se compromete a entregar 500 unidades.")
        doc.save(str(sample))

        from processors import processar_arquivo

        with _block_all_network():
            result = processar_arquivo(str(sample), base_dir=tmp_path)

        assert "fornecedor" in result.lower()
        assert "500 unidades" in result


# ---------------------------------------------------------------------------
# Indexação e busca do RAG
# ---------------------------------------------------------------------------


class TestRAGOffline:
    @pytest.fixture
    def rag_service(self, tmp_path: Path, monkeypatch):
        """Cria um RAGService com vetores falsos e sem reordenação."""
        import ai.rag as rag_mod
        from core.circuit_breaker import get_circuit_breaker
        from core.settings import Settings

        for breaker_name in ("rag:search", "rag:index"):
            get_circuit_breaker(breaker_name).reset()

        fake_embedder = _FakeEmbedder(dim=8)
        monkeypatch.setattr(rag_mod, "create_sentence_transformer", lambda _name: fake_embedder)

        settings = Settings(
            base_dir=tmp_path,
            data_dir=tmp_path / "data",
        )
        settings.customer.local_offline_required = True

        svc = rag_mod.RAGService(settings=settings)
        svc._enable_reranking = False  # avoid loading CrossEncoder
        yield svc
        svc.close()
        for breaker_name in ("rag:search", "rag:index"):
            get_circuit_breaker(breaker_name).reset()

    def test_index_and_search_without_network(self, rag_service):
        text = (
            "Contrato de prestacao de servicos entre a empresa ABC Ltda e o fornecedor XYZ. "
            "O objeto deste contrato e a entrega mensal de materiais de escritorio. "
            "O valor total mensal e de R$ 4.500,00 com prazo de pagamento em 30 dias."
        )

        with _block_all_network():
            chunk_count = rag_service.index_document(text, "contrato_abc_xyz")
            results = rag_service.search_context("valor total do contrato")

        assert chunk_count > 0
        assert len(results) > 0
        assert any("4.500" in r for r in results)

    def test_list_documents_without_network(self, rag_service):
        rag_service.index_document("Documento teste", "doc_teste")

        with _block_all_network():
            listing = rag_service.list_documents()

        assert "doc_teste" in listing


# ---------------------------------------------------------------------------
# Sem telemetria no contexto do app
# ---------------------------------------------------------------------------


class TestAppContextOfflineMode:
    def test_bootstrap_logging_skips_telemetry_when_offline(self, tmp_path: Path, monkeypatch):
        """A telemetria NÃO pode iniciar quando local_offline_required=True."""
        import core.app_context as ac_mod
        from core.settings import Settings

        call_tracker: dict[str, bool] = {"called": False}

        def _spy_init(**_kwargs):
            call_tracker["called"] = True

        monkeypatch.setattr(ac_mod, "setup_logging", lambda **_: None)
        monkeypatch.setattr(ac_mod, "enable_faulthandler", lambda *_a: None)
        monkeypatch.setattr(ac_mod, "init_telemetry", _spy_init)
        monkeypatch.setattr(ac_mod, "get_container", lambda: None)

        settings = Settings(
            base_dir=tmp_path,
            data_dir=tmp_path / "data",
        )
        settings.customer.local_offline_required = True
        settings.telemetry.enabled = True
        ac_mod.CelsiusAppContext(settings=settings)._bootstrap_logging(settings)

        assert call_tracker["called"] is False, (
            "init_telemetry was called despite local_offline_required=True"
        )

    def test_start_emits_offline_notice(self, tmp_path: Path, monkeypatch):
        """Mostra aviso de modo offline quando local_offline_required=True."""
        import core.app_context as ac_mod
        from core.app_context import CelsiusAppContext
        from core.settings import Settings

        reported: list[str] = []

        monkeypatch.setattr(ac_mod, "setup_logging", lambda **_: None)
        monkeypatch.setattr(ac_mod, "enable_faulthandler", lambda *_a: None)
        monkeypatch.setattr(ac_mod, "init_telemetry", lambda **_: None)
        monkeypatch.setattr(ac_mod, "get_container", lambda: None)
        monkeypatch.setattr(ac_mod, "shutdown_telemetry", lambda: None)
        monkeypatch.setattr(
            ac_mod,
            "start_for_settings",
            lambda *_a, **_kw: (MagicMock(stop=lambda: None), None),
        )
        monkeypatch.setattr(ac_mod, "get_mobile_runtime", lambda: MagicMock())
        monkeypatch.setattr(CelsiusAppContext, "_prepare_model", lambda self, _s: True)
        monkeypatch.setattr(
            CelsiusAppContext,
            "_start_web_server",
            lambda self, _s: setattr(self, "web_api_server", MagicMock(stop=lambda: None)),
        )

        settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
        settings.customer.local_offline_required = True
        settings.telemetry.enabled = True  # should be suppressed
        settings.hardware.auto_detect = False
        settings.mobile.enabled = False
        settings.features.multi_agent = False
        settings.features.voice_input = False
        monkeypatch.setattr(type(settings), "save_local_preferences", lambda self: None)

        ctx = CelsiusAppContext(settings=settings)

        class _StatusCollector:
            def __call__(self, msg: str) -> None:
                reported.append(msg)

        ctx._status = _StatusCollector()
        assert ctx.start() is True
        assert any("OFF-LINE" in msg.upper() for msg in reported), (
            f"Expected an OFF-LINE notice in startup messages, got: {reported}"
        )


# ---------------------------------------------------------------------------
# Segurança: base_dir segue sempre autorizado
# ---------------------------------------------------------------------------


class TestSecurityBaseDirAlwaysAuthorized:
    def test_base_dir_still_readable_when_extra_roots_configured(self, tmp_path: Path, monkeypatch):
        """O base_dir nunca pode ficar inacessível mesmo com raízes extras."""
        import ai.tools
        from ai.tools import _validate_path
        from core.settings import SecuritySettings, Settings

        extra = tmp_path / "extra"
        extra.mkdir()
        file_in_base = tmp_path / "nota.txt"
        file_in_base.write_text("conteudo", encoding="utf-8")

        settings = Settings(
            base_dir=tmp_path,
            security=SecuritySettings(allowed_file_roots=(str(extra),)),
        )
        monkeypatch.setattr(ai.tools, "get_settings", lambda: settings)

        assert _validate_path(str(file_in_base)) == file_in_base.resolve()

    def test_explicit_root_file_accessible(self, tmp_path: Path, monkeypatch):
        """Arquivos numa raiz configurada precisam poder ser lidos."""
        import ai.tools
        from ai.tools import _validate_path
        from core.settings import SecuritySettings, Settings

        extra = tmp_path / "empresa"
        extra.mkdir()
        file_in_extra = extra / "relatorio.txt"
        file_in_extra.write_text("relatorio ok", encoding="utf-8")

        settings = Settings(
            base_dir=tmp_path / "base",
            security=SecuritySettings(allowed_file_roots=(str(extra),)),
        )
        monkeypatch.setattr(ai.tools, "get_settings", lambda: settings)

        assert _validate_path(str(file_in_extra)) == file_in_extra.resolve()

    def test_outside_roots_still_rejected(self, tmp_path: Path, monkeypatch):
        """Arquivos fora do base_dir e das raízes seguem bloqueados."""
        import ai.tools
        from ai.tools import _validate_path
        from core.settings import SecuritySettings, Settings

        extra = tmp_path / "empresa"
        extra.mkdir()
        outside = tmp_path / "fora"
        outside.mkdir()
        secret = outside / "segredo.txt"
        secret.write_text("private", encoding="utf-8")

        settings = Settings(
            base_dir=tmp_path / "base",
            security=SecuritySettings(allowed_file_roots=(str(extra),)),
        )
        monkeypatch.setattr(ai.tools, "get_settings", lambda: settings)

        with pytest.raises(PermissionError):
            _validate_path(str(secret))
