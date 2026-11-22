"""Plan and explicitly apply the offline memory privacy schema upgrade."""

import argparse
import json
from pathlib import Path

from core.memory_scope_migration import apply_migration, plan_migration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory-file", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--writers-stopped", action="store_true")
    parser.add_argument("--expected-plan-digest")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.apply and (not args.data_dir or not args.expected_plan_digest):
        parser.error("--apply exige --data-dir e --expected-plan-digest")
    report = (
        apply_migration(
            args.memory_file,
            data_dir=args.data_dir,
            expected_digest=args.expected_plan_digest,
            writers_stopped=args.writers_stopped,
        )
        if args.apply
        else plan_migration(args.memory_file)
    )
    if args.output:
        from core.json_persistence import atomic_write_json

        atomic_write_json(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
