# Configuração e peças de teste (fixtures)
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Adiciona a raiz do projeto ao caminho de busca
sys.path.insert(0, str(Path(__file__).parent.parent))

import contextlib
import os
import tempfile

# ---------------------------------------------------------------------------
# Isolamento dos testes.
#
# Isto precisa ser definido no momento da importação, antes de importar
# qualquer módulo `core.*`: `core.settings` cria o objeto global de
# configurações na primeira importação e, sem isto, leria o arquivo real
# `data/celsius_settings.json` do desenvolvedor, o que prenderia os testes
# ao modelo usado nesta máquina sem avisar.
#
# O código de produção respeita estas mesmas trocas (veja
# `Settings.local_preferences_file` e `default_outcomes_path`), então os testes
# nunca leem nem escrevem dados reais do usuário.
# ---------------------------------------------------------------------------

_TEST_ISOLATION_DIR = tempfile.mkdtemp(prefix="celsius-tests-")

# O arquivo real `data/celsius_settings.json` do usuário prende o modelo usado
# nesta máquina, o que deixava os testes do roteador dependentes da máquina.
# Apontar o arquivo de preferências para um arquivo temporário vazio basta:
# o `Settings` volta então para os padrões documentados. O modelo NÃO é forçado
# por variável de ambiente de propósito, pois o ambiente deve continuar vencendo
# o arquivo nos demais testes (veja test_save_and_load_model_pin).
os.environ.setdefault(
    "CELSIUS_PREFERENCES_FILE", str(Path(_TEST_ISOLATION_DIR) / "celsius_settings.json")
)
os.environ.setdefault(
    "CELSIUS_CUSTOMER_PROFILE_FILE", str(Path(_TEST_ISOLATION_DIR) / "customer_profile.json")
)
os.environ["CELSIUS_MEMORIAS_FILE"] = str(Path(_TEST_ISOLATION_DIR) / "memorias.json")

# A camada de decisão é testada de forma direta em tests/test_decisions.py;
# deixe-a desligada por padrão para nenhum teste depender de um kev.serve ativo.
os.environ.setdefault("CELSIUS_DECISION_ENABLED", "false")
os.environ.setdefault("CELSIUS_DECISION__ENABLED", "false")

# A política de acesso explícito a módulos é uma flag de rollout (padrão off).
# Testes que precisam dela ligada configuram explicitamente; o .env local da
# máquina não deve vazar para a suíte.
os.environ.setdefault("CELSIUS_AGENT__EXPLICIT_MODULE_ACCESS", "false")

# Sem telemetria durante os testes.
os.environ.setdefault("CELSIUS_TELEMETRY_ENABLED", "false")

# Verifica se o PySide6 está instalado de verdade (não só simulado)
_PYSIDE6_AVAILABLE = False
with contextlib.suppress(Exception):
    from PySide6.QtCore import QObject  # noqa: F401

    _PYSIDE6_AVAILABLE = True

# ---------------------------------------------------------------------------
# Simula dependências pesadas que `core/__init__.py` e `core/container.py` puxam.
# Isto precisa ser injetado ANTES que qualquer importação de `core.*` dispare a cadeia.
# ---------------------------------------------------------------------------

_HEAVY_MODULES = [
    # Módulo só de Unix
    "resource",
    # PySide6 — simular só se não estiver instalado direito
    # "PySide6", "PySide6.QtCore", "PySide6.QtWidgets", "PySide6.QtGui",
    # "PySide6.QtSvg", "PySide6.QtSvgWidgets",
    # llama-cpp
    "llama_cpp",
    # structlog
    "structlog",
    # Fala / áudio
    "speech_recognition",
    "sounddevice",
    "whisper",
    "pydub",
    "pygame",
    "edge_tts",
    # ML / IA - simula sentence_transformers na borda, não a raiz transformers
    "sentence_transformers",
    # Outras dependências pesadas
    "playwright",
    "feedparser",
    # Módulos do projeto com dependências pesadas no init
    "core.llama_cpp",
    "core.rag",
    "ai.agents",
    "ai.browser",
    "workers.mic_worker",
    "workers.tts_worker",
    "workers.code_worker",
    "workers.windows_sandbox",
]

for _mod_name in _HEAVY_MODULES:
    if _mod_name not in sys.modules:
        sys.modules[_mod_name] = MagicMock()

# Dá a `core.llama_cpp` os nomes que o `__init__.py` espera
_llama = sys.modules["core.llama_cpp"]
_llama.get_llama = MagicMock()
# Explicitly register attributes patched by multiple test modules. An implicit
# MagicMock child may be deleted by monkeypatch teardown, breaking later tests.
_llama.get_llama_manager = MagicMock()
_llama.get_llama_client_config = MagicMock()
_llama.start_llama_server = MagicMock()
_llama.stop_llama_server = MagicMock()
_llama.switch_llama_model = MagicMock()
_llama.LlamaManager = type("LlamaManager", (), {})
_llama.MultiModelManager = type("MultiModelManager", (), {})
_llama.ModelRouter = type("ModelRouter", (), {})


_core_rag = sys.modules["core.rag"]
_core_rag.RAGService = type("RAGService", (), {})

_agents = sys.modules["ai.agents"]
_agents.classificar_tarefa = MagicMock()
_agents._compute_agent_embeddings = MagicMock()

_sentence_transformers = sys.modules["sentence_transformers"]
_sentence_transformers.SentenceTransformer = MagicMock()

_container_mod = sys.modules.get("core.container")
if _container_mod is not None and hasattr(_container_mod, "get_container"):
    pass
else:
    _container_mod = MagicMock()
    _container_mod.get_container = MagicMock()
    _container_mod.reset_container = MagicMock()
    sys.modules["core.container"] = _container_mod

_code_worker = sys.modules["workers.code_worker"]
_code_worker.executar_codigo = MagicMock()
_code_worker.CodeWorker = type("CodeWorker", (), {})


@pytest.fixture(scope="session")
def settings():
    from core.config import get_settings

    return get_settings()


@pytest.fixture
def temp_dir(tmp_path):
    """Oferece uma pasta temporária para os testes."""
    return tmp_path


def pytest_collection_modifyitems(config, items):
    """Pula os testes de interface quando o PySide6 não está instalado direito."""
    if not _PYSIDE6_AVAILABLE:
        skip_pyside = pytest.mark.skip(reason="PySide6 not properly installed")
        for item in items:
            if "test_ui" in str(item.fspath):
                item.add_marker(skip_pyside)


def pytest_unconfigure(config):
    """Finalize headless Qt objects before Python unloads PySide6 on Linux.

    The hosted Linux suite completes all assertions but can segfault later
    while Qt shared QObjects are finalized at interpreter shutdown. Drain
    deferred deletes while QApplication is still alive; this does not skip
    any tests, bypass failure codes or reduce coverage.
    """
    if sys.platform != "linux" or os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        return
    if not _PYSIDE6_AVAILABLE:
        return
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    app.closeAllWindows()
    for _ in range(3):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
        gc.collect()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
