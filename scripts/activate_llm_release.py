"""Activate validated local models while retaining an exact preferences rollback copy."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def activate(primary: str, additional: list[str], reports: list[Path]) -> Path:
    from core.file_security import restrict_private_file
    from core.json_persistence import atomic_write_json
    from core.model_downloader import verify_model_file
    from core.model_releases import get_release, runtime_contract_digest
    from core.settings import Settings

    selected = list(dict.fromkeys([primary, *additional]))
    receipts = {
        row["model_id"]: row
        for row in (json.loads(path.read_text(encoding="utf-8")) for path in reports)
    }
    cfg = Settings()
    cfg.initialize()
    for model_id in selected:
        release, receipt = get_release(model_id), receipts.get(model_id, {})
        if release is None or receipt.get("status") != "passed":
            raise ValueError(f"Modelo sem validação concluída: {model_id}")
        cases = receipt.get("cases", [])
        if (
            {row.get("name") for row in cases}
            != {"text", "tool_protocol", "tool_history", "vision"}
            or len(cases) != 4
            or not all(row.get("passed") is True for row in cases)
            or receipt.get("runtime_contract_sha256") != runtime_contract_digest()
            or type(receipt.get("native_exit_code")) is not int
            or receipt["native_exit_code"] != 0
        ):
            raise ValueError(f"Validação incompleta ou adaptador alterado para {model_id}.")
        if (
            receipt.get("revision"),
            receipt.get("model_sha256"),
            receipt.get("projector_sha256"),
            receipt.get("backend_version"),
        ) != (
            release.revision,
            release.sha256,
            release.mmproj_sha256,
            importlib.metadata.version("llama-cpp-python"),
        ):
            raise ValueError(f"Validação desatualizada para {model_id}; execute novamente.")
        verify_model_file(cfg.get_model_path(model_id), release.sha256)
        projector = cfg.get_mmproj_path(model_id)
        if projector is None:
            raise ValueError(f"Projetor não instalado: {model_id}")
        verify_model_file(projector, release.mmproj_sha256)
    preferences = cfg.local_preferences_file
    original = json.loads(preferences.read_text(encoding="utf-8")) if preferences.exists() else {}
    updated = {
        **original,
        "model": {
            **original.get("model", {}),
            "llm_model": primary,
            "default_llm_model": primary,
            "quality_llm_model": primary,
            "vision_llm_model": primary,
            "fast_llm_model": next(
                (mid for mid in selected if "fast" in get_release(mid).capabilities), primary
            ),
            "enabled_llm_model_ids": selected,
            "model_client_choice": True,
            "single_model_resident": True,
            "num_ctx": get_release(primary).default_n_ctx,
            "n_batch": get_release(primary).max_batch,
        },
    }
    backup = preferences.with_name(
        f"celsius_settings.before-llm-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    )
    atomic_write_json(backup, original)
    restrict_private_file(backup)
    try:
        atomic_write_json(preferences, updated)
        restrict_private_file(preferences)
        check = Settings()
        check.initialize()
        if check.model.llm_model != primary or check.model.enabled_llm_model_ids != selected:
            raise ValueError(
                "Uma variável de ambiente está fixando outra seleção; ajuste-a antes de ativar."
            )
    except Exception:
        atomic_write_json(preferences, original)
        restrict_private_file(preferences)
        raise
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary", required=True)
    parser.add_argument("--additional", action="append", default=[])
    parser.add_argument("--report", type=Path, action="append", required=True)
    args = parser.parse_args()
    backup = activate(args.primary, args.additional, args.report)
    print(
        json.dumps(
            {"primary": args.primary, "backup": str(backup), "restart_required": True},
            ensure_ascii=True,
        )
    )


if __name__ == "__main__":
    main()
