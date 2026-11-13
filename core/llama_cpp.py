"""Ponte única para inferência GGUF local com Vulkan/GPU e fallback controlado.

O restante do projeto conversa com este módulo em vez de instanciar Llama
diretamente. Aqui ficam carga, streaming, cancelamento, locks e métricas do
backend efetivo.
"""

import atexit
import gc
import io
import logging
import re
import sys
import threading
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from llama_cpp import Llama
from llama_cpp.llama_chat_format import Llava15ChatHandler, MTMDChatHandler, Qwen25VLChatHandler

from core.config import get_model_by_id
from core.file_validation import validate_image_content
from core.inference_guard import LockedIterator
from core.metrics import MetricNames, get_metrics
from core.model_releases import get_release, safe_batch
from core.network_security import validate_public_http_url
from core.operation_control import (
    OperationCancelled,
    OperationTimeoutError,
    acquire_cancellable,
    cancellable_lock,
    check_control,
)
from core.settings import get_settings
from core.turn_metrics import current_metrics, phase

logger = logging.getLogger(__name__)

_LOAD_DEFAULTS = {
    "n_gpu_layers": -1,
    "n_ctx": 8192,
    "n_batch": 1024,
    "n_threads": 0,
    "use_mmap": True,
    "use_mlock": True,
    "offload_kqv": True,
    "flash_attn": True,
}


def _reject_llama_cache(llm: Any) -> None:
    """Fail closed if a native Llama instance enables inference caching.

    llama-cpp-python 0.3.36 initializes cache to None. Its optional
    diskcache-backed cache can deserialize pickle from disk, so the Celsius
    runtime does not accept ANY attached completion cache. This is a defense
    in depth, not a fix for the upstream diskcache dependency.
    """
    if getattr(llm, "cache", None) is None:
        return
    try:
        close = getattr(llm, "close", None)
        if callable(close):
            close()
    except Exception:
        logger.exception("Falha ao liberar o backend com cache de inferencia proibido")
    raise RuntimeError("Cache de inferencia llama_cpp proibido na instalacao Celsius.")


def _system_info_backends() -> list[str] | None:
    """Resumo parcial do binding; alguns builds omitem Vulkan mesmo com offload ativo."""
    try:
        from llama_cpp import llama_print_system_info

        info = llama_print_system_info()
        if isinstance(info, bytes):
            info = info.decode("utf-8", errors="replace")
        if not isinstance(info, str):
            return None
        return [
            name
            for name in ("cpu", "vulkan", "cuda", "metal", "sycl", "hip")
            if re.search(rf"\b{name}\b", info, re.I)
        ]
    except Exception:
        return None


try:
    from PIL import Image

    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False


def _gpu_offload_supported() -> bool | None:
    """Report whether the installed llama.cpp build exposes a GPU backend."""
    try:
        from llama_cpp import llama_cpp as backend

        supports_gpu = getattr(backend, "llama_supports_gpu_offload", None)
        return bool(supports_gpu()) if callable(supports_gpu) else None
    except Exception as exc:
        logger.debug("Nao foi possivel consultar o backend de GPU: %s", exc)
        return None


def _native_context_diagnostics(model) -> dict:
    """Consulta o microbatch real; parâmetros KV não provam localização ou memória alocada."""
    try:
        from llama_cpp import llama_cpp as backend

        context = getattr(getattr(model, "_ctx", None), "ctx", None)
        parameters = getattr(model, "context_params", None)
        known_pointer = isinstance(context, backend.llama_context_p_ctypes) or (
            type(context) is int and isinstance(parameters, backend.llama_context_params)
        )
        if not known_pointer or not context:
            return {}
        result = {"effective_microbatch": int(backend.llama_n_ubatch(context))}
        if isinstance(parameters, backend.llama_context_params):
            result["requested_kv_type_k"] = int(parameters.type_k)
            result["requested_kv_type_v"] = int(parameters.type_v)
        return result
    except Exception:
        return {}


class _PILImageLoaderMixin:
    """Mixin providing Pillow-based image loading for chat handlers."""

    def _load_image(self, image_url: str) -> bytes:
        max_bytes = 20 * 1024 * 1024
        if image_url.startswith("data:"):
            import base64

            header, data = image_url.split(",", 1)
            if len(data) > (max_bytes * 4 // 3) + 16:
                raise ValueError("Imagem excede o limite de 20 MB.")
            image_bytes = base64.b64decode(data)
            if len(image_bytes) > max_bytes:
                raise ValueError("Imagem excede o limite de 20 MB.")
            validate_image_content(image_bytes)
            if PIL_AVAILABLE:
                try:
                    img = Image.open(io.BytesIO(image_bytes))
                    img_ref: Any = img
                    if img_ref.mode in ("RGBA", "LA", "P"):
                        img_ref = img_ref.convert("RGB")
                    out = io.BytesIO()
                    img_ref.save(out, format="JPEG", quality=90)
                    return out.getvalue()
                except Exception as e:
                    logger.warning("PIL image conversion failed: %s", e)
            return image_bytes
        else:
            validated_url = validate_public_http_url(image_url)

            class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
                def redirect_request(
                    self,
                    req: Any,
                    fp: Any = None,
                    code: int = 0,
                    msg: str = "",
                    headers: Any = None,
                    newurl: str = "",
                ) -> Any:
                    validate_public_http_url(newurl)
                    return super().redirect_request(req, fp, code, msg, headers, newurl)

            request = urllib.request.Request(
                validated_url,
                headers={"User-Agent": "Celsius/1.0 image-loader"},
            )
            opener = urllib.request.build_opener(SafeRedirectHandler())
            with opener.open(request, timeout=10) as response:
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > max_bytes:
                    raise ValueError("Imagem excede o limite de 20 MB.")
                payload = response.read(max_bytes + 1)
            if len(payload) > max_bytes:
                raise ValueError("Imagem excede o limite de 20 MB.")
            validate_image_content(payload)
            return bytes(payload)


class Qwen25VLChatHandlerWithPIL(_PILImageLoaderMixin, Qwen25VLChatHandler):
    """Qwen2.5-VL handler with Pillow support for more image formats."""

    @property
    def chat_format(self) -> str:
        return "qwen2-vl"


class Llava15ChatHandlerWithPIL(_PILImageLoaderMixin, Llava15ChatHandler):
    """LLaVA handler with Pillow support for more image formats."""

    @property
    def chat_format(self) -> str:
        return "llava-1-5"


class _ImageBudgetBinding:
    def __init__(self, binding, tokens):
        self.binding, self.tokens = binding, tokens

    def __getattr__(self, name):
        return getattr(self.binding, name)

    def mtmd_context_params_default(self):
        params = self.binding.mtmd_context_params_default()
        params.image_min_tokens = self.tokens
        params.image_max_tokens = self.tokens
        return params


class MetadataMTMDChatHandler(_PILImageLoaderMixin, MTMDChatHandler):
    """Use the GGUF template and per-instance vision settings, without global patches."""

    _mtmd_cpp: Any

    def __init__(self, *, release, **kwargs):
        super().__init__(**kwargs)
        self.release = release
        if release.image_tokens:
            self._mtmd_cpp = _ImageBudgetBinding(self._mtmd_cpp, release.image_tokens)

    def __call__(self, **kwargs):
        from core.model_messages import normalize_model_messages, template_requires_argument_mapping

        native = kwargs["llama"]
        # Gemma uses non-causal image chunks: exceeding the native microbatch aborts C++.
        microbatch = _native_context_diagnostics(native).get("effective_microbatch", 512)
        if native.n_batch > min(self.release.max_batch, microbatch):
            raise ValueError("Lote visual acima do perfil validado; recarregue o modelo.")
        template = native.metadata.get("tokenizer.chat_template", "")
        messages = normalize_model_messages(
            kwargs["messages"],
            tool_arguments_as_mapping=(
                self.release.tool_protocol == "gemma4"
                or template_requires_argument_mapping(template)
            ),
        )
        if self.release.image_first:
            messages = [
                dict(
                    message,
                    content=sorted(
                        message["content"],
                        key=lambda part: (
                            0 if isinstance(part, dict) and part.get("type") == "image_url" else 1
                        ),
                    ),
                )
                if isinstance(message.get("content"), list)
                else message
                for message in messages
            ]
        kwargs["messages"] = messages
        kwargs.setdefault("enable_thinking", False)
        return super().__call__(**kwargs)


class LlamaManager:
    """Manages embedded Llama model using llama-cpp-python with Vulkan support."""

    def __init__(self) -> None:
        self._llm: Llama | None = None
        self._chat_handler: Callable[..., Any] | None = None
        self._started = False
        self._current_model_id: str | None = None
        self._on_model_changed: Callable[[str], None] | None = None
        self._inference_lock = threading.Lock()
        self._configured_gpu_layers: int | None = None
        self._gpu_available: bool | None = None
        self._cpu_fallback = False
        self._loading = False
        self._last_load_error_type: str | None = None
        self._load_request: dict[str, Any] | None = None
        self._runtime_details: dict[str, Any] = {}
        self._prompt_formatter: Any = None
        self._prompt_formatter_key: tuple[int, str, int, int] | None = None

    def _ensure_uncached_before_inference_unlocked(self) -> None:
        """Reject a cache attached after loading, while holding the inference lock.

        Only Celsius entry points are covered. This does not sandbox third-party
        code or remediate the vulnerable upstream diskcache dependency.
        """
        native = self._llm
        if native is None:
            return
        try:
            _reject_llama_cache(native)
        except RuntimeError:
            # _reject_llama_cache already attempted native.close(). Never
            # call _stop_unlocked here: that would close the same object twice.
            self._llm = None
            self._chat_handler = None
            self._started = False
            self._current_model_id = None
            self._load_request = None
            self._runtime_details = {}
            self._prompt_formatter = None
            self._prompt_formatter_key = None
            self._configured_gpu_layers = None
            self._cpu_fallback = False
            raise

    def runtime_info(self) -> dict:
        return {
            "loaded": self._llm is not None,
            "loading": getattr(self, "_loading", False),
            "last_load_error_type": getattr(self, "_last_load_error_type", None),
            "model_id": self._current_model_id,
            "gpu_offload_available": self._gpu_available,
            "configured_gpu_layers": self._configured_gpu_layers,
            "cpu_fallback": self._cpu_fallback,
            "inference_busy": self._inference_lock.locked(),
            **self._runtime_details,
        }

    def configuration_matches(self, *, model_id=None, **kwargs) -> bool:
        request = {key: kwargs.get(key, value) for key, value in _LOAD_DEFAULTS.items()}
        request["n_batch"] = safe_batch(model_id or get_settings().llm_model, request["n_batch"])
        return bool(
            self._started
            and self._llm is not None
            and self._current_model_id == (model_id or get_settings().llm_model)
            and self._load_request == request
        )

    def prompt_token_count(
        self, messages, *, tools=None, allow_reasoning=True, should_cancel=None, deadline=None
    ):
        """Conta o template GGUF textual conhecido; formatos customizados retornam indisponível."""
        with cancellable_lock(self._inference_lock, should_cancel=should_cancel, deadline=deadline):
            self._ensure_uncached_before_inference_unlocked()
            native = self._llm
            if (
                native is None
                or native.chat_handler is not None
                or native.chat_format != "chat_template.default"
            ):
                return None
            template = native.metadata.get("tokenizer.chat_template")
            if not isinstance(template, str) or any(
                not isinstance(m.get("content"), str) for m in messages
            ):
                return None
            from llama_cpp.llama_chat_format import Jinja2ChatFormatter

            def token_text(token):
                return native._model.token_get_text(token) if token != -1 else ""

            from core.model_messages import (
                normalize_model_messages,
                template_requires_argument_mapping,
            )

            messages = normalize_model_messages(
                messages, tool_arguments_as_mapping=template_requires_argument_mapping(template)
            )
            key = (id(native), template, native.token_bos(), native.token_eos())
            # Cache só do template compilado; perguntas e documentos não ficam armazenados.
            if self._prompt_formatter_key != key:
                self._prompt_formatter = Jinja2ChatFormatter(
                    template=template, bos_token=token_text(key[2]), eos_token=token_text(key[3])
                )
                self._prompt_formatter_key = key
            formatter = self._prompt_formatter
            options = (
                {"enable_thinking": False}
                if not allow_reasoning and self.supports_brief_template()
                else {}
            )
            rendered = formatter(
                messages=messages, tools=tools, tool_choice="auto" if tools else None, **options
            )
            tokens = len(
                native.tokenize(
                    rendered.prompt.encode("utf-8"),
                    add_bos=not rendered.added_special,
                    special=True,
                )
            )
            check_control(should_cancel, deadline)
            return tokens

    @property
    def current_model_id(self) -> str | None:
        return self._current_model_id

    def set_model_changed_callback(self, callback: Callable[[str], None]) -> None:
        self._on_model_changed = callback

    def _get_resource_path(self, filename: str) -> Path:
        """Get path to bundled resource (works with PyInstaller)."""
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).parent
        else:
            base = Path(__file__).parent.parent
        return base / "resources" / filename

    def _get_model_path(self, model_id: str | None = None) -> Path:
        """Get path to GGUF model file."""
        settings = get_settings()
        return settings.get_model_path(model_id)

    def _get_mmproj_path(self, model_id: str | None = None) -> Path | None:
        """Get path to mmproj file for vision support (optional)."""
        settings = get_settings()
        return settings.get_mmproj_path(model_id)

    def start(
        self,
        model_id: str | None = None,
        n_gpu_layers: int = -1,
        n_ctx: int = 8192,
        n_batch: int = 1024,
        n_threads: int = 0,
        use_mmap: bool = True,
        use_mlock: bool = True,
        offload_kqv: bool = True,
        flash_attn: bool = True,
        verbose: bool = False,
        should_cancel=None,
        deadline=None,
    ) -> bool:
        """Initialize the model while no inference is using its native context."""
        active_metrics = current_metrics()
        if active_metrics:
            active_metrics.model_state = (
                "warm" if self._llm and self._current_model_id == model_id else "cold"
            )
        acquire_cancellable(
            self._inference_lock,
            should_cancel=should_cancel,
            deadline=deadline,
            phase_name="model_wait",
        )
        original_native = self._llm
        previous_model = self._current_model_id
        previous_request = dict(self._load_request) if self._load_request else None
        self._loading = True
        try:
            check_control(should_cancel, deadline)
            with phase("model_load"):
                started = self._start_unlocked(
                    model_id=model_id,
                    n_gpu_layers=n_gpu_layers,
                    n_ctx=n_ctx,
                    n_batch=n_batch,
                    n_threads=n_threads,
                    use_mmap=use_mmap,
                    use_mlock=use_mlock,
                    offload_kqv=offload_kqv,
                    flash_attn=flash_attn,
                    verbose=verbose,
                )
            check_control(should_cancel, deadline)
            self._last_load_error_type = None
            return started
        except (OperationCancelled, OperationTimeoutError) as exc:
            # A native constructor cannot be interrupted safely. If control
            # expired during loading, release only a newly constructed model;
            # preserve an earlier still-loaded instance on cache hits.
            if self._llm is not original_native:
                self._stop_unlocked()
            self._last_load_error_type = type(exc).__name__
            raise
        except Exception as exc:
            # Keep a verified previous model when the replacement path failed
            # before the old instance was released. Do not expose paths.
            if not self._started and self._llm is not original_native:
                # A constructor can succeed and a later diagnostic can fail.
                # Do not leave that uncommitted native context resident.
                self._stop_unlocked()
            if previous_model and previous_request and not self._started:
                try:
                    self._start_unlocked(model_id=previous_model, **previous_request)
                    logger.warning("Modelo anterior restaurado após falha de atualização.")
                except Exception:
                    logger.exception("Não foi possível restaurar o modelo anterior.")
            self._last_load_error_type = type(exc).__name__
            raise
        finally:
            self._loading = False
            self._inference_lock.release()

    def _start_unlocked(
        self,
        model_id: str | None = None,
        n_gpu_layers: int = -1,
        n_ctx: int = 8192,
        n_batch: int = 1024,
        n_threads: int = 0,
        use_mmap: bool = True,
        use_mlock: bool = True,
        offload_kqv: bool = True,
        flash_attn: bool = True,
        verbose: bool = False,
    ) -> bool:
        """Initialize Llama model with GPU acceleration via Vulkan."""
        model_id = model_id or get_settings().llm_model
        n_batch = safe_batch(model_id, n_batch)
        # If same model already loaded, skip
        request = {
            "n_gpu_layers": n_gpu_layers,
            "n_ctx": n_ctx,
            "n_batch": n_batch,
            "n_threads": n_threads,
            "use_mmap": use_mmap,
            "use_mlock": use_mlock,
            "offload_kqv": offload_kqv,
            "flash_attn": flash_attn,
        }
        if self.configuration_matches(model_id=model_id, **request):
            return True

        settings = get_settings()
        model_id = model_id or settings.llm_model

        model_path = self._get_model_path(model_id)
        if not model_path.exists():
            raise FileNotFoundError(
                f"Model file not found at {model_path}\n"
                f"Baixe o modelo no seletor de LLM ou coloque o arquivo GGUF na pasta resources/"
            )

        from core.model_downloader import verify_registered_model

        logger.info("Verificando integridade do modelo %s", model_id)
        verify_registered_model(model_id, model_path)

        mmproj_path = self._get_mmproj_path(model_id)
        model_obj = get_model_by_id(model_id)
        release = get_release(model_id)
        if release and mmproj_path is None:
            raise FileNotFoundError("Projetor visual ausente; instale o modelo completo.")
        if mmproj_path:
            from core.model_downloader import verify_registered_mmproj

            verify_registered_mmproj(model_id, mmproj_path)

        # Arquivo ausente/corrompido não deve descartar um modelo saudável já carregado.
        if self._started and self._llm is not None:
            self._stop_unlocked()

        # Auto-detect CPU threads if not specified
        # Use half the cores to avoid contention with GPU inference
        if n_threads <= 0:
            import os

            n_threads = max(1, (os.cpu_count() or 4) // 2)

        # Vision support (mmproj)
        chat_format = model_obj.chat_format if model_obj else None

        if mmproj_path:
            if release:
                self._chat_handler = MetadataMTMDChatHandler(
                    release=release, clip_model_path=str(mmproj_path), verbose=verbose
                )
            elif model_obj and "qwen" in model_obj.name.lower() and "vl" in model_obj.name.lower():
                self._chat_handler = Qwen25VLChatHandlerWithPIL(
                    clip_model_path=str(mmproj_path),
                    verbose=verbose,
                )
            else:
                self._chat_handler = Llava15ChatHandlerWithPIL(
                    clip_model_path=str(mmproj_path),
                    verbose=verbose,
                )
            chat_handler = self._chat_handler
            logger.info(
                "Vision handler created: %s for %s",
                type(self._chat_handler).__name__,
                model_id,
            )
        else:
            chat_handler = None
            if model_obj and model_obj.has_mmproj:
                logger.warning("mmproj file not found for %s at %s", model_id, mmproj_path)

        # Initialize Llama - try GPU first, fall back to CPU on crash
        gpu_offload_supported = _gpu_offload_supported()
        self._gpu_available = gpu_offload_supported
        self._configured_gpu_layers = 0 if gpu_offload_supported is False else n_gpu_layers
        self._cpu_fallback = n_gpu_layers != 0 and gpu_offload_supported is False
        fallback_reason = "gpu_unavailable" if self._cpu_fallback else None
        if n_gpu_layers != 0 and gpu_offload_supported is False:
            logger.warning(
                "A instalacao atual do llama-cpp-python nao possui backend de GPU. "
                "O modelo sera executado em CPU, mesmo com n_gpu_layers=%s.",
                n_gpu_layers,
            )
        try:
            self._llm = Llama(
                model_path=str(model_path),
                n_gpu_layers=self._configured_gpu_layers,
                n_ctx=n_ctx,
                n_batch=n_batch,
                n_threads=n_threads,
                use_mmap=use_mmap,
                use_mlock=use_mlock,
                verbose=verbose,
                chat_handler=chat_handler,
                chat_format=chat_format,
                offload_kqv=offload_kqv and self._configured_gpu_layers != 0,
                flash_attn=flash_attn,
                tensor_split=None,
            )
            backend_label = (
                "GPU disponivel"
                if gpu_offload_supported is True
                else "somente CPU"
                if gpu_offload_supported is False
                else "backend nao identificado"
            )
            logger.info(
                "Modelo carregado com n_gpu_layers=%s (%s)",
                n_gpu_layers,
                backend_label,
            )
        except Exception as gpu_err:
            if self._configured_gpu_layers == 0:
                raise
            logger.warning("GPU falhou (%s), tentando CPU", gpu_err)
            self._llm = Llama(
                model_path=str(model_path),
                n_gpu_layers=0,
                n_ctx=n_ctx,
                n_batch=n_batch,
                n_threads=n_threads,
                use_mmap=use_mmap,
                use_mlock=use_mlock,
                verbose=verbose,
                chat_handler=chat_handler,
                chat_format=chat_format,
                offload_kqv=False,
                flash_attn=False,
                tensor_split=None,
            )
            logger.info("Modelo carregado em CPU (sem GPU)")
            self._configured_gpu_layers = 0
            self._cpu_fallback = True
            fallback_reason = "gpu_load_failed"

        # The native binding currently defaults to cache=None. Reject an
        # unexpected cached instance before serving any prompt (GPU or CPU).
        # Do not silently fall back to CPU when a security invariant fails.
        if self._llm is not None:
            native = self._llm
            try:
                _reject_llama_cache(native)
            except RuntimeError:
                self._llm = None
                raise

        self._current_model_id = model_id
        self._load_request = request
        self._runtime_details = {
            "system_info_reported_backends": _system_info_backends(),
            "requested": dict(request),
            "effective_context": self._llm.n_ctx(),
            "effective_batch": getattr(self._llm, "n_batch", None),
            "effective_microbatch": getattr(self._llm, "n_ubatch", None),
            "effective_threads": n_threads,
            "load_offload_kqv": offload_kqv and self._configured_gpu_layers != 0,
            "load_flash_attn": flash_attn and fallback_reason != "gpu_load_failed",
            "verified_model_sha256": getattr(model_obj, "sha256", None),
            "fallback_reason": fallback_reason,
            # O binding informa suporte e pedido de offload, não camadas realmente alocadas.
            "offloaded_layers": None,
        }
        self._runtime_details.update(_native_context_diagnostics(self._llm))
        atexit.register(self.stop)
        self._started = True

        # Synthetic text completions can abort multimodal backends before the UI opens.
        if self._on_model_changed:
            self._on_model_changed(model_id)

        self._warm_up_async(model_id)

        return True

    def _warm_up_async(self, model_id: str) -> None:
        """Run a short synthetic completion in background to warm kernels.

        The first real completion after loading a GGUF pays a fixed cost
        (CUDA/Vulkan kernels, normalizers, context resize). A tiny warm-up
        completion run in a daemon thread absorbs that cost so the user's
        first real prompt responds faster. Never raises into the caller.
        """
        try:
            settings = get_settings()
            model_cfg = getattr(settings, "model", None)
            enabled = bool(getattr(model_cfg, "warm_up_on_load", True))
            if not enabled:
                return
            if not self._started or self._llm is None:
                return
        except Exception as exc:
            logger.debug("Warm-up nao executado: %s", exc)
            return

        def _run() -> None:
            try:
                with self._inference_lock:
                    if self._llm is None:
                        return
                    self._ensure_uncached_before_inference_unlocked()
                    metrics = get_metrics()
                    with metrics.timer(
                        MetricNames.LLM_INFERENCE_SECONDS,
                        model=model_id,
                        phase="warm-up",
                    ):
                        self._llm.create_chat_completion(
                            messages=[{"role": "user", "content": "Celsius"}],
                            max_tokens=1,
                            temperature=0.0,
                        )
                logger.info("Warm-up concluido para %s", model_id)
            except Exception as exc:
                logger.debug("Warm-up falhou sem afetar o modelo: %s", exc)

        thread = threading.Thread(target=_run, name=f"celsius-warmup-{model_id}", daemon=True)
        thread.start()

    def switch_model(self, model_id: str, **kwargs: Any) -> bool:
        """Hot-swap to a different model."""
        return self.start(model_id=model_id, **kwargs)

    def stop(self) -> None:
        """Free model resources."""
        with self._inference_lock:
            self._stop_unlocked()
            self._last_load_error_type = None

    def _stop_unlocked(self) -> None:
        self._prompt_formatter = None
        self._prompt_formatter_key = None
        if self._llm is not None:
            close = getattr(self._llm, "close", None)
            if callable(close):
                close()
            del self._llm
            self._llm = None
        if self._chat_handler is not None:
            del self._chat_handler
            self._chat_handler = None
        gc.collect()
        self._started = False
        self._current_model_id = None
        self._load_request = None
        self._runtime_details = {}
        self._configured_gpu_layers = None
        self._cpu_fallback = False

    def is_healthy(self) -> bool:
        """Check readiness without running inference concurrently."""
        metrics = get_metrics()
        if not self._inference_lock.acquire(blocking=False):
            metrics.inc(MetricNames.HEALTH_CHECK_TOTAL, status="busy")
            return True
        try:
            healthy = self._started and self._llm is not None
            status = "ok" if healthy else "not_loaded"
            metrics.inc(MetricNames.HEALTH_CHECK_TOTAL, status=status)
            return healthy
        finally:
            self._inference_lock.release()

    def supports_brief_template(self) -> bool:
        native = self._llm
        metadata = getattr(native, "metadata", {})
        template = metadata.get("tokenizer.chat_template", "") if isinstance(metadata, dict) else ""
        if isinstance(self._chat_handler, MetadataMTMDChatHandler):
            return isinstance(template, str) and "enable_thinking" in template
        return bool(
            isinstance(template, str)
            and "enable_thinking" in template
            and getattr(native, "chat_handler", None) is None
            and getattr(native, "chat_format", None) == "chat_template.default"
            and callable(getattr(native, "_chat_handlers", {}).get("chat_template.default"))
        )

    def create_chat_completion(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 2048,
        stream: bool = False,
        tools: list[dict[Any, Any]] | None = None,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Any:
        """Create chat completion (OpenAI-compatible API)."""
        should_cancel = kwargs.pop("should_cancel", None)
        deadline = kwargs.pop("deadline", None)
        explicit_reasoning = "allow_reasoning" in kwargs
        allow_reasoning = kwargs.pop("allow_reasoning", True)
        from core.model_messages import normalize_model_messages

        messages = normalize_model_messages(messages)
        metrics = get_metrics()
        call_kwargs = dict(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=stream,
            **kwargs,
        )
        if tools is not None:
            call_kwargs["tools"] = tools
        if tool_choice is not None:
            call_kwargs["tool_choice"] = tool_choice

        metrics.inc(MetricNames.LLM_REQUESTS_TOTAL, model=self._current_model_id or "unknown")

        active_metrics = current_metrics()
        if active_metrics and active_metrics.model_state == "not_used":
            active_metrics.model_state = "warm" if self._llm else "cold"
        acquire_cancellable(
            self._inference_lock,
            should_cancel=should_cancel,
            deadline=deadline,
            phase_name="model_wait",
        )
        lock_transferred = False
        try:
            if not self._llm:
                raise RuntimeError("Model not initialized. Call start() first.")
            self._ensure_uncached_before_inference_unlocked()
            release = get_release(self._current_model_id)
            if release:
                call_kwargs["enable_thinking"] = bool(explicit_reasoning and allow_reasoning)
            from core.model_messages import template_requires_argument_mapping

            metadata = getattr(self._llm, "metadata", {})
            template = (
                metadata.get("tokenizer.chat_template", "") if isinstance(metadata, dict) else ""
            )
            if (
                isinstance(template, str)
                and getattr(self._llm, "chat_handler", None) is None
                and getattr(self._llm, "chat_format", None) == "chat_template.default"
                and template_requires_argument_mapping(template)
            ):
                # HF templates iterate objects; OpenAI checkpoints store arguments as JSON strings.
                call_kwargs["messages"] = normalize_model_messages(
                    messages, tool_arguments_as_mapping=True
                )
            with (
                phase("model_inference"),
                metrics.timer(
                    MetricNames.LLM_INFERENCE_SECONDS,
                    model=self._current_model_id or "unknown",
                ),
            ):
                handler = None
                if allow_reasoning is False and self.supports_brief_template():
                    handler = getattr(self._llm, "_chat_handlers", {}).get("chat_template.default")
                # This llama-cpp version forwards template options at its handler boundary.
                # Invoke that boundary under the same lock; never mutate the native handler.
                if release:
                    result = cast(Callable[..., Any], self._chat_handler)(
                        llama=self._llm, **call_kwargs
                    )
                elif handler is not None:
                    result = handler(llama=self._llm, enable_thinking=False, **call_kwargs)
                else:
                    result = self._llm.create_chat_completion(**call_kwargs)
                if release and tools:
                    from core.model_tool_protocols import adapt_tool_response

                    result = adapt_tool_response(
                        result,
                        tools,
                        stream=stream,
                        protocol=release.tool_protocol,
                        should_cancel=should_cancel,
                        deadline=deadline,
                    )
            if stream:
                guarded = LockedIterator(
                    result,
                    self._inference_lock,
                    should_cancel=should_cancel,
                    deadline=deadline,
                    phase_name="model_inference",
                )
                lock_transferred = True
                return guarded
            check_control(should_cancel, deadline)
        finally:
            if not lock_transferred:
                self._inference_lock.release()

        # Extract token usage if available
        if isinstance(result, dict) and "usage" in result:
            usage = result["usage"]
            if "total_tokens" in usage:
                metrics.inc(
                    MetricNames.LLM_TOKENS_TOTAL,
                    model=self._current_model_id or "unknown",
                )

        return result

    def chat_completion(self, **kwargs: Any) -> Any:
        """Alias for create_chat_completion."""
        return self.create_chat_completion(**kwargs)

    def create_completion(
        self,
        prompt: str,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        stream: bool = False,
        **kwargs: Any,
    ) -> Any:
        """Create text completion."""
        should_cancel = kwargs.pop("should_cancel", None)
        deadline = kwargs.pop("deadline", None)
        acquire_cancellable(
            self._inference_lock,
            should_cancel=should_cancel,
            deadline=deadline,
            phase_name="model_wait",
        )
        lock_transferred = False
        try:
            if not self._llm:
                raise RuntimeError("Model not initialized. Call start() first.")
            self._ensure_uncached_before_inference_unlocked()
            with phase("model_inference"):
                result = self._llm.create_completion(
                    prompt=prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=stream,
                    **kwargs,
                )
            if stream:
                guarded = LockedIterator(
                    result,
                    self._inference_lock,
                    should_cancel=should_cancel,
                    deadline=deadline,
                    phase_name="model_inference",
                )
                lock_transferred = True
                return guarded
            check_control(should_cancel, deadline)
            return result
        finally:
            if not lock_transferred:
                self._inference_lock.release()

    def is_inference_busy(self) -> bool:
        """Return True when another thread holds the inference lock."""
        if self._inference_lock.acquire(blocking=False):
            self._inference_lock.release()
            return False
        return True

    def get_model_info(self) -> dict[str, Any]:
        """Get model metadata."""
        with self._inference_lock:
            if not self._llm:
                return {}
            model_id = self._current_model_id or ""
            return {
                "model_id": model_id,
                "model_path": str(self._get_model_path(model_id)),
                "n_ctx": self._llm.n_ctx(),
                "n_vocab": self._llm.n_vocab(),
            }


_manager: LlamaManager | None = None


def get_llama_manager() -> LlamaManager:
    """Get singleton Llama manager."""
    global _manager
    if _manager is None:
        _manager = LlamaManager()
    return _manager


def start_llama(
    model_id: str | None = None,
    n_gpu_layers: int = -1,
    n_ctx: int = 8192,
    n_batch: int = 1024,
    n_threads: int = 0,
    **kwargs: Any,
) -> bool:
    """Start embedded Llama model with GPU acceleration."""
    return get_llama_manager().start(
        model_id=model_id,
        n_gpu_layers=n_gpu_layers,
        n_ctx=n_ctx,
        n_batch=n_batch,
        n_threads=n_threads,
        **kwargs,
    )


def stop_llama() -> None:
    """Stop embedded Llama model."""
    get_llama_manager().stop()


def switch_llama_model(model_id: str, **kwargs: Any) -> bool:
    """Hot-swap to a different model."""
    return get_llama_manager().switch_model(model_id=model_id, **kwargs)


def get_llama_client_config() -> dict[str, str]:
    """Get client config (compatibility with old API)."""
    return {"base_url": "local://llama", "api_key": "dummy"}


# Backwards compatibility aliases
start_llama_server = start_llama
stop_llama_server = stop_llama


# ── Multi-Model Router ─────────────────────────────────────────────────


@dataclass
class ModelRouter:
    """Routes queries to appropriate model based on complexity.

    Uses a small/fast model for simple queries and large model for complex tasks.
    """

    # Thresholds for routing
    SIMPLE_MAX_TOKENS: int = 200  # Queries shorter than this → fast model
    COMPLEX_MIN_TOKENS: int = 100  # Queries longer than this → main model

    # Patterns that indicate complex tasks
    COMPLEX_PATTERNS: list[str] | None = None

    def __post_init__(self) -> None:
        if self.COMPLEX_PATTERNS is None:
            self.COMPLEX_PATTERNS = [
                # Reasoning/analysis tasks
                r"\b(analis[ae]|explic[ae]|compar[ae]|resum[ae]|relat[oó]rio)\b",
                # Code tasks
                r"\b(c[oó]digo|programa|script|fun[çc][aã]o|classe|algoritmo|python)\b",
                # Tool-using tasks
                r"\b(pesquisar|buscar|navegar|indexar|extrair|ler|listar)\b",
                # Document/file tasks
                r"\b(documento|pdf|arquivo|imagem|audio|anexo)\b",
                # Complex requests
                r"\b(passo a passo|detalhadamente|completo)\b",
                # Report generation
                r"\b(fazer|criar|gerar)\s+(um\s+)?relat[oó]rio\b",
                # Understanding requests
                r"\b(entender|compreender)\s+(como|o\s+que|por\s+que)\b",
                # Web search intent
                r"\b(preco|noticia|noticias|atual|hoje|agora|ultim[ao])\b",
            ]

    def classify_complexity(self, query: str, has_document: bool = False) -> str:
        """Classify query complexity: 'simple', 'medium', 'complex'."""
        query_lower = query.lower()
        token_estimate = len(query) / 3.5  # Rough token estimate

        # Document context always needs main model
        if has_document:
            return "complex"

        # Check for complex patterns FIRST (before simple check)
        patterns = self.COMPLEX_PATTERNS or []
        complex_score = sum(1 for pattern in patterns if re.search(pattern, query_lower))

        # Very short queries without tool/code patterns → simple
        if token_estimate < self.SIMPLE_MAX_TOKENS / 2 and complex_score == 0:
            return "simple"

        if complex_score >= 2 or token_estimate > self.COMPLEX_MIN_TOKENS:
            return "complex"
        elif complex_score >= 1:
            return "medium"

        return "simple"

    def get_model_for_query(self, query: str, has_document: bool = False) -> str:
        """Return model ID for the given query."""
        complexity = self.classify_complexity(query, has_document)
        settings = get_settings()

        if complexity == "simple":
            # Fast model for simple queries
            return getattr(settings, "fast_llm_model", "llama3.2-3b-q5km")
        else:
            # Main model for complex tasks
            return settings.llm_model


class MultiModelManager:
    """Manages multiple models with lazy loading."""

    def __init__(self) -> None:
        # Use the global main manager (already started)
        self.main_manager = get_llama_manager()
        # Create separate fast manager for lazy loading
        self.fast_manager = LlamaManager()
        self.router = ModelRouter()
        self._current_complexity: str | None = None

    def get_manager(self, model_id: str) -> LlamaManager:
        """Get the appropriate manager for a model ID."""
        settings = get_settings()
        if model_id == getattr(settings, "fast_llm_model", None):
            # Check if fast model is loaded, if not fall back to main
            if self.fast_manager._started:
                return self.fast_manager
            return self.main_manager
        return self.main_manager

    def route_and_invoke(
        self, query: str, has_document: bool = False, **kwargs: Any
    ) -> tuple[str, LlamaManager]:
        """Route query to appropriate model and return (model_id, manager)."""
        model_id = self.router.get_model_for_query(query, has_document)
        manager = self.get_manager(model_id)
        self._current_complexity = self.router.classify_complexity(query, has_document)
        return model_id, manager

    def get_current_complexity(self) -> str | None:
        """Get the last classification result."""
        return self._current_complexity


# Global instance
_multi_manager: MultiModelManager | None = None


def get_multi_model_manager() -> Any:
    """Get singleton multi-model manager.

    Delegates to core.model_router so production and tests use the same
    routing implementation.
    """
    from core.model_router import get_multi_model_manager as _get_router_manager

    return _get_router_manager()


def get_llama() -> LlamaManager:
    """Get Llama manager instance."""
    return get_llama_manager()
