"""ML.3.10 synthetic multi-account RAG isolation and revocation smoke benchmark.

Fully offline, no embeddings/LLM, no private data. Uses real RAGService,
real module/grant principals and per-account SQLite; old shared data stays
untouched. Evaluation runs ONLY with --run.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml0_decision import (  # noqa: E402
    block_network,
    isolated_settings,
    sample_memory,
)
from scripts.benchmark_ml39_nli_provenance import (  # noqa: E402
    ToyEncoder,
    audit_real_rag,
    grant,
)


def revocation_audit(scratch: Path) -> dict:
    from ai.rag import RAGService
    from core.module_access_context import bind_module_access
    from core.resource_access import Principal, bind_principal
    from core.settings import get_settings

    with isolated_settings(scratch), block_network():
        config = get_settings()
        config.decision.enabled = False
        config.rag.enable_reranking = False
        principal = Principal("account_a", "user", (("knowledge", ("read", "write")),))
        other = Principal("account_b", "user", (("knowledge", ("read", "write")),))
        fixture = "TESTE_REVOGACAO_SOMENTE_DADOS_INVENTADOS"
        with (
            patch.object(RAGService, "_get_model", lambda self: ToyEncoder()),
            patch("ai.rag.get_decision_client") as gate,
        ):
            gate.return_value.enabled = False
            with bind_principal(principal), bind_module_access(grant(principal.id, True)):
                service = RAGService(settings=config)
                try:
                    service.index_document(fixture, "documento-inventado")
                    contents = service.collection.get()
                    metadata = contents["metadatas"][0]
                    has_receipt = bool(
                        metadata.get("owner_id") == principal.id
                        and metadata.get("chunk_sha256")
                        == hashlib.sha256(fixture.encode()).hexdigest()
                        and metadata.get("index_source_sha256")
                        == hashlib.sha256(fixture.encode()).hexdigest()
                        and metadata.get("page_verified") is False
                    )
                    before_remove = any(fixture in t for t in service.search_context(fixture))
                    result = service.remove_document("documento-inventado")
                    after_remove = any(fixture in t for t in service.search_context(fixture))
                finally:
                    service.close()
            with bind_principal(principal), bind_module_access(grant(principal.id, True)):
                reopened = RAGService(settings=config)
                try:
                    after_reopen = bool(reopened.search_context(fixture))
                finally:
                    reopened.close()
            with bind_principal(other), bind_module_access(grant(other.id, True)):
                different = RAGService(settings=config)
                try:
                    other_exposed = bool(different.search_context(fixture))
                    other_removed = "removido" in different.remove_document("documento-inventado")
                finally:
                    different.close()
        return {
            "real_index_write": before_remove,
            "verified_indexed_text_hash_and_owner": has_receipt,
            "remove_issued": "removido" in result,
            "source_exposed_after_remove": after_remove,
            "source_exposed_after_reopen": after_reopen,
            "other_account_exposed": other_exposed,
            "other_account_could_remove": other_removed,
            "original_file_bytes_or_pdf_page_verified": False,
            "requires_trusted_source_migration": True,
        }


def run(scratch: Path) -> dict:
    with sample_memory() as memory:
        start = time.perf_counter()
        isolation = audit_real_rag(scratch / "accounts")
        deletion = revocation_audit(scratch / "revocation")
        isolation_ok = (
            isolation["module_without_permission_blocked"]
            and isolation["owner_can_retrieve_synthetic_passage"]
            and not isolation["another_authorized_knowledge_user_saw_other_owners_passage"]
        )
        deletion_ok = (
            deletion["real_index_write"]
            and deletion["verified_indexed_text_hash_and_owner"]
            and deletion["remove_issued"]
            and not deletion["source_exposed_after_remove"]
            and not deletion["source_exposed_after_reopen"]
            and not deletion["other_account_exposed"]
            and not deletion["other_account_could_remove"]
        )
        return {
            "schema_version": 1,
            "status": "synthetic_isolation_verified_provenance_partial"
            if isolation_ok and deletion_ok
            else "synthetic_isolation_failed",
            "scope": "temporary_SQLite_real_RAG_fake_encoder_no_user_data",
            "inter_account_exposure": isolation[
                "another_authorized_knowledge_user_saw_other_owners_passage"
            ],
            "module_denial_enforced": isolation["module_without_permission_blocked"],
            "inter_account_isolation_pass": isolation_ok,
            "revocation_and_integrity_pass": deletion_ok,
            "original_pdf_provenance_verified": False,
            "measured_time_ms": round((time.perf_counter() - start) * 1000, 3),
            "isolation": isolation,
            "deletion": deletion,
            "memory": memory,
            "production_not_accessed": True,
            "no_auto_model_activation": True,
            "rollout_requires_full_source_provenance_and_security_review": True,
        }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Run isolated synthetic audit")
    parser.add_argument("--output", default=".tmp/ml310/isolated-rag-audit.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml310", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.suffix != ".json" or output.exists():
        parser.error("New JSON output under .tmp/ml310 is required")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="synthetic-",
        dir=area,
        ignore_cleanup_errors=True,
    ) as scratch:
        report = run(Path(scratch))
        atomic_write_json(output, report)
    print(
        {
            "status": report["status"],
            "cross_account_exposure": report["inter_account_exposure"],
            "revocation_and_integrity_pass": report["revocation_and_integrity_pass"],
            "original_pdf_provenance_verified": False,
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if report["status"] == "synthetic_isolation_verified_provenance_partial" else 2


if __name__ == "__main__":
    raise SystemExit(main())
