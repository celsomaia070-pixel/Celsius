"""CLI de E1.4. Por padrão apenas inventaria; não ativa nem sobrescreve dados."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.enterprise_migration import (  # noqa: E402
    plan_migration,
    prepare_migration,
    restore_backup,
    sources_from_settings,
    verify_bundle,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("plan", "prepare", "verify", "restore", "review"),
        nargs="?",
        default="plan",
    )
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument(
        "--backup-only-recovery",
        action="store_true",
        help="Recupera o original íntegro sem certificar o candidato (somente restore).",
    )
    parser.add_argument("--writers-stopped", action="store_true")
    parser.add_argument("--check-sources", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.action != "plan" and args.bundle is None:
        parser.error("--bundle é obrigatório nesta operação")
    if args.action == "restore" and args.destination is None:
        parser.error("--destination deve ser uma pasta nova")
    if args.backup_only_recovery and args.action != "restore":
        parser.error("--backup-only-recovery só é aceito em restore")
    if args.check_sources and (args.action != "review" or not args.writers_stopped):
        parser.error("--check-sources exige review e --writers-stopped")
    if args.output is not None and args.action != "review":
        parser.error("--output só é aceito em review")
    try:
        if args.action in {"plan", "prepare", "review"}:
            from core.settings import Settings

            # Não inicializar a aplicação: a simulação só precisa das raízes configuradas.
            env_file = Path(__file__).resolve().parents[1] / ".env"
            sources = sources_from_settings(
                Settings(_env_file=env_file if env_file.is_file() else None)
            )
            if args.action == "review":
                from core.enterprise_preflight import review_runtime
                from core.file_security import validate_managed_path
                from core.json_persistence import atomic_write_json, locked_path

                result = review_runtime(
                    sources,
                    args.bundle,
                    check_sources=args.check_sources,
                    writers_stopped=args.writers_stopped,
                )
                if args.output is not None:
                    output = validate_managed_path(
                        args.output,
                        data_root=Path(__file__).resolve().parents[1] / "data/enterprise_baselines",
                    )
                    with locked_path(output):
                        if output.exists():
                            raise FileExistsError("O relatório exige destino novo.")
                        atomic_write_json(output, result)
            elif args.action == "plan":
                result = plan_migration(sources)
            else:
                result = prepare_migration(
                    sources, args.bundle, writers_stopped=args.writers_stopped
                )
        elif args.action == "verify":
            result = verify_bundle(args.bundle)
        else:
            result = restore_backup(
                args.bundle, args.destination, backup_only=args.backup_only_recovery
            )
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
        # Erros do SQLite/arquivos podem incluir SQL, caminhos ou dados pessoais.
        print(
            json.dumps(
                {"state": "failed", "error_type": type(exc).__name__, "action": args.action},
                ensure_ascii=False,
            )
        )
        return 1
    if args.action == "review":
        print(
            json.dumps(
                {
                    key: result[key]
                    for key in (
                        "state",
                        "configured_roots_match",
                        "source_freshness",
                        "production_ready",
                    )
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return int(result["state"] != "reviewed")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
