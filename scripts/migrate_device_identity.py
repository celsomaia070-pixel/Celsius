"""Plan, then explicitly enroll verifiable legacy device sessions offline."""

import argparse
import json
from pathlib import Path

from core.device_identity_migration import apply_migration, plan_migration
from core.json_persistence import atomic_write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--writers-stopped", action="store_true")
    parser.add_argument("--expected-plan-digest")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.apply and not args.expected_plan_digest:
        parser.error("--apply exige --expected-plan-digest")
    report = (
        apply_migration(
            args.data_dir,
            expected_digest=args.expected_plan_digest,
            writers_stopped=args.writers_stopped,
        )
        if args.apply
        else plan_migration(args.data_dir)
    )
    if args.output:
        atomic_write_json(args.output, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
