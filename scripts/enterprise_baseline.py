r"""Referência E0: inventário, testes e medições locais com prazo limitado.

Exemplo: python scripts\enterprise_baseline.py --suite quick --measure fast
Modelo real é opt-in; exige verificar memória/GPU livre e serviço existente antes de executar.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--suite", choices=("none", "quick", "unit", "real-encoder"), default="none"
    )
    parser.add_argument("--measure", choices=("none", "fast", "modules", "model"), default="none")
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--output", default="data/enterprise_baselines/latest.json")
    args = parser.parse_args()
    if not 1 <= args.samples <= 100 or not 10 <= args.timeout <= 1800:
        parser.error("samples: 1–100; timeout: 10–1800 segundos")

    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json
    from core.settings import get_settings
    from evals.enterprise_baseline import build_report

    output = validate_managed_path(ROOT / args.output, data_root=ROOT / "data/enterprise_baselines")
    report = build_report(
        ROOT,
        get_settings(),
        suite=args.suite,
        measure=args.measure,
        samples=args.samples,
        timeout=args.timeout,
    )
    atomic_write_json(output, report)
    print(f"Inventário: {len(report['inventory']['modules'])} módulos declarados")
    print(f"Testes: {report['suite']['status']}; medição: {report['measurement']['status']}")
    print(f"Resultado: {output.relative_to(ROOT)}")
    return int(
        any(report[key]["status"] in {"failed", "timeout"} for key in ("suite", "measurement"))
    )


if __name__ == "__main__":
    raise SystemExit(main())
