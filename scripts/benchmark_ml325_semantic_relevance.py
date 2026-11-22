"""Offline Portuguese retrieval pilot; fictional corpus, never an acceptance set."""

from __future__ import annotations

import argparse
import os
import re
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

DOCUMENTS = {
    "ferias": "Férias: o colaborador solicita o descanso anual ao gestor com trinta dias de antecedência. O RH confirma o período aprovado.",
    "despesas": "Reembolso: despesas de viagem precisam de nota fiscal e aprovação do gestor. O financeiro paga o valor em cinco dias úteis.",
    "backup": "Backup: cópias dos documentos são realizadas diariamente. A recuperação de arquivos apagados deve ser solicitada à equipe de infraestrutura.",
    "acesso": "Acesso: quando um funcionário sai da empresa, o administrador revoga as sessões e bloqueia a conta. Dispositivos perdidos são revogados individualmente.",
    "estoque": "Estoque: ao atingir o ponto mínimo de dez unidades, o almoxarifado abre uma solicitação de compra. A reposição exige autorização do comprador.",
    "vendas": "Vendas: o desconto máximo permitido ao vendedor é de cinco por cento. Descontos maiores precisam de aprovação da gerência comercial.",
    "privacidade": "Privacidade: dados pessoais de clientes só podem ser consultados por pessoas autorizadas. A exportação para fornecedores externos exige consentimento e finalidade aprovada.",
    "offline": "Operação offline: documentos e inferência são processados localmente. Sem conexão com a internet, o assistente mantém os modelos e o índice locais disponíveis.",
    "senha": "Senha: o usuário pode alterar sua senha na página de conta. Ao trocar a senha, as sessões antigas são invalidadas e é necessário autenticar novamente.",
    "notificacoes": "Notificações: dispensar um aviso compartilhado registra a leitura apenas para a conta atual. Os outros destinatários continuam vendo o aviso.",
    "entrega": "Entrega: pedidos aprovados são despachados em dois dias úteis. O código de rastreio é enviado ao cliente após a coleta pela transportadora.",
    "contrato": "Contratos: o jurídico revisa a minuta antes da assinatura. Renovação automática exige aviso prévio com sessenta dias de antecedência.",
}
CASES = (
    ("Como peço meu descanso anual e quem confirma?", ("ferias",)),
    ("Paguei a viagem a trabalho: que comprovante preciso para receber de volta?", ("despesas",)),
    ("Apaguei um arquivo importante. Quem pode recuperar a cópia?", ("backup",)),
    ("Um funcionário saiu e perdeu o celular corporativo. Como bloquear os acessos?", ("acesso",)),
    ("Há só dez peças no depósito. Como providenciar mais?", ("estoque",)),
    ("Posso oferecer abatimento acima de cinco por cento ao comprador?", ("vendas",)),
    ("Podemos enviar os dados pessoais dos clientes para um fornecedor?", ("privacidade",)),
    ("A internet caiu. Ainda consigo consultar documentos com o modelo local?", ("offline",)),
    ("Troquei minha senha. As sessões anteriores continuam funcionando?", ("senha",)),
    ("Se eu dispensar um alerta da empresa, ele desaparece para meus colegas?", ("notificacoes",)),
    ("Quanto demora o despacho e quando recebo o rastreamento?", ("entrega",)),
    ("Quem revisa a minuta e quanto tempo antes devo avisar sobre a renovação?", ("contrato",)),
    (
        "Quero pedir férias e receber o dinheiro da viagem: quais são as regras?",
        ("ferias", "despesas"),
    ),
    ("Como recuperar um documento apagado quando estamos sem internet?", ("backup", "offline")),
    (
        "Funcionário desligado e alteração de senha: o que acontece com as sessões?",
        ("acesso", "senha"),
    ),
    (
        "Há aprovação para desconto comercial e também para reposição do estoque?",
        ("vendas", "estoque"),
    ),
)


def quality_metrics(rankings, labels, *, k=3):
    if len(rankings) != len(labels) or not labels or k < 1:
        raise ValueError("Rankings, labels and k must describe a nonempty evaluation.")
    recalls, precisions, reciprocal = [], [], []
    for ranking, expected in zip(rankings, labels, strict=True):
        relevant = set(expected)
        if not relevant:
            raise ValueError("Every query requires an explicit relevance label.")
        chosen = list(dict.fromkeys(ranking[:k]))
        recalls.append(len(relevant.intersection(chosen)) / len(relevant))
        precisions.append(len(relevant.intersection(chosen)) / k)
        reciprocal.append(next((1 / (i + 1) for i, x in enumerate(chosen) if x in relevant), 0))
    return {
        "queries": len(labels),
        "k": k,
        "macro_recall_at_k": float(np.mean(recalls)),
        "macro_precision_at_k": float(np.mean(precisions)),
        "mrr_at_k": float(np.mean(reciprocal)),
        "queries_with_missing_relevant_documents": sum(x < 1 for x in recalls),
    }


def run(scratch: Path, *, encoder_factory=None, available_ram=None):
    from scripts.benchmark_ml23_encoder import MODEL_ALIAS, model_cache_config_available
    from scripts.benchmark_ml322_real_encoder import MIN_AVAILABLE_BYTES, _free_memory_bytes

    report = {
        "stage": "ML.3.25",
        "status": "not_started",
        "corpus": "fictional_portuguese_pilot_not_independent_holdout",
        "documents": len(DOCUMENTS),
        "queries": len(CASES),
        "multilabel_queries": sum(len(labels) > 1 for _, labels in CASES),
        "production_approved": False,
        "customer_data_used": False,
        "installed_flags_changed": False,
        "quality_gate_approved": False,
        "encoder": MODEL_ALIAS,
        "real_encoder": encoder_factory is None,
    }
    free = _free_memory_bytes() if available_ram is None else available_ram
    if free is None or free < MIN_AVAILABLE_BYTES:
        return report | {"status": "skipped_low_or_unknown_free_ram"}
    if encoder_factory is None and not model_cache_config_available():
        return report | {"status": "skipped_encoder_not_cached"}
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

        start = time.perf_counter()
        encoder = encoder_factory()
        report["encoder_load_ms"] = round((time.perf_counter() - start) * 1000, 2)
        from scripts.benchmark_ml0_decision import block_network

        # Initialization uses local_files_only; actual inference/search blocks sockets too.
        with block_network():
            return _evaluate(scratch, encoder, report)


def _evaluate(scratch, encoder, report):
    from ai.rag import RAGService
    from core.rag_isolation import trusted_chunk_metadata
    from scripts.benchmark_ml311_provenance import acting_as
    from scripts.benchmark_ml312_concurrency import settings_for

    names = list(DOCUMENTS)
    queries = [query for query, _ in CASES]
    start = time.perf_counter()
    vectors = np.asarray(
        encoder.encode(list(DOCUMENTS.values()) + queries, show_progress_bar=False),
        dtype=np.float32,
    )
    if (
        vectors.ndim != 2
        or vectors.shape[0] != len(names) + len(queries)
        or not np.isfinite(vectors).all()
    ):
        raise ValueError("Invalid embeddings; evaluation cannot proceed.")
    report["documents_and_queries_encode_ms"] = round((time.perf_counter() - start) * 1000, 2)
    report["dimensions"] = int(vectors.shape[1])

    class QueryEncoder:
        def encode(self, values, **kwargs):
            return vectors[[len(names) + queries.index(value) for value in values]]

    settings = settings_for(scratch)
    settings.rag.enable_hybrid_search = False
    settings.rag.experimental_exact_cache = False
    rankings, foreign_delivered = [], 0
    with (
        acting_as("semantic_owner"),
        patch.object(RAGService, "_get_model", lambda _: QueryEncoder()),
    ):
        service = RAGService(settings=settings)
        try:
            for owner in ("semantic_owner", "foreign_owner"):
                for index, name in enumerate(names):
                    text = DOCUMENTS[name]
                    service.collection.add(
                        ids=[f"{owner}:{name}"],
                        documents=[text],
                        embeddings=[vectors[index].tolist()],
                        metadatas=[
                            trusted_chunk_metadata(
                                owner=owner,
                                doc_name=name,
                                text=text,
                                chunk=text,
                                chunk_index=0,
                                untrusted_metadata=None,
                            )
                        ],
                    )
            for query in queries:
                ids = service._dense_search(query, 3)[0]
                foreign_delivered += sum(not item.startswith("semantic_owner:") for item in ids)
                rankings.append([item.split(":", 1)[1] for item in ids])
        finally:
            service.close()
    labels = [labels for _, labels in CASES]
    lexical = []
    for query in queries:
        tokens = set(re.findall(r"\w+", query.lower()))
        lexical.append(
            sorted(
                names,
                key=lambda name: (
                    -len(tokens.intersection(re.findall(r"\w+", DOCUMENTS[name].lower())))
                ),
            )
        )
    return report | {
        "status": "pilot_measured" if foreign_delivered == 0 else "security_failed",
        "foreign_results_delivered": foreign_delivered,
        "dense": quality_metrics(rankings, labels),
        "lexical_overlap_control": quality_metrics(lexical, labels),
        "per_query": [
            {"query_index": i, "expected": list(labels[i]), "dense": ranks}
            for i, ranks in enumerate(rankings)
        ],
        "limits": [
            "small_authored_corpus",
            "not_human_reviewed_holdout",
            "no_relevance_threshold_promoted",
            "no_reranker_or_hybrid_evaluated",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml325/relevance.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    destination = validate_managed_path(root / args.output, data_root=root / ".tmp/ml325")
    with tempfile.TemporaryDirectory(prefix="celsius-ml325-") as folder:
        result = run(Path(folder))
    atomic_write_json(destination, result)
    print({key: result[key] for key in ("stage", "status", "quality_gate_approved")})
    return 1 if result["status"] == "security_failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
