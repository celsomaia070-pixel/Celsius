"""Versioned local releases shared by download, catalog, routing and inference."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class ModelRelease:
    id: str
    name: str
    family: str
    role: str
    capabilities: tuple[str, ...]
    quant: str
    size_gb: float
    context_tokens: int
    default_n_ctx: int
    min_ram_gb: int
    recommended_ram_gb: int
    min_vram_mb: int
    recommended_vram_mb: int
    speed_rating: float
    quality_rating: float
    adapter: str
    tool_protocol: str
    max_batch: int
    image_tokens: int
    image_first: bool
    hf_repo: str
    revision: str
    filename: str
    sha256: str
    mmproj_file: str
    mmproj_sha256: str
    license: str


def read_releases(path: Path) -> tuple[ModelRelease, ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1 or not isinstance(data.get("models"), list):
        raise ValueError("Versão inválida do cadastro de modelos.")
    releases = []
    seen = set()
    for entry in data["models"]:
        release = ModelRelease(**{**entry, "capabilities": tuple(entry["capabilities"])})
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]+", release.id) or release.id in seen:
            raise ValueError("Identificador de modelo inválido ou repetido.")
        if release.adapter not in {"mtmd"} or release.tool_protocol not in {"openai", "gemma4"}:
            raise ValueError("Adaptador de modelo não implementado; valide o backend primeiro.")
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", release.hf_repo):
            raise ValueError("Repositório de modelo inválido.")
        if not re.fullmatch(r"[0-9a-f]{40}", release.revision):
            raise ValueError("O modelo deve fixar uma revisão imutável.")
        for filename, digest in [
            (release.filename, release.sha256),
            (release.mmproj_file, release.mmproj_sha256),
        ]:
            if not filename.lower().endswith(".gguf") or re.search(r"[/\\:]|\.\.", filename):
                raise ValueError("Nome de arquivo GGUF inválido.")
            if not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("Modelo e projetor precisam de SHA-256 confiável.")
        if not 512 <= release.default_n_ctx <= release.context_tokens:
            raise ValueError("Contexto de modelo inválido.")
        if not 1 <= release.max_batch <= 512 or release.image_tokens not in {
            0,
            70,
            140,
            280,
            560,
            1120,
        }:
            raise ValueError("Perfil multimodal fora dos limites validados.")
        if not set(release.capabilities) <= {
            "chat",
            "fast",
            "quality",
            "documents",
            "vision",
            "reasoning",
            "code",
        }:
            raise ValueError("Capacidade de modelo desconhecida.")
        seen.add(release.id)
        releases.append(release)
    return tuple(releases)


@lru_cache(maxsize=1)
def model_releases() -> tuple[ModelRelease, ...]:
    return read_releases(Path(__file__).with_name("llm_releases.json"))


def get_release(model_id: str | None) -> ModelRelease | None:
    return next((release for release in model_releases() if release.id == model_id), None)


def safe_batch(model_id: str | None, requested: int) -> int:
    release = get_release(model_id)
    return min(requested, release.max_batch) if release else requested


def reasoning_stream_enabled(
    model_id: str, requested: bool | None, *, legacy_default: bool
) -> bool:
    return requested is True if get_release(model_id) else legacy_default


def runtime_contract_digest() -> str:
    digest = hashlib.sha256()
    for name in (
        "llama_cpp.py",
        "model_tool_protocols.py",
        "model_messages.py",
        "model_releases.py",
        "llm_releases.json",
    ):
        digest.update(name.encode("ascii"))
        digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()
