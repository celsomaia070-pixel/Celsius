from dataclasses import dataclass, field
from pathlib import Path

from core.model_catalog import DEFAULT_LLM_MODEL, FAST_LLM_MODEL
from core.model_releases import model_releases


@dataclass(frozen=True)
class GGUFModel:
    """Represents a downloadable GGUF model."""

    id: str
    name: str
    category: str  # "multimodal", "code", "fast"
    filename: str
    hf_repo: str
    hf_file: str
    size_gb: float
    quant: str
    has_mmproj: bool = False
    mmproj_file: str = ""
    chat_format: str | None = None
    sha256: str = ""
    mmproj_sha256: str = ""
    revision: str = ""

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.quant}, {self.size_gb}GB)"


# ── Model registry ──────────────────────────────────────────────

GGUF_MODELS: list[GGUFModel] = [
    # Recomendados para Celsius PME
    GGUFModel(
        id="qwen3-8b-q4km",
        name="Qwen3 8B Instruct",
        category="balanced",
        filename="qwen3-8b-instruct-q4_k_m.gguf",
        hf_repo="Qwen/Qwen3-8B-GGUF",
        hf_file="Qwen3-8B-Q4_K_M.gguf",
        size_gb=5.2,
        quant="Q4_K_M",
        sha256="d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785",
    ),
    GGUFModel(
        id="qwen3-14b-q4km",
        name="Qwen3 14B Instruct",
        category="quality",
        filename="qwen3-14b-instruct-q4_k_m.gguf",
        hf_repo="Qwen/Qwen3-14B-GGUF",
        hf_file="Qwen3-14B-Q4_K_M.gguf",
        size_gb=8.8,
        quant="Q4_K_M",
    ),
    GGUFModel(
        id="qwen2.5-vl-3b-q4km",
        name="Qwen2.5 VL 3B",
        category="multimodal",
        filename="qwen2.5-vl-3b-q4_k_m.gguf",
        hf_repo="ggml-org/Qwen2.5-VL-3B-Instruct-GGUF",
        hf_file="Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf",
        size_gb=2.7,
        quant="Q4_K_M",
        has_mmproj=True,
        mmproj_file="mmproj-Qwen2.5-VL-3B-Instruct-f16.gguf",
    ),
    GGUFModel(
        id="deepseek-r1-distill-qwen-7b-q4km",
        name="DeepSeek R1 Distill Qwen 7B",
        category="reasoning",
        filename="deepseek-r1-distill-qwen-7b-q4_k_m.gguf",
        hf_repo="unsloth/DeepSeek-R1-Distill-Qwen-7B-GGUF",
        hf_file="DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf",
        size_gb=4.7,
        quant="Q4_K_M",
        sha256="78272d8d32084548bd450394a560eb2d70de8232ab96a725769b1f9171235c1c",
    ),
    GGUFModel(
        id="deepseek-r1-distill-qwen-14b-q4km",
        name="DeepSeek R1 Distill Qwen 14B",
        category="reasoning",
        filename="deepseek-r1-distill-qwen-14b-q4_k_m.gguf",
        hf_repo="unsloth/DeepSeek-R1-Distill-Qwen-14B-GGUF",
        hf_file="DeepSeek-R1-Distill-Qwen-14B-Q4_K_M.gguf",
        size_gb=8.8,
        quant="Q4_K_M",
    ),
    # Multimodal (visão + texto)
    GGUFModel(
        id="qwen2.5-vl-7b-q4km",
        name="Qwen2.5 VL 7B",
        category="multimodal",
        filename="qwen2.5-vl-7b-q4_k_m.gguf",
        hf_repo="ggml-org/Qwen2.5-VL-7B-Instruct-GGUF",
        hf_file="Qwen2.5-VL-7B-Instruct-Q4_K_M.gguf",
        size_gb=4.5,
        quant="Q4_K_M",
        has_mmproj=True,
        mmproj_file="mmproj-Qwen2.5-VL-7B-Instruct-f16.gguf",
        sha256="9258bf05b12686d097ff3b6b18d968ab393649780aa2b3cd67fec43d50554392",
        mmproj_sha256="c24a7f5fcfc68286f0a217023b6738e73bea4f11787a43e8238d4bb1b8604cde",
    ),
    GGUFModel(
        id="qwen2.5-vl-7b-q5km",
        name="Qwen2.5 VL 7B",
        category="multimodal",
        filename="qwen2.5-vl-7b-q5_k_m.gguf",
        hf_repo="unsloth/Qwen2.5-VL-7B-Instruct-GGUF",
        hf_file="Qwen2.5-VL-7B-Instruct-Q5_K_M.gguf",
        size_gb=5.4,
        quant="Q5_K_M",
        has_mmproj=True,
        mmproj_file="mmproj-Qwen2.5-VL-7B-Instruct-f16.gguf",
    ),
    GGUFModel(
        id="qwen2.5-vl-7b-q6k",
        name="Qwen2.5 VL 7B",
        category="multimodal",
        filename="qwen2.5-vl-7b-q6_k.gguf",
        hf_repo="unsloth/Qwen2.5-VL-7B-Instruct-GGUF",
        hf_file="Qwen2.5-VL-7B-Instruct-Q6_K.gguf",
        size_gb=6.2,
        quant="Q6_K",
        has_mmproj=True,
        mmproj_file="mmproj-Qwen2.5-VL-7B-Instruct-f16.gguf",
        sha256="15f3ccbef1e7020939d8c32501d66a777df46b1b3ace9ddec37b5d2df102a89f",
    ),
    GGUFModel(
        id="gemma3-4b-q4km",
        name="Gemma 3 4B",
        category="multimodal",
        filename="gemma-3-4b-it-Q4_K_M.gguf",
        hf_repo="bartowski/gemma-3-4b-it-GGUF",
        hf_file="gemma-3-4b-it-Q4_K_M.gguf",
        size_gb=3.2,
        quant="Q4_K_M",
        has_mmproj=True,
        mmproj_file="mmproj-gemma-3-4b-it-Q4_K_M.gguf",
    ),
    GGUFModel(
        id="qwen2.5-omni-7b-q4km",
        name="Qwen2.5 Omni 7B",
        category="multimodal",
        filename="qwen2.5-omni-7b-q4_k_m.gguf",
        hf_repo="ggml-org/Qwen2.5-Omni-7B-GGUF",
        hf_file="Qwen2.5-Omni-7B-Q4_K_M.gguf",
        size_gb=4.5,
        quant="Q4_K_M",
        has_mmproj=False,
        sha256="09883dff531dc56923a041c9c99c7c779e26ffde32caa83adeeb7502ec3b50fe",
    ),
    # Código
    GGUFModel(
        id="qwen2.5-coder-7b-q5km",
        name="Qwen2.5 Coder 7B",
        category="code",
        filename="qwen2.5-coder-7b-q5_k_m.gguf",
        hf_repo="bartowski/Qwen2.5-Coder-7B-Instruct-GGUF",
        hf_file="Qwen2.5-Coder-7B-Instruct-Q5_K_M.gguf",
        size_gb=5.4,
        quant="Q5_K_M",
    ),
    GGUFModel(
        id="qwen2.5-coder-14b-q4km",
        name="Qwen2.5 Coder 14B",
        category="code",
        filename="qwen2.5-coder-14b-q4_k_m.gguf",
        hf_repo="bartowski/Qwen2.5-Coder-14B-Instruct-GGUF",
        hf_file="Qwen2.5-Coder-14B-Instruct-Q4_K_M.gguf",
        size_gb=8.7,
        quant="Q4_K_M",
    ),
    # Rápidos (leves)
    GGUFModel(
        id="qwen2.5-3b-q8",
        name="Qwen2.5 3B",
        category="fast",
        filename="qwen2.5-3b-instruct-q8_0.gguf",
        hf_repo="bartowski/Qwen2.5-3B-Instruct-GGUF",
        hf_file="Qwen2.5-3B-Instruct-Q8_0.gguf",
        size_gb=3.4,
        quant="Q8_0",
    ),
    GGUFModel(
        id="llama3.2-3b-q5km",
        name="Llama 3.2 3B",
        category="fast",
        filename="llama-3.2-3b-instruct-q5_k_m.gguf",
        hf_repo="bartowski/Llama-3.2-3B-Instruct-GGUF",
        hf_file="Llama-3.2-3B-Instruct-Q5_K_M.gguf",
        size_gb=2.5,
        quant="Q5_K_M",
    ),
    # Potentes (MoE / grandes)
    GGUFModel(
        id="qwen3.5-35b-a3b-q4km",
        name="Qwen3.5 35B-A3B",
        category="fast",
        filename="Qwen3.5-35B-A3B-Q4_K_M.gguf",
        hf_repo="bartowski/Qwen_Qwen3.5-35B-A3B-GGUF",
        hf_file="Qwen_Qwen3.5-35B-A3B-Q4_K_M.gguf",
        size_gb=19.0,
        quant="Q4_K_M",
    ),
]


GGUF_MODELS.extend(
    [
        GGUFModel(
            id=release.id,
            name=release.name,
            category="multimodal",
            filename=release.filename,
            hf_repo=release.hf_repo,
            hf_file=release.filename,
            size_gb=release.size_gb,
            quant=release.quant,
            has_mmproj=True,
            mmproj_file=release.mmproj_file,
            sha256=release.sha256,
            mmproj_sha256=release.mmproj_sha256,
            revision=release.revision,
        )
        for release in model_releases()
    ]
)


def get_model_by_id(model_id: str) -> GGUFModel | None:
    return next((m for m in GGUF_MODELS if m.id == model_id), None)


def discover_installed_models(*resources_dirs: Path) -> list[GGUFModel]:
    """Models whose GGUF files actually exist on disk.

    Returns catalog entries whose file is present plus ephemeral entries for any
    extra ``*.gguf`` found in the given directories (e.g. ``qwen-heretic.gguf``).
    Vision projectors (``mmproj-*``) are ignored. ``resources_dirs`` are scanned
    in order and the first file with a given name wins.
    """
    files: dict[str, Path] = {}
    for directory in resources_dirs:
        directory = Path(directory)
        if not directory.is_dir():
            continue
        for path in directory.iterdir():
            if path.is_file() and path.suffix.lower() == ".gguf":
                files.setdefault(path.name, path)
    if not files:
        return []

    by_filename = {model.filename: model for model in GGUF_MODELS}
    models: list[GGUFModel] = []
    seen: set[str] = set()
    for filename in sorted(files):
        if filename.lower().startswith("mmproj-"):
            continue
        model = by_filename.get(filename)
        if model is None:
            stem = Path(filename).stem
            try:
                size_gb = round(files[filename].stat().st_size / (1024**3), 1)
            except OSError:
                size_gb = 0.0
            model = GGUFModel(
                id=stem.lower(),
                name=" ".join(stem.replace("_", " ").split()).title(),
                category="custom",
                filename=filename,
                hf_repo="",
                hf_file=filename,
                size_gb=size_gb,
                quant="local",
            )
        if model.id not in seen:
            models.append(model)
            seen.add(model.id)
    return models


# ── Settings ────────────────────────────────────────────────────


@dataclass
class Settings:
    base_dir: Path = field(default_factory=lambda: _get_base_dir())
    memorias_file: Path = field(init=False)
    chats_file: Path = field(init=False)
    inventory_file: Path = field(init=False)
    audio_temp_file: Path = field(init=False)
    audio_mic_file: Path = field(init=False)

    enabled_modules: tuple[str, ...] = ("conversas", "estoque")

    default_llm_model: str = DEFAULT_LLM_MODEL
    llm_model: str = DEFAULT_LLM_MODEL
    fast_llm_model: str = FAST_LLM_MODEL
    embedding_model: str = "qwen3-embedding-0.6b"
    whisper_model: str = "small"

    max_file_size_mb: int = 50
    doc_text_limit: int = 12000
    num_ctx: int = 16384
    num_predict: int = 8192
    max_history_session: int = 16
    memory_threshold: float = 0.15
    top_memories: int = 10
    inject_all_memories_limit: int = 15

    doc_extensions: tuple[str, ...] = (".pdf", ".docx", ".odt", ".ods", ".odp")
    image_extensions: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")
    audio_extensions: tuple[str, ...] = (".mp3", ".wav", ".ogg", ".m4a", ".flac")

    def __post_init__(self):
        self.memorias_file = self.base_dir / "memorias.json"
        self.chats_file = self.base_dir / "chats.json"
        self.inventory_file = self.base_dir / "inventory.json"
        self.audio_temp_file = self.base_dir / "temp_kfu_voice.mp3"
        self.audio_mic_file = self.base_dir / "temp_audio.wav"

    def is_module_enabled(self, module: str) -> bool:
        return module in self.enabled_modules

    @property
    def all_extensions(self) -> tuple[str, ...]:
        return self.doc_extensions + self.image_extensions + self.audio_extensions

    @property
    def file_filter(self) -> str:
        return " ".join(f"*{e}" for e in self.all_extensions)

    def set_llm_model(self, model_id: str) -> None:
        self.llm_model = model_id
        # Update backwards compat
        globals()["MODELO_LLM"] = model_id

    def get_resources_dir(self) -> Path:
        """Get path to resources directory (works with PyInstaller)."""
        return _get_base_dir() / "resources"

    def get_model_path(self, model_id: str | None = None) -> Path:
        """Get path to a GGUF model file by id. Defaults to current llm_model."""
        model_id = model_id or self.llm_model
        model = get_model_by_id(model_id)
        if model:
            return self.get_resources_dir() / model.filename
        # Fallback for legacy
        return self.get_resources_dir() / "model.gguf"

    def get_mmproj_path(self, model_id: str | None = None) -> Path | None:
        """Get path to mmproj file for vision support, if available."""
        model_id = model_id or self.llm_model
        model = get_model_by_id(model_id)
        if model and model.has_mmproj:
            path = self.get_resources_dir() / model.mmproj_file
            return path if path.exists() else None
        return None


def _get_base_dir() -> Path:
    from core.settings import _get_base_dir as get_runtime_base_dir

    return get_runtime_base_dir()


settings = Settings()


def get_settings():
    """Return the canonical pydantic settings object.

    The legacy dataclass above is kept for constants and old imports, but
    runtime code should read from core.settings so .env overrides apply
    consistently across the app.
    """
    from core.settings import get_settings as _get_canonical_settings

    return _get_canonical_settings()


# Backwards compatibility
DIRETORIO_BASE = settings.base_dir
ARQUIVO_MEMORIAS = settings.memorias_file
ARQUIVO_AUDIO_TEMP = settings.audio_temp_file
MODELO_LLM = settings.llm_model
MODELO_WHISPER = settings.whisper_model
LIMITE_TEXTO_DOCUMENTO = settings.doc_text_limit
NUM_CTX = settings.num_ctx
NUM_PREDICT = settings.num_predict
MAX_HISTORICO_SESSION = settings.max_history_session
THRESHOLD_MEMORIA = settings.memory_threshold
TOP_MEMORIAS = settings.top_memories
