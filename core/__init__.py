"""Módulo central — importações preguiçosas para evitar dependências circulares."""

# Compatibilidade com versões antigas — reexporta os valores originais de config
from core.agenda import AgendaService, get_agenda_service, reset_agenda_service
from core.config import (
    ARQUIVO_AUDIO_TEMP,
    ARQUIVO_MEMORIAS,
    DIRETORIO_BASE,
    GGUF_MODELS,
    LIMITE_TEXTO_DOCUMENTO,
    MAX_HISTORICO_SESSION,
    MODELO_LLM,
    NUM_CTX,
    NUM_PREDICT,
    THRESHOLD_MEMORIA,
    TOP_MEMORIAS,
    GGUFModel,
    get_model_by_id,
)
from core.container import get_container, reset_container
from core.logging_config import get_logger, setup_logging
from core.settings import (
    CompanyModulesSettings,
    CustomerSettings,
    FeatureFlags,
    FileSettings,
    InventorySettings,
    MemorySettings,
    MobileAccessSettings,
    ModelSettings,
    NotificationSettings,
    RagSettings,
    ResponseStyleSettings,
    SecuritySettings,
    Settings,
    TelemetrySettings,
    UiSettings,
    VoiceSettings,
    get_settings,
    reset_settings,
)
