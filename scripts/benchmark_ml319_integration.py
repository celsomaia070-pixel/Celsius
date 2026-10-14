"""ML.3.19 — offline integration smoke / shadow comparison for opt-in exact RAG cache.

Run with --run only. Creates disposable SQLite source + external authority
under ignored .tmp/ml319. Neither flag nor authority touches real installations.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.rag import RAGService  # noqa: E402
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority  # noqa: E402
from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402
from scripts.benchmark_ml315_exact_batched import nearest_rank  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml317_resilience import backup_database, restore_database  # noqa: E402
from scripts.preflight_ml319_external_authority import preflight  # noqa: E402


class FixedEncoder:
    def encode(self, lines, **_kwargs):
        data = np.zeros((len(lines), 64), dtype=np.float32)
        data[:, 0] = 1.0
        return data


def run(scratch: Path) -> dict:
    data_dir = scratch / "data"
    external = scratch / "anchor"
    external.mkdir(parents=True, exist_ok=True)
    RevocationAuthority.provision(external, data_dir=data_dir)
    cfg = settings_for(scratch)
    cfg.rag.enable_hybrid_search = False
    cfg.rag.enable_reranking = False
    cfg.rag.experimental_cache_budget_mb = 8
    cfg.rag.experimental_cache_max_accounts = 2
    with (
        block_network(),
        sample_memory() as sampled,
        patch.dict(os.environ, {ENV_ROOT: str(external)}),
        patch.object(RAGService, "_get_model", lambda self: FixedEncoder()),
    ):
        started = time.perf_counter()
        document = tenant_fixture(data_dir, "owner")
        cfg.rag.experimental_exact_cache = False
        with acting_as("owner"):
            legacy = RAGService(settings=cfg)
            try:
                expected = legacy._dense_search("fictitious", 5)[0]
                default_has_no_cache = legacy._experimental_cache is None
            finally:
                legacy.close()
            cfg.rag.experimental_exact_cache = True
            service = RAGService(settings=cfg)
            before = scratch / "ledger-before.sqlite3"
            backup_database(document["ledger"].path, before)
            times = []
            matching = 0
            try:
                for _ in range(7):
                    t0 = time.perf_counter()
                    actual = service._dense_search("fictitious", 5)[0]
                    times.append((time.perf_counter() - t0) * 1000)
                    matching += int(actual == expected)
                enabled_and_used = service._experimental_cache_successes == 7
                document["ledger"].revoke(document["receipt"].record_id)
                restore_database(before, document["ledger"].path)
                after = service._dense_search("fictitious", 5)[0]
                rollback_blocked = document["managed_id"] not in after
                # Exercise genuine error fallback through the integration
                # hook without modifying the real search collection.
                from core.rag_experimental_cache import MultiTenantCache

                with patch.object(
                    MultiTenantCache, "query", side_effect=MemoryError("research quota")
                ):
                    failed_cache_response = service._dense_search("fictitious", 5)[0]
                fallback_safe = (
                    document["managed_id"] not in failed_cache_response
                    and service._experimental_cache_fallbacks == 1
                )
            finally:
                service.close()
        inventory = preflight(data_dir, external)
        result = {
            "stage": "ML.3.19",
            "status": "synthetic_integration_gates_pass"
            if all(
                [
                    default_has_no_cache,
                    enabled_and_used,
                    matching == 7,
                    rollback_blocked,
                    fallback_safe,
                    inventory["local_revocations_missing_external"] == 0,
                ]
            )
            else "integration_gate_failed",
            "cache_off_by_default": default_has_no_cache,
            "cache_used_with_flag_and_external_authority": enabled_and_used,
            "identical_rankings_7_of_7": matching == 7,
            "managed_rollback_denied": rollback_blocked,
            "performance_failure_fallback_safe": fallback_safe,
            "warm_query_p50_ms": round(nearest_rank(times[1:], 0.5), 2),
            "warm_query_p95_nearest_rank_ms": round(nearest_rank(times[1:], 0.95), 2),
            "query_samples": len(times) - 1,
            "preflight": inventory,
            "wall_ms": round((time.perf_counter() - started) * 1000, 2),
            "memory": sampled,
            "client_data_used": False,
            "model_inference_used": False,
            "rollout_to_production_approved": False,
        }
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", default=".tmp/ml319/integration.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = validate_managed_path(ROOT / ".tmp/ml319", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=root)
    if output.exists() or output.suffix != ".json":
        parser.error("Use new JSON output under .tmp/ml319 only")
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="integration-", dir=root) as place:
        result = run(Path(place))
        atomic_write_json(output, result)
    print(
        {
            "status": result["status"],
            "same_top5": result["identical_rankings_7_of_7"],
            "fallback_safe": result["performance_failure_fallback_safe"],
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if result["status"] == "synthetic_integration_gates_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
