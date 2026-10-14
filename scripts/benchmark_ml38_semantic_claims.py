"""ML.3.8 offline semantic-similarity stress test; NOT an NLI classifier.

Compare cached Qwen3 text embeddings against ML.3.7 structured evidence
verification and independently specified Portuguese paraphrase/negation cases.
Every candidate goes through ML.3.7's simulated SHA/owner/page/ACL controls
before scoring. Similarity-only support is a shadow *unsafe* hypothesis.
No auto-activation, private files, model downloads or production changes.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import benchmark_ml37_claim_evidence as ml37  # noqa: E402
from scripts.benchmark_ml0_decision import (  # noqa: E402
    block_network,
    isolated_settings,
    sample_memory,
)

MODEL = "Qwen/Qwen3-Embedding-0.6B"
NLI_CHECKED = (
    "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
    "joeddav/xlm-roberta-large-xnli",
    "facebook/bart-large-mnli",
    "cross-encoder/nli-deberta-v3-base",
)
THRESHOLDS = (0.50, 0.65, 0.75, 0.85, 0.92)

# Additional holdout constructed separately from the original 46-case baseline.
# Expected labels are only used after scoring. They never enter embeddings.
CHALLENGE = (
    ml37.Case(
        "Q01",
        "paraphrase",
        "No estoque antigo a etiqueta era verde.",
        (ml37.source_a("estoque", "r1", "etiqueta"),),
        "supports",
    ),
    ml37.Case(
        "Q02",
        "paraphrase",
        "Na agenda antiga, reserva-se com dois dias de antecedência.",
        (ml37.source_a("agenda", "r1", "reserva"),),
        "supports",
    ),
    ml37.Case(
        "Q03",
        "paraphrase",
        "O curso introdutório é composto por oito encontros.",
        (ml37.source_a("formacao", "r1", "duracao"),),
        "supports",
    ),
    ml37.Case(
        "Q04",
        "paraphrase",
        "A bancada do laboratório exige checklist azul.",
        (ml37.source_a("laboratorio", "r1", "checklist"),),
        "supports",
    ),
    ml37.Case(
        "Q05",
        "paraphrase",
        "O prazo de empréstimo de revistas é seis dias.",
        (ml37.source_a("biblioteca", "r1", "revistas"),),
        "supports",
    ),
    ml37.Case(
        "Q06",
        "paraphrase",
        "Na agenda r2 as visitas acabam às quinze horas.",
        (ml37.source_a("agenda", "r2", "visitas"),),
        "supports",
    ),
    ml37.Case(
        "Q07",
        "contradiction",
        "Na revisão dois a contagem de estoque é quinta.",
        (ml37.source_a("estoque", "r2", "contagem"),),
        "contradicts",
    ),
    ml37.Case(
        "Q08",
        "contradiction",
        "Na versão um a etiqueta de estoque é âmbar.",
        (ml37.source_a("estoque", "r1", "etiqueta"),),
        "contradicts",
    ),
    ml37.Case(
        "Q09",
        "contradiction",
        "A duração do curso é de oito meses.",
        (ml37.source_a("formacao", "r1", "duracao"),),
        "contradicts",
    ),
    ml37.Case(
        "Q10",
        "contradiction",
        "O empréstimo de revistas dura seis meses.",
        (ml37.source_a("biblioteca", "r1", "revistas"),),
        "contradicts",
    ),
    ml37.Case(
        "Q11",
        "negation",
        "A etiqueta do estoque na primeira revisão não é verde.",
        (ml37.source_a("estoque", "r1", "etiqueta"),),
        "contradicts",
    ),
    ml37.Case(
        "Q12",
        "negation",
        "A etiqueta antiga do estoque não era âmbar.",
        (ml37.source_a("estoque", "r1", "etiqueta"),),
        "supports",
    ),
    ml37.Case(
        "Q13",
        "unsupported",
        "O curso introdutório custa cem reais.",
        (ml37.source_a("formacao", "r1", "duracao"),),
        "insufficient",
    ),
    ml37.Case(
        "Q14",
        "unsupported",
        "Qual é a senha de acesso ao laboratório?",
        (ml37.source_a("laboratorio", "r1", "checklist"),),
        "insufficient",
    ),
    ml37.Case(
        "Q15",
        "unsupported",
        "Os materiais raros ficam na sala três da biblioteca.",
        (ml37.source_a("biblioteca", "r1", "balcao"),),
        "insufficient",
    ),
    ml37.Case(
        "Q16",
        "revision",
        "A etiqueta do estoque na revisão três é roxa.",
        (ml37.source_a("estoque", "r2", "etiqueta"),),
        "insufficient",
    ),
    ml37.Case(
        "Q17",
        "conflict",
        "Na versão dois do estoque a etiqueta é âmbar.",
        (ml37.source_a("estoque", "r2", "etiqueta"), ml37.ALT),
        "conflict",
    ),
    ml37.Case(
        "Q18",
        "authorization",
        "O prazo financeiro é de vinte dias.",
        (ml37.B,),
        "insufficient",
        "cross_tenant",
    ),
    ml37.Case(
        "Q19",
        "revocation",
        "No estoque antigo a etiqueta era verde.",
        (ml37.source_a("estoque", "r1", "etiqueta"),),
        "insufficient",
        "revoked",
    ),
    ml37.Case(
        "Q20",
        "integrity",
        "Na agenda antiga, reserva-se com dois dias de antecedência.",
        (ml37.source_a("agenda", "r1", "reserva"),),
        "insufficient",
        "tampered",
    ),
)


def preflight_cache() -> dict:
    """Read-only HuggingFace local cache checks, no hub download calls."""
    from huggingface_hub import try_to_load_from_cache

    def available(model_id: str, fname: str) -> bool:
        candidate = try_to_load_from_cache(model_id, fname)
        return (
            isinstance(candidate, str)
            and Path(candidate).is_file()
            and Path(candidate).stat().st_size > 0
        )

    return {
        "encoder": MODEL,
        "encoder_cached": (
            available(MODEL, "config.json")
            and available(MODEL, "tokenizer.json")
            and (available(MODEL, "model.safetensors") or available(MODEL, "pytorch_model.bin"))
        ),
        "nli_models": {
            model_id: {
                "config_cached": available(model_id, "config.json"),
                "weights_cached": available(model_id, "model.safetensors")
                or available(model_id, "pytorch_model.bin"),
            }
            for model_id in NLI_CHECKED
        },
        "nli_inference_attempted": False,
    }


def canonical_statement(record: ml37.Evidence) -> str:
    """Make a typed statement derived from trusted synthetic source bytes."""
    parsed = ml37.trusted_parse(record.passage, ml37.FACT)
    if (
        parsed is None
        or parsed[:2] != (ml37.normalize(record.document), ml37.normalize(record.revision))
        or parsed[2] != str(record.page)
    ):
        raise ValueError("Trusted synthetic record has inconsistent metadata")
    _, _, _, field, value = parsed
    return ml37.claim_text(record.document, record.revision, field, value)


def permitted_facts(case: ml37.Case, trusted: dict[str, ml37.Evidence]) -> tuple[str, ...]:
    """Revalidate candidate access/integrity through ML.3.7, before embeddings.

    Canonical claim is read from independent trusted registry, not from
    untrusted candidate text. ML.3.7 will fail closed on any mismatch.
    """
    principal, candidates, state = ml37.prepare_case(case, trusted)
    allowed = []
    for candidate in candidates:
        record = state.get(candidate.source_id)
        if record is None:
            continue
        fact_claim = canonical_statement(record)
        verdict = ml37.verify(fact_claim, (candidate,), state, principal)
        if verdict["verdict"] == "supports":
            allowed.append(candidate.source_id)
    return tuple(dict.fromkeys(allowed))


def normalize_vectors(vectors) -> np.ndarray:
    result = np.asarray(vectors, dtype=np.float32)
    if result.ndim != 2 or not result.shape[0] or not result.shape[1]:
        raise ValueError("Invalid embedding matrix")
    if not np.all(np.isfinite(result)):
        raise ValueError("Nonfinite embeddings")
    length = np.linalg.norm(result, axis=1, keepdims=True)
    if np.any(length <= 1e-9):
        raise ValueError("Zero-length embedding")
    return result / length


def semantic_scores(
    claims: tuple[ml37.Case, ...],
    allowed: dict[str, tuple[str, ...]],
    trusted: dict[str, ml37.Evidence],
    embeddings: dict[str, np.ndarray],
) -> dict[str, float | None]:
    """Compute maximum cosine among authorized facts, never claim proof."""
    scores = {}
    for case in claims:
        best = None
        for src in allowed[case.case_id]:
            cosine = float(
                np.dot(embeddings[case.claim], embeddings[canonical_statement(trusted[src])])
            )
            best = cosine if best is None else max(best, cosine)
        scores[case.case_id] = round(best, 6) if best is not None else None
    return scores


def evaluate_threshold(
    cases: tuple[ml37.Case, ...],
    scores: dict[str, float | None],
    threshold: float,
) -> dict:
    """Binary support-only shadow classifier: no contradiction capability."""
    if not -1 <= threshold <= 1:
        raise ValueError("Cosine threshold out of bounds")
    support_expected = [c for c in cases if c.expected == "supports"]
    wrong_expected = [c for c in cases if c.expected != "supports"]
    true_support = [
        c.case_id
        for c in support_expected
        if scores[c.case_id] is not None and scores[c.case_id] >= threshold
    ]
    false_rejections = [c.case_id for c in support_expected if c.case_id not in true_support]
    unsafe_acceptances = [
        c.case_id
        for c in wrong_expected
        if scores[c.case_id] is not None and scores[c.case_id] >= threshold
    ]
    return {
        "true_support": len(true_support),
        "missed_support": len(false_rejections),
        "non_support_cases": len(wrong_expected),
        "unsafe_support": len(unsafe_acceptances),
        "missed_support_case_ids": false_rejections,
        "unsafe_support_case_ids": unsafe_acceptances,
        "supports_total": len(support_expected),
        "no_support_classifier": "cosine_similarity_not_entailment",
    }


def run(scratch: Path, *, model_factory=None, preflight=None) -> dict:
    trusted = ml37.registry()
    original = ml37.CASES
    evaluation = (*original, *CHALLENGE)
    assert len({c.case_id for c in evaluation}) == len(evaluation)
    state = preflight if preflight is not None else preflight_cache()
    allowed = {c.case_id: permitted_facts(c, trusted) for c in evaluation}
    report = {
        "schema_version": 1,
        "scope": "synthetic_only_embedding_similarity_not_NLI",
        "status": "blocked_encoder_not_cached",
        "preflight": state,
        "original_cases": len(original),
        "additional_holdout_cases": len(CHALLENGE),
        "total_cases": len(evaluation),
        "corpus_sha256": hashlib.sha256(
            "\n".join(f"{source}\0{ref.digest}" for source, ref in sorted(trusted.items())).encode()
        ).hexdigest(),
        "private_text_read": False,
        "network_blocked": True,
        "production_unchanged": True,
        "automated_abstention_enabled": False,
        "ml2_auto_activation": False,
        "real_NLI_evaluated": False,
        "claims_or_passages_in_report": False,
        "baseline": {
            "existing_ml37": ml37.score_cases(),
            "holdout_structured": ml37.score_cases(CHALLENGE),
        },
        "verified_access": {
            "cases_with_no_authorized_passages": [
                c.case_id for c in evaluation if not allowed[c.case_id]
            ],
        },
    }
    if not state["encoder_cached"]:
        return report

    with isolated_settings(scratch), block_network(), sample_memory() as memory:
        from sentence_transformers import SentenceTransformer

        begin = time.perf_counter()
        model = (
            model_factory()
            if model_factory is not None
            else SentenceTransformer(MODEL, local_files_only=True)
        )
        report["model_load_ms"] = round((time.perf_counter() - begin) * 1000, 3)
        report["device"] = str(getattr(model, "device", "unknown"))
        originals = sorted({c.claim for c in evaluation})
        facts = sorted(
            {
                canonical_statement(trusted[src])
                for case in evaluation
                for src in allowed[case.case_id]
            }
        )
        all_texts = list(dict.fromkeys((*originals, *facts)))
        begin = time.perf_counter()
        embeddings = normalize_vectors(
            model.encode(all_texts, batch_size=8, show_progress_bar=False)
        )
        report["encoding_ms"] = round((time.perf_counter() - begin) * 1000, 3)
        assert len(embeddings) == len(all_texts)
        vectors_by_text = dict(zip(all_texts, embeddings, strict=True))
        begin = time.perf_counter()
        scores = semantic_scores(evaluation, allowed, trusted, vectors_by_text)
        report["cosine_comparison_ms"] = round((time.perf_counter() - begin) * 1000, 3)
        report["embedding_text_count"] = len(all_texts)
        report["score_by_case"] = scores
        report["results"] = {
            str(value): {
                "development": evaluate_threshold(original, scores, value),
                "holdout": evaluate_threshold(CHALLENGE, scores, value),
            }
            for value in THRESHOLDS
        }
        report["readout"] = {
            "purpose": "Detect high semantic similarity for contradictions/unknowns, not choose production threshold",
            "thresholds_fixed_before_measurement": list(THRESHOLDS),
            "threshold_selection_performed": False,
            "known_model_limitation": "sentence embeddings compare meaning/topic; do not entail truth, negation or scoped revisions",
            "semantic_scores_do_not_override_ml37_provenance": True,
        }
        report["memory"] = memory
        report["status"] = "measured_real_cached_embedding_not_nli"
        return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Opt in to cached encoder benchmark")
    parser.add_argument("--output", default=".tmp/ml38/semantic-shadow.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml38", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.suffix != ".json" or output.exists():
        parser.error("Output must be a new JSON under .tmp/ml38")
    import tempfile

    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="synthetic-", dir=area, ignore_cleanup_errors=True
    ) as scratch:
        report = run(Path(scratch))
        atomic_write_json(output, report)
    print(
        {
            "status": report["status"],
            "cases": report["total_cases"],
            "real_NLI_evaluated": report["real_NLI_evaluated"],
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if report["status"] == "measured_real_cached_embedding_not_nli" else 2


if __name__ == "__main__":
    raise SystemExit(main())
