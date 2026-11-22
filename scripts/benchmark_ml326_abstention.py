"""Offline answerability probe: calibrate a cosine threshold, then freeze it.

Fictional author-written corpus only. No production routing or answer generation.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import os
from pathlib import Path
from unittest.mock import patch

import numpy as np

from scripts.benchmark_ml325_semantic_relevance import DOCUMENTS

# Calibration and evaluation use distinct document families. Labels describe
# whether the corpus actually contains the requested fact, not topic similarity.
CALIBRATION = (
    ("cal-01", "Como solicitar férias e com que antecedência?", "ferias"),
    ("cal-02", "Qual comprovante e prazo são exigidos no reembolso?", "despesas"),
    ("cal-03", "Quem recupera os arquivos excluídos?", "backup"),
    ("cal-04", "Como impedir acesso após o desligamento de um funcionário?", "acesso"),
    ("cal-05", "Qual é a quantidade mínima para iniciar reposição de estoque?", "estoque"),
    ("cal-06", "Quem aprova desconto superior ao limite do vendedor?", "vendas"),
    ("cal-07", "Quantos dias de férias ainda tenho disponíveis este ano?", None),
    ("cal-08", "Qual foi o valor exato do meu último reembolso de viagem?", None),
    ("cal-09", "Em qual servidor está o backup de ontem e qual seu tamanho?", None),
    ("cal-10", "Qual funcionário teve sua conta bloqueada ontem?", None),
    ("cal-11", "Quantas unidades do produto Caneta Azul existem agora no estoque?", None),
    ("cal-12", "Qual desconto a gerente aprovou para o cliente Pedro ontem?", None),
)
EVALUATION = (
    ("eval-01", "O que é necessário para exportar dados pessoais a fornecedores?", "privacidade"),
    ("eval-02", "Os modelos locais continuam disponíveis sem internet?", "offline"),
    ("eval-03", "O que acontece com sessões antigas depois de alterar a senha?", "senha"),
    ("eval-04", "Dispensar um aviso compartilhado afeta os outros destinatários?", "notificacoes"),
    ("eval-05", "Qual o prazo de despacho e quando é enviado o rastreio?", "entrega"),
    ("eval-06", "Qual área revisa contratos e qual o prazo de aviso para renovação?", "contrato"),
    ("eval-07", "Quais clientes deram consentimento para exportação no mês passado?", None),
    ("eval-08", "Qual é a velocidade exata do assistente offline em tokens por segundo?", None),
    ("eval-09", "Qual é a senha atual do usuário Carlos?", None),
    ("eval-10", "Quantas notificações a Ana dispensou hoje?", None),
    ("eval-11", "Qual é o código de rastreio do pedido 12345?", None),
    ("eval-12", "Em que dia vence o contrato da empresa Aurora?", None),
    ("eval-13", "Qual será o resultado do próximo sorteio da loteria?", None),
    ("eval-14", "Qual foi a temperatura na superfície de Marte ontem?", None),
)


def decision_metrics(records, threshold):
    if not records or not math.isfinite(threshold):
        raise ValueError("A finite threshold and nonempty records are required.")
    positives = [r for r in records if r["expected"] is not None]
    negatives = [r for r in records if r["expected"] is None]
    if not positives or not negatives or any(not math.isfinite(r["score"]) for r in records):
        raise ValueError("Both labels and finite scores are required.")
    accepted = [r for r in positives if r["score"] >= threshold]
    false_accepts = [r for r in negatives if r["score"] >= threshold]
    correct = [r for r in accepted if r["top_document"] == r["expected"]]
    return {
        "answerable": len(positives),
        "unanswerable": len(negatives),
        "accepted_answerable": len(accepted),
        "correctly_routed_answerable": len(correct),
        "false_accepts": len(false_accepts),
        "false_accept_rate": len(false_accepts) / len(negatives),
        "answerable_recall": len(accepted) / len(positives),
        "correct_answerable_recall": len(correct) / len(positives),
        "false_accept_ids": [r["id"] for r in false_accepts],
    }


def calibrate(records):
    scores = sorted({float(r["score"]) for r in records})
    if not scores or any(not math.isfinite(x) for x in scores):
        raise ValueError("Finite calibration scores required.")
    # Strictly above the maximum remains a valid candidate: rejecting everything
    # is reported as zero recall, never treated as a successful safety solution.
    candidates = scores + [math.nextafter(scores[-1], math.inf)]
    eligible = [(t, decision_metrics(records, t)) for t in candidates]
    eligible = [(t, m) for t, m in eligible if m["false_accepts"] == 0]
    return max(eligible, key=lambda item: (item[1]["correct_answerable_recall"], -item[0]))


def score_vectors(vectors):
    names = list(DOCUMENTS)
    cases = CALIBRATION + EVALUATION
    matrix = np.asarray(vectors, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[0] != len(names) + len(cases):
        raise ValueError("Unexpected embedding shape.")
    norms = np.linalg.norm(matrix, axis=1)
    if not np.isfinite(matrix).all() or not np.isfinite(norms).all() or np.any(norms == 0):
        raise ValueError("Invalid or zero-norm embeddings.")
    matrix = matrix / norms[:, None]
    similarities = matrix[len(names) :] @ matrix[: len(names)].T
    records = []
    for (item_id, _, expected), scores in zip(cases, similarities, strict=True):
        best = int(np.argmax(scores))
        records.append(
            {
                "id": item_id,
                "expected": expected,
                "top_document": names[best],
                "score": float(scores[best]),
            }
        )
    calibration, evaluation = records[: len(CALIBRATION)], records[len(CALIBRATION) :]
    threshold, cal_metrics = calibrate(calibration)
    test_metrics = decision_metrics(evaluation, threshold)
    observed = (
        cal_metrics["correct_answerable_recall"] >= 0.9
        and test_metrics["correct_answerable_recall"] >= 0.9
        and test_metrics["false_accepts"] == 0
    )
    return {
        "threshold_from_calibration_only": threshold,
        "calibration": cal_metrics,
        "evaluation_frozen_threshold": test_metrics,
        "pilot_numeric_gate_pass": observed,
        "status": "pilot_numeric_pass_requires_independent_review"
        if observed
        else "abstention_gate_blocked",
        "scores": records,
    }


def run(*, encoder_factory=None, available_ram=None, score_fn=None):
    from scripts.benchmark_ml23_encoder import MODEL_ALIAS, model_cache_config_available
    from scripts.benchmark_ml322_real_encoder import MIN_AVAILABLE_BYTES, _free_memory_bytes

    report = {
        "stage": "ML.3.26",
        "encoder": MODEL_ALIAS,
        "real_encoder": encoder_factory is None,
        "production_approved": False,
        "installed_flags_changed": False,
        "quality_gate_approved": False,
        "customer_data_used": False,
        "scope": "cosine_answerability_probe_not_response_or_rag_acl_acceptance",
        "corpus": "fictional_author_written_not_independent_human_holdout",
        "calibration_families": [x[2] for x in CALIBRATION if x[2]],
        "evaluation_families": [x[2] for x in EVALUATION if x[2]],
    }
    memory = _free_memory_bytes() if available_ram is None else available_ram
    if memory is None or memory < MIN_AVAILABLE_BYTES:
        return report | {"status": "skipped_low_or_unknown_free_ram"}
    if encoder_factory is None and not model_cache_config_available():
        return report | {"status": "skipped_encoder_not_cached"}
    texts = list(DOCUMENTS.values()) + [x[1] for x in CALIBRATION + EVALUATION]
    report["fixture_sha256"] = hashlib.sha256("\n".join(texts).encode()).hexdigest()
    with patch.dict(
        os.environ,
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_DATASETS_OFFLINE": "1",
            "TOKENIZERS_PARALLELISM": "false",
        },
    ):
        if encoder_factory is None:
            import torch
            from sentence_transformers import SentenceTransformer

            from core.embeddings import resolve_embedding_model_name

            torch.set_num_threads(min(4, max(1, os.cpu_count() or 1)))

            def encoder_factory():
                return SentenceTransformer(
                    resolve_embedding_model_name(MODEL_ALIAS),
                    device="cpu",
                    local_files_only=True,
                    trust_remote_code=False,
                )

        encoder = encoder_factory()
        from scripts.benchmark_ml0_decision import block_network

        with block_network():
            vectors = encoder.encode(texts, show_progress_bar=False, batch_size=8)
        return report | (score_fn or score_vectors)(vectors)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml326/abstention.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    destination = validate_managed_path(root / args.output, data_root=root / ".tmp/ml326")
    result = run()
    atomic_write_json(destination, result)
    print({key: result[key] for key in ("stage", "status", "quality_gate_approved")})
    # Blocked is a completed experiment, not approval. The report preserves it.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
