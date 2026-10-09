"""Exportação paginada do diário empresarial; não altera nem limpa o histórico."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.transaction_audit import export_events  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--after", type=int, default=0)
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--rotate-projection", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.rotate_projection:
            from core.store_audit import rotate_projection

            result = rotate_projection(args.source, args.destination, data_root=args.data_root)
        else:
            result = export_events(
                args.source,
                args.destination,
                data_root=args.data_root,
                after=args.after,
                limit=args.limit,
            )
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        print(json.dumps({"state": "failed", "error_type": type(error).__name__}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
