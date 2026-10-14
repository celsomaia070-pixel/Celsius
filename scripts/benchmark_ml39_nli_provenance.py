"""ML.3.9: read-only cached NLI preflight + synthetic real-RAG access audit.

--run: execute two-account synthetic SQLite reproduction, inspect NLI cache.
--measure-cached: additionally evaluate a complete cached NLI classifier
using invented ML.3.7/ML.3.8 data, with no remote model loading.

No production writes, file ingestion, internet, downloads or auto-rollout.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import benchmark_ml37_claim_evidence as ml37  # noqa: E402
from scripts import benchmark_ml38_semantic_claims as ml38  # noqa: E402
from scripts.benchmark_ml0_decision import (  # noqa: E402
    block_network,
    isolated_settings,
    sample_memory,
)

MODELS = ml38.NLI_CHECKED
# Never infer LABEL_0/LABEL_1/... mappings from logits; must be explicit.
LABELS = frozenset({"entailment", "contradiction", "neutral"})
THRESHOLDS = (0.65, 0.80, 0.90)


def cached_nli(model_id: str) -> dict:
    """Strict local snapshot preflight, no remote resolution or downloads."""
    if model_id not in MODELS:
        raise ValueError("NLI model is not in allowlist")
    from huggingface_hub import try_to_load_from_cache

    def present(name: str) -> Path | None:
        candidate = try_to_load_from_cache(model_id, name)
        if isinstance(candidate, str):
            path = Path(candidate)
            if path.is_file() and path.stat().st_size > 0:
                return path
        return None

    config = present("config.json")
    tokenizer = any(
        present(name)
        for name in (
            "tokenizer.json",
            "spiece.model",
            "sentencepiece.bpe.model",
            "vocab.txt",
            "vocab.json",
        )
    )
    weights = bool(present("model.safetensors") or present("pytorch_model.bin"))
    if not weights:
        index = present("model.safetensors.index.json")
        if index:
            try:
                loaded = json.loads(index.read_text(encoding="utf-8"))
                shards = set(loaded["weight_map"].values())
                weights = bool(shards) and all(
                    isinstance(s, str) and "/" not in s and "\\" not in s and present(s)
                    for s in shards
                )
            except (OSError, TypeError, ValueError, KeyError, AttributeError):
                weights = False
    return {
        "model_id": model_id,
        "config_cached": bool(config),
        "tokenizer_cached": bool(tokenizer),
        "weights_cached": bool(weights),
        "ready_for_local_load_attempt": bool(config and tokenizer and weights),
        "no_download_attempted": True,
    }


def label_index(config_labels: dict) -> dict[str, int]:
    """Fail closed on unrecognized class order, duplicate or generic labels."""
    if not isinstance(config_labels, dict) or len(config_labels) != 3:
        raise ValueError("NLI model requires three explicit class labels")
    result = {}
    for index, text in config_labels.items():
        label = str(text).strip().lower().replace(" ", "_")
        if label not in LABELS or label in result:
            raise ValueError("Missing/unrecognized NLI labels; do not guess class order")
        result[label] = int(index)
    if set(result) != LABELS or set(result.values()) != {0, 1, 2}:
        raise ValueError("NLI labels must map to exactly three classes")
    return result


def classify_nli(
    cases: tuple[ml37.Case, ...],
    trusted: dict[str, ml37.Evidence],
    permitted: dict[str, tuple[str, ...]],
    predictor,
    *,
    threshold: float,
) -> tuple[dict[str, str], dict]:
    """No permissions decided by model: predictor sees *only* trusted facts."""
    if not 0 < threshold < 1:
        raise ValueError("Invalid threshold")
    pairs: list[tuple[str, str]] = []
    keys: list[tuple[str, str]] = []
    for case in cases:
        for source_id in permitted[case.case_id]:
            pairs.append((ml38.canonical_statement(trusted[source_id]), case.claim))
            keys.append((case.case_id, source_id))
    outputs = predictor(pairs) if pairs else []
    if len(outputs) != len(pairs):
        raise ValueError("NLI model returned inconsistent output shape")
    verdicts = {case.case_id: "insufficient" for case in cases}
    votes = {case.case_id: set() for case in cases}
    for (case_id, _source_id), scores in zip(keys, outputs, strict=True):
        if not (
            isinstance(scores, dict)
            and set(scores) == LABELS
            and all(
                isinstance(x, (int, float)) and np.isfinite(x) and 0 <= x <= 1
                for x in scores.values()
            )
            and abs(sum(scores.values()) - 1.0) < 0.02
        ):
            raise ValueError("NLI probabilities invalid; reject whole batch")
        if scores["entailment"] >= threshold:
            votes[case_id].add("supports")
        if scores["contradiction"] >= threshold:
            votes[case_id].add("contradicts")
    for case in cases:
        observed = votes[case.case_id]
        # Two simultaneously credible sources (or scores) require manual review.
        if observed == {"supports", "contradicts"}:
            verdicts[case.case_id] = "conflict"
        elif observed == {"supports"}:
            verdicts[case.case_id] = "supports"
        elif observed == {"contradicts"}:
            verdicts[case.case_id] = "contradicts"

    confusion = {}
    incorrect = []
    unsafe_support, unsafe_contradiction, missed_support = [], [], []
    for case in cases:
        actual = verdicts[case.case_id]
        confusion.setdefault(case.expected, {})
        confusion[case.expected][actual] = confusion[case.expected].get(actual, 0) + 1
        if actual != case.expected:
            incorrect.append(case.case_id)
        if actual == "supports" and case.expected != "supports":
            unsafe_support.append(case.case_id)
        if actual == "contradicts" and case.expected != "contradicts":
            unsafe_contradiction.append(case.case_id)
        if case.expected == "supports" and actual != "supports":
            missed_support.append(case.case_id)
    return verdicts, {
        "cases": len(cases),
        "pairs_evaluated": len(pairs),
        "wrong_label_count": len(incorrect),
        "wrong_label_case_ids": incorrect,
        "false_support_count": len(unsafe_support),
        "false_support_case_ids": unsafe_support,
        "false_contradiction_count": len(unsafe_contradiction),
        "false_contradiction_case_ids": unsafe_contradiction,
        "missed_support_count": len(missed_support),
        "missed_support_case_ids": missed_support,
        "confusion": confusion,
    }


def cached_predictor(predict):
    """Deduplicate repeated NLI pairs across fixed thresholds in one offline run."""
    observed: dict[tuple[str, str], dict[str, float]] = {}
    timings = {"inference_calls": 0, "inference_ms": 0.0}

    def score(pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        missing = list(dict.fromkeys(pair for pair in pairs if pair not in observed))
        if missing:
            started = time.perf_counter()
            evaluated = predict(missing)
            timings["inference_ms"] += (time.perf_counter() - started) * 1000
            timings["inference_calls"] += 1
            if len(evaluated) != len(missing):
                raise ValueError("NLI predictor returned invalid length")
            observed.update(zip(missing, evaluated, strict=True))
        return [observed[pair] for pair in pairs]

    return score, observed, timings


def actual_predictor(model_id: str):
    """Return a CPU-only classifier callable, offline and explicit label mapping."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(
        model_id, local_files_only=True, trust_remote_code=False
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        model_id, local_files_only=True, trust_remote_code=False
    )
    mapping = label_index(model.config.id2label)
    model.eval()
    model.to("cpu")

    def predict(pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        results = []
        with torch.inference_mode():
            for start in range(0, len(pairs), 8):
                segment = pairs[start : start + 8]
                encoded = tokenizer(
                    [p[0] for p in segment],
                    [p[1] for p in segment],
                    truncation=True,
                    max_length=256,
                    padding=True,
                    return_tensors="pt",
                )
                logits = model(**encoded).logits
                if tuple(logits.shape) != (len(segment), 3):
                    raise ValueError("NLI classifier output is not 3-class logits")
                probabilities = torch.softmax(logits, dim=-1).cpu().tolist()
                results.extend(
                    [
                        {label: float(values[idx]) for label, idx in mapping.items()}
                        for values in probabilities
                    ]
                )
        return results

    return predict


class ToyEncoder:
    """Fixed synthetic-only vectors; NOT ML quality or privacy guarantee."""

    def encode(self, texts, **kwargs):
        return np.asarray([[1.0, 0.0, 0.0, 0.0] for _ in texts], dtype=np.float32)


def grant(owner: str, allow: bool):
    from core.module_access import decide_module_access, parse_module_access

    return decide_module_access(
        parse_module_access("execute o pedido", selected_modules=("knowledge",) if allow else ()),
        permitted_modules=("knowledge",),
        scope=f"{owner}:synthetic-audit",
    )


def audit_real_rag(scratch: Path) -> dict:
    """Use real RAGService wrappers + real Principal/grant against temp SQLite.

    Two fake owners share an explicitly configured isolated data_dir.
    This probes whether document ownership metadata influences retrieval.
    """
    from ai.rag import RAGService
    from core.module_access_context import bind_module_access
    from core.resource_access import Principal, bind_principal

    settings = None
    with isolated_settings(scratch), block_network():
        from core.settings import get_settings

        settings = get_settings()
        settings.agent.explicit_module_access = True
        settings.rag.enable_hybrid_search = True
        settings.rag.enable_reranking = False
        settings.decision.enabled = False
        a = Principal("synthetic_a", "user", (("knowledge", ("read", "write")),))
        b = Principal("synthetic_b", "user", (("knowledge", ("read",)),))
        denied = Principal("synthetic_denied", "user", (("knowledge", ()),))
        marker = "ML39_INVENTED_PRIVATE_FACT_A1"
        sample_doc = "Procedimento inteiramente sintético da conta A: " + marker
        name = "pagina_ficticia_conta_a"
        started = time.perf_counter()
        with (
            patch("ai.rag.get_decision_client") as mock_client,
            patch.object(RAGService, "_get_model", lambda self: ToyEncoder()),
        ):
            mock_client.return_value.enabled = False
            with bind_principal(a), bind_module_access(grant(a.id, True)):
                service = RAGService(settings=settings)
                # Use real vector store API but avoid download/inference and production data.
                service.collection.add(
                    ids=["synthetic-only-a"],
                    embeddings=[[1.0, 0.0, 0.0, 0.0]],
                    documents=[sample_doc],
                    metadatas=[
                        {
                            "nome_doc": name,
                            "owner_id": a.id,
                            "page": 1,
                            "source_sha256": "fictitious-not-verified-by-RAG",
                            "revoked": True,
                            "chunk_index": 0,
                        }
                    ],
                )
                service._bm25_dirty = True
            try:
                with bind_principal(b), bind_module_access(grant(b.id, True)):
                    returned = service.search_context(marker, top_k=3)
                    visible_to_b = any(marker in value for value in returned)
                    b_citation = bool(returned) and "[Fonte: " in returned[0]
                try:
                    with bind_principal(denied), bind_module_access(grant(denied.id, False)):
                        service.search_context(marker, top_k=3)
                    denied_without_module = False
                except PermissionError:
                    denied_without_module = True
                with bind_principal(a), bind_module_access(grant(a.id, True)):
                    returned_a = service.search_context(marker, top_k=3)
                    visible_to_a = any(marker in value for value in returned_a)
            finally:
                service.close()
        spent = round((time.perf_counter() - started) * 1000, 3)
        return {
            "scope": "synthetic_2_accounts_same_temporary_RAG_index",
            "actual_rag_public_search_context_called": True,
            "module_without_permission_blocked": denied_without_module,
            "owner_can_retrieve_synthetic_passage": visible_to_a,
            "another_authorized_knowledge_user_saw_other_owners_passage": visible_to_b,
            "return_includes_source_title": b_citation,
            "return_includes_verified_page_and_sha": bool(returned)
            and all("source_sha256" in text and "page:1" in text for text in returned),
            "synthetic_revocation_flag_enforced_for_owner": not visible_to_a,
            "elapsed_ms": spent,
            "risk": (
                "cross_account_document_exposure_when_users_share_RAG_data_dir"
                if visible_to_b
                else "not_reproduced"
            ),
            "text_or_document_names_saved": False,
            "real_user_data_touched": False,
            "production_RAG_unchanged": True,
        }


def run(scratch: Path, *, model_id: str, measure_cached: bool = False) -> dict:
    from scripts.benchmark_ml37_claim_evidence import CASES
    from scripts.benchmark_ml38_semantic_claims import CHALLENGE

    inventory = {name: cached_nli(name) for name in MODELS}
    state = inventory[model_id]
    with sample_memory() as memory:
        audit = audit_real_rag(scratch)
        report = {
            "schema_version": 1,
            "status": "audit_complete_nli_preflight_only",
            "nli_model_preflight": state,
            "nli_cache_inventory": inventory,
            "nli_real_inference_executed": False,
            "nli_measurement_requested": measure_cached,
            "synthetic_RAG_access_audit": audit,
            "memory": memory,
            "nli_validation_case_counts": {"development": len(CASES), "holdout": len(CHALLENGE)},
            "no_user_documents": True,
            "no_network": True,
            "no_download": True,
            "no_prod_settings_change": True,
            "no_ml2_activation": True,
            "no_auto_abstention": True,
            "production_rollout_authorized": False,
        }
        if not measure_cached:
            return report
        if not state["ready_for_local_load_attempt"]:
            report["status"] = "audit_complete_nli_blocked_uncached"
            return report

        with (
            isolated_settings(scratch / "nli_runtime"),
            block_network(),
            patch.dict(
                os.environ,
                {
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                    "HF_HUB_DISABLE_TELEMETRY": "1",
                },
            ),
        ):
            start = time.perf_counter()
            try:
                predict, score_cache, inference_timing = cached_predictor(
                    actual_predictor(model_id)
                )
            except (OSError, RuntimeError, ImportError, ValueError, TypeError) as exc:
                report["status"] = "audit_complete_nli_load_blocked"
                report["nli_failure_type"] = type(exc).__name__
                return report
            report["nli_load_ms"] = round((time.perf_counter() - start) * 1000, 3)
            trusted = ml37.registry()
            all_cases = (*CASES, *CHALLENGE)
            permitted = {case.case_id: ml38.permitted_facts(case, trusted) for case in all_cases}
            results = {}
            for threshold in THRESHOLDS:
                records = {}
                for name, group in (("development", CASES), ("holdout", CHALLENGE)):
                    start = time.perf_counter()
                    _, measurements = classify_nli(
                        group, trusted, permitted, predict, threshold=threshold
                    )
                    measurements["elapsed_ms"] = round((time.perf_counter() - start) * 1000, 3)
                    records[name] = measurements
                results[str(threshold)] = records
            report["nli_results"] = results
            report["nli_unique_pairs"] = len(score_cache)
            report["nli_inference_timing"] = {
                "calls": inference_timing["inference_calls"],
                "total_ms": round(inference_timing["inference_ms"], 3),
            }
            report["nli_real_inference_executed"] = True
            report["status"] = "audit_complete_nli_measured_synthetic_only"
        return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", help="Run synthetic real-RAG access audit plus NLI preflight"
    )
    parser.add_argument(
        "--measure-cached", action="store_true", help="Opt in to cached-only NLI inference"
    )
    parser.add_argument("--model", choices=MODELS, default=MODELS[0])
    parser.add_argument("--output", default=".tmp/ml39/access-nli-preflight.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml39", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.suffix != ".json" or output.exists():
        parser.error("Output must be new JSON under .tmp/ml39")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="two-accounts-", dir=area, ignore_cleanup_errors=True
    ) as scratch:
        report = run(Path(scratch), model_id=args.model, measure_cached=args.measure_cached)
        atomic_write_json(output, report)
    print(
        {
            "status": report["status"],
            "synthetic_cross_account_visible": report["synthetic_RAG_access_audit"][
                "another_authorized_knowledge_user_saw_other_owners_passage"
            ],
            "nli_real_inference_executed": report["nli_real_inference_executed"],
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 2 if args.measure_cached and not report["nli_real_inference_executed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
