"""HTTP contracts for memories, local models and voice output."""

from __future__ import annotations

import asyncio
import base64
import binascii
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response, status
from pydantic import BaseModel, Field

from core.config import GGUF_MODELS, discover_installed_models
from core.memory import ORIGEM_CONVERSA
from core.model_catalog import get_model_spec
from core.resource_access import current_principal
from core.tts import (
    TTSVoiceConfig,
    audio_mime_type,
    create_tts_provider,
    friendly_tts_error,
    normalize_tts_provider,
    resolve_tts_profile,
)
from core.web_api.auth_users import require_admin

router = APIRouter(tags=["assistant features"])


class MemoryCreateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2_000)
    scope: Literal["personal", "company"] = "personal"


class LegacyMemoryClassificationRequest(BaseModel):
    expected_text: str = Field(min_length=1)
    scope: Literal["personal", "company"]
    owner_id: str = ""


class MemoryCorrectionRequest(BaseModel):
    expected_text: str = Field(min_length=1, max_length=2_000)
    text: str = Field(min_length=1, max_length=2_000)


class MemoryDeleteRequest(BaseModel):
    expected_text: str = Field(min_length=1, max_length=2_000)


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5_000)
    profile: str | None = Field(default=None, max_length=80)
    # Apenas prévias explícitas podem sobrescrever ajustes sem salvar as preferências.
    rate: str | None = Field(default=None, max_length=12, pattern=r"^[+-]?\d+(?:\.\d+)?%$")
    pitch: str | None = Field(default=None, max_length=12, pattern=r"^[+-]?\d+(?:\.\d+)?(?:Hz|st)$")
    volume: str | None = Field(default=None, max_length=12, pattern=r"^[+-]?\d+(?:\.\d+)?%$")


class VoiceTranscriptionRequest(BaseModel):
    audio_base64: str = Field(min_length=1, max_length=6_000_000)
    mime_type: str = Field(default="audio/wav", max_length=100)


@router.get("/memories")
def list_memories(request: Request) -> dict:
    memories = request.app.state.memory_service.get_all()
    principal = current_principal()
    items = []
    for index, memory in enumerate(memories):
        if isinstance(memory, dict):
            if memory.get("origem") == ORIGEM_CONVERSA:
                continue
            text = str(memory.get("texto", "")).strip()
            date = str(memory.get("data", "")).strip()
        else:
            text = str(memory).strip()
            date = ""
        if text:
            items.append(
                {
                    "index": index,
                    "id": memory.get("id") if isinstance(memory, dict) else None,
                    "text": text,
                    "date": date,
                    "scope": memory.get("scope", "personal")
                    if isinstance(memory, dict)
                    else "personal",
                    "editable": principal.allows("memory", "write")
                    and (
                        (isinstance(memory, dict) and memory.get("owner_id") == principal.id)
                        or (
                            isinstance(memory, dict)
                            and memory.get("scope") == "company"
                            and (principal.system or principal.role == "admin")
                        )
                    ),
                }
            )
    return {"ok": True, "items": items, "count": len(items)}


@router.post("/memories", status_code=status.HTTP_201_CREATED)
def add_memory(payload: MemoryCreateRequest, request: Request) -> dict:
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="A memoria nao pode estar vazia.")
    existing = {
        str(item.get("texto", "")).strip().casefold()
        for item in request.app.state.memory_service.get_all()
        if isinstance(item, dict) and item.get("origem") != ORIGEM_CONVERSA
    }
    if text.casefold() in existing:
        raise HTTPException(status_code=409, detail="Esta memoria ja foi cadastrada.")
    try:
        service = request.app.state.memory_service
        memory = (
            service.add(text)
            if payload.scope == "personal"
            else service.add(text, scope=payload.scope)
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Nao foi possivel salvar a memoria: {exc}",
        ) from exc
    return {
        "ok": True,
        "memory": {
            "id": memory.get("id"),
            "text": memory.get("texto", text),
            "date": memory.get("data", ""),
        },
    }


@router.get("/memories/legacy", dependencies=[Depends(require_admin)])
def list_legacy_memories(request: Request) -> dict:
    items = request.app.state.memory_service.get_legacy_memories()
    return {"ok": True, "items": items, "count": len(items)}


@router.post("/memories/{memory_id}/classify", dependencies=[Depends(require_admin)])
def classify_legacy_memory(
    payload: LegacyMemoryClassificationRequest, request: Request, memory_id: int = Path(ge=1)
) -> dict:
    try:
        memory = request.app.state.memory_service.classify_legacy_memory(
            memory_id, payload.expected_text, scope=payload.scope, owner_id=payload.owner_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"ok": True, "memory": memory}


@router.patch("/memories/{memory_id}")
def correct_memory(
    payload: MemoryCorrectionRequest,
    request: Request,
    memory_id: int = Path(ge=1),
) -> dict:
    service = request.app.state.memory_service
    try:
        memory = service.correct_memory(memory_id, payload.expected_text, payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {
        "ok": True,
        "memory": {
            "id": memory["id"],
            "text": memory["texto"],
            "date": memory["data"],
        },
    }


@router.delete("/memories/{memory_id}")
def delete_memory(
    payload: MemoryDeleteRequest,
    request: Request,
    memory_id: int = Path(ge=1),
) -> dict:
    try:
        request.app.state.memory_service.delete_memory(memory_id, payload.expected_text)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"ok": True, "deleted": memory_id}


@router.get("/models")
def list_models(request: Request) -> dict:
    from core.llama_cpp import get_llama_manager

    settings = request.app.state.settings
    runtime = get_llama_manager().runtime_info()
    # A seleção Web é um inventário local, não o catálogo de downloads.
    # Incluir GGUF reconhecidos e arquivos customizados copiados para resources/.
    local_models = discover_installed_models(settings.resources_dir, settings.bundled_resources_dir)
    installed_by_id = {model.id: model for model in local_models}
    catalog_ids = {model.id for model in GGUF_MODELS}
    models = [model for model in GGUF_MODELS if model.id in installed_by_id]
    models.extend(model for model in local_models if model.id not in catalog_ids)
    items = []
    for model in models:
        model_path = settings.get_model_path(model.id)
        installed = model_path.is_file()
        projector_ready = not model.has_mmproj or settings.get_mmproj_path(model.id) is not None
        spec = get_model_spec(model.id)
        items.append(
            {
                "id": model.id,
                "name": model.name,
                "display_name": model.display_name,
                "category": model.category,
                "quant": model.quant,
                "size_gb": model.size_gb,
                "installed": installed,
                "ready": installed and projector_ready,
                "role": spec.role if spec else model.category,
                "notes": spec.notes if spec else "",
            }
        )
    return {
        "ok": True,
        "current": settings.llm_model,
        "automatic_routing": True,
        "runtime": runtime if isinstance(runtime, dict) else None,
        "items": items,
    }


@router.get("/voice")
def voice_capabilities(request: Request) -> dict:
    settings = request.app.state.settings
    provider = normalize_tts_provider(settings.voice.provider)
    available = provider == "edge-tts"
    if provider == "kokoro-onnx":
        from core.kokoro_tts import kokoro_available

        available = kokoro_available(settings.base_dir)
    elif provider in {"supertonic3", "chatterbox-v3", "piper"}:
        from core.extra_voice_tts import engine_available

        available = engine_available(settings.base_dir, provider)
    return {
        "ok": True,
        "provider": provider,
        "profile": settings.voice.profile,
        "voice": settings.voice.voice,
        "available": available,
        "requires_internet": provider == "edge-tts",
        "jarvis": {
            "available": True,
            "default_enabled": settings.ui.jarvis_enabled,
            "fps": settings.ui.jarvis_fps,
            "particle_count": settings.ui.jarvis_particle_count,
        },
    }


@router.post("/voice/synthesize")
async def synthesize_voice(payload: SpeechRequest, request: Request) -> Response:
    voice = request.app.state.settings.voice
    provider_id = normalize_tts_provider(voice.provider)
    provider = request.app.state.tts_provider
    if payload.profile is None and any(
        v is not None for v in (payload.rate, payload.pitch, payload.volume)
    ):
        raise HTTPException(status_code=422, detail="Ajustes temporários exigem um perfil de voz.")
    if payload.profile is not None:
        profile = resolve_tts_profile(payload.profile)
        if profile is None or profile.experimental:
            raise HTTPException(status_code=422, detail="Perfil de voz indisponível.")
        provider_id = profile.provider
        if provider_id in {"supertonic3", "chatterbox-v3", "piper"}:
            from core.extra_voice_tts import parse_pitch_semitones

            try:
                pitch_steps = parse_pitch_semitones(payload.pitch or profile.pitch)
                if provider_id == "piper" and abs(pitch_steps) > 0.01:
                    raise ValueError("Piper não permite mudança de tom.")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        if provider_id == "edge-tts" and (payload.pitch or "").lower().endswith("st"):
            raise HTTPException(status_code=422, detail="Voz Edge aceita tom em Hz.")
        if any(
            abs(float(value.removesuffix("%"))) > 100
            for value in (payload.rate, payload.volume)
            if value is not None
        ):
            raise HTTPException(
                status_code=422, detail="Velocidade e volume fora do limite de 100%."
            )
        provider = create_tts_provider(
            TTSVoiceConfig(
                voice=profile.voice,
                provider=profile.provider,
                profile=profile.id,
                rate=payload.rate if payload.rate is not None else profile.rate,
                pitch=payload.pitch if payload.pitch is not None else profile.pitch,
                volume=payload.volume if payload.volume is not None else profile.volume,
                base_dir=request.app.state.settings.base_dir,
                local_threads=voice.kokoro_threads,
            )
        )

    async def wait_disconnect():
        # O corpo já foi lido pelo FastAPI. A espera ASGI pode ser cancelada sem
        # o CancelScope interno de is_disconnected engolir o cancelamento.
        while True:
            if (await request.receive())["type"] == "http.disconnect":
                return

    synthesis = asyncio.create_task(provider.synthesize(payload.text.strip()))
    disconnected = asyncio.create_task(wait_disconnect())
    try:
        done, _ = await asyncio.wait((synthesis, disconnected), return_when=asyncio.FIRST_COMPLETED)
        if disconnected in done:
            raise HTTPException(status_code=499, detail="Pedido de voz interrompido.")
        audio = synthesis.result()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=friendly_tts_error(exc)) from exc
    finally:
        synthesis.cancel()
        disconnected.cancel()
        await asyncio.gather(synthesis, disconnected, return_exceptions=True)
    if not audio:
        raise HTTPException(status_code=503, detail="O mecanismo de voz nao retornou audio.")
    return Response(
        content=audio,
        media_type=audio_mime_type(audio),
        headers={
            "Cache-Control": "no-store",
            "X-Celsius-External-Service": str(provider_id == "edge-tts").lower(),
        },
    )


@router.post("/voice/transcribe")
def transcribe_voice(payload: VoiceTranscriptionRequest, request: Request) -> dict:
    if payload.mime_type.split(";", 1)[0].strip().lower() not in {
        "audio/wav",
        "audio/wave",
        "audio/x-wav",
    }:
        raise HTTPException(
            status_code=415,
            detail="Envie o audio do navegador no formato WAV.",
        )
    try:
        audio = base64.b64decode(payload.audio_base64, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(status_code=400, detail="Audio codificado invalido.") from exc
    if not audio or len(audio) > 4_000_000:
        raise HTTPException(status_code=413, detail="Audio vazio ou maior que o limite local.")

    from core.mobile_voice import transcribe_mobile_wav

    try:
        transcript = transcribe_mobile_wav(
            audio,
            model_name=request.app.state.settings.model.whisper_model,
        )
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "ok": True,
        "transcript": transcript,
        "processing_mode": "local",
    }
