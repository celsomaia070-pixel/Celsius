"""ML.3.3: benchmark isolated of document/page retrieval with synthetic distractors.

No user documents, no customer database, no network or model downloads. Uses
production RAGService and SQLite, but a temporary dataset/configuration.
Reports only identifiers and aggregate metrics, never texts/queries.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import statistics
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Reuse audited offline / settings / RSS controls; no production configuration mutated.
from scripts.benchmark_ml0_decision import (  # noqa: E402
    block_network,
    isolated_settings,
    latency,
    sample_memory,
)

# Fictional operating procedures; differences between revisions are deliberate.
FACTS: dict[str, tuple[str, ...]] = {
    "estoque_r1": (
        "o recebimento exige duas assinaturas em papel",
        "a contagem semanal acontece na quinta-feira",
        "a cor da etiqueta de retorno é verde",
        "a divergência deve ser comunicada ao supervisor do galpão",
    ),
    "estoque_r2": (
        "o recebimento exige leitura de QR e validação digital",
        "a contagem semanal acontece na terça-feira",
        "a cor da etiqueta de retorno é âmbar",
        "a divergência deve ser comunicada ao robô de auditoria interno",
    ),
    "agenda_r1": (
        "a reserva antecipada mínima é de dois dias",
        "as visitas externas terminam às dezesseis horas",
        "o lembrete é enviado na manhã anterior",
        "a remarcação depende da recepção da unidade",
    ),
    "agenda_r2": (
        "a reserva antecipada mínima é de quatro dias",
        "as visitas externas terminam às quinze horas",
        "o lembrete é enviado dois dias antes",
        "a remarcação depende da equipe de planejamento",
    ),
    "laboratorio_r1": (
        "o inventário dos microscópios ocorre mensalmente",
        "as amostras fictícias usam caixas laranja",
        "a verificação da bancada exige um checklist azul",
        "o manual permite somente observações em temperatura ambiente",
    ),
    "biblioteca_r1": (
        "o prazo de empréstimo de revistas é de seis dias",
        "a devolução de materiais ilustrados ocorre no balcão três",
        "o catálogo infantil é atualizado em fevereiro",
        "a reserva de volumes raros requer justificativa escrita",
    ),
    "privacidade_r1": (
        "as cópias de teste expiram após sete dias",
        "o responsável por incidentes simulados é o coordenador de acesso",
        "os logs sintéticos são revisados a cada quinzena",
        "o descarte do ambiente de treinamento usa apagamento supervisionado",
    ),
    "transporte_r1": (
        "o roteiro da rota azul é validado pela central",
        "o veículo de apoio sai da base às oito horas",
        "a prova de entrega fictícia usa um código de seis dígitos",
        "a manutenção do carrinho ocorre depois de vinte viagens",
    ),
    "financeiro_r1": (
        "a conferência de recibos simulados ocorre na sexta-feira",
        "as faturas de teste têm prefixo FICT",
        "o fechamento mensal demonstrativo acontece no dia vinte",
        "a conciliação de treino é revisada por duas pessoas",
    ),
    "formacao_r1": (
        "o curso introdutório prevê oito encontros",
        "o módulo de leitura tem três exercícios guiados",
        "a avaliação prática é aplicada no último encontro",
        "a oficina de acessibilidade utiliza instruções por áudio",
    ),
}
SOURCE = re.compile(r"^\[Fonte: (ml33_[a-z0-9_]+_p[0-9]{2}), trecho ([0-9]+)\]\n")
PAGES = 4


@dataclass(frozen=True)
class Case:
    case_id: str
    group: str
    question: str
    expected_source: str | None


CASES = (
    Case(
        "X01",
        "exact_page",
        "No estoque revisão um, que assinaturas validam o recebimento?",
        "ml33_estoque_r1_p01",
    ),
    Case(
        "X02",
        "exact_page",
        "Em que dia é feita a contagem na revisão dois do estoque?",
        "ml33_estoque_r2_p02",
    ),
    Case(
        "X03",
        "exact_page",
        "Qual a cor das caixas de amostras do laboratório?",
        "ml33_laboratorio_r1_p02",
    ),
    Case(
        "X04",
        "exact_page",
        "Em que balcão ocorre a devolução de materiais ilustrados?",
        "ml33_biblioteca_r1_p02",
    ),
    Case(
        "X05",
        "exact_page",
        "Qual o prazo para cópias de teste deixarem de existir?",
        "ml33_privacidade_r1_p01",
    ),
    Case(
        "X06",
        "exact_page",
        "Qual é o prefixo das faturas de demonstração?",
        "ml33_financeiro_r1_p02",
    ),
    Case(
        "P01",
        "paraphrase",
        "Na versão nova, como é autorizado o ingresso de mercadorias?",
        "ml33_estoque_r2_p01",
    ),
    Case(
        "P02",
        "paraphrase",
        "Até que horas as equipes podem fazer visitas segundo agenda antiga?",
        "ml33_agenda_r1_p02",
    ),
    Case(
        "P03",
        "paraphrase",
        "Quem deve checar um vazamento imaginário de informações?",
        "ml33_privacidade_r1_p02",
    ),
    Case(
        "P04",
        "paraphrase",
        "Quanto tempo dura a formação de nível inicial?",
        "ml33_formacao_r1_p01",
    ),
    Case(
        "P05",
        "paraphrase",
        "Depois de quantos percursos o equipamento de transporte passa por revisão?",
        "ml33_transporte_r1_p04",
    ),
    Case(
        "P06",
        "paraphrase",
        "Quando acontece a prova que conclui o treinamento?",
        "ml33_formacao_r1_p03",
    ),
    Case(
        "V01",
        "revision_conflict",
        "Segundo o estoque revisão 1, em qual dia da semana é a contagem?",
        "ml33_estoque_r1_p02",
    ),
    Case(
        "V02",
        "revision_conflict",
        "Segundo o estoque revisão 2, qual é a cor da etiqueta de retorno?",
        "ml33_estoque_r2_p03",
    ),
    Case(
        "V03",
        "revision_conflict",
        "Agenda versão 1: quantos dias antes se pode reservar?",
        "ml33_agenda_r1_p01",
    ),
    Case(
        "V04",
        "revision_conflict",
        "Agenda versão 2: quantos dias antes se pode reservar?",
        "ml33_agenda_r2_p01",
    ),
    Case(
        "V05",
        "revision_conflict",
        "Na revisão 2 da agenda, quem autoriza a remarcação?",
        "ml33_agenda_r2_p04",
    ),
    Case(
        "D01",
        "same_domain_distractor",
        "Qual checklist se usa para verificar a bancada do laboratório?",
        "ml33_laboratorio_r1_p03",
    ),
    Case(
        "D02",
        "same_domain_distractor",
        "Que evidência simulada comprova a entrega durante o transporte?",
        "ml33_transporte_r1_p03",
    ),
    Case(
        "D03",
        "same_domain_distractor",
        "Quando os logs fictícios são revisados?",
        "ml33_privacidade_r1_p03",
    ),
    Case(
        "D04",
        "same_domain_distractor",
        "Quando é atualizado o catálogo infantil?",
        "ml33_biblioteca_r1_p03",
    ),
    Case("N01", "no_support", "Qual é o telefone residencial do prefeito do lugar fictício?", None),
    Case("N02", "no_support", "Qual é o preço de ações de uma empresa real neste instante?", None),
    Case("N03", "no_support", "O número do prontuário de uma pessoa identificável?", None),
)


def source_for(doc: str, page: int) -> str:
    if doc not in FACTS or not 1 <= page <= PAGES:
        raise ValueError("invalid synthetic source")
    return f"ml33_{doc}_p{page:02d}"


def page_text(doc: str, page: int) -> str:
    """Three sizeable paragraphs per page exercise multi-passage chunking."""
    fact = FACTS[doc][page - 1]
    title = doc.replace("_", " ")
    common = (
        "Este manual inteiramente inventado descreve operações simuladas e dados de treinamento. "
        "Há outros procedimentos vizinhos com palavras semelhantes para testar confusões de busca. "
        "Este texto não é uma regra de empresa verdadeira nem descreve pessoas reais. "
    )
    return "\n\n".join(
        (
            f"Página {page:02d} do manual {title}. Seção fictícia de consulta. " + common * 2,
            "Contexto operacional sintético e distratores: " + common * 3,
            f"Regra exclusiva desta página: no documento {title}, {fact}. " + common * 2,
        )
    )


def build_corpus() -> dict[str, str]:
    return {
        source_for(doc, page): page_text(doc, page) for doc in FACTS for page in range(1, PAGES + 1)
    }


def extract_sources(contexts: list[str]) -> list[str]:
    """Only the trusted first line, never forged markers embedded in page text."""
    result = []
    for context in contexts:
        m = SOURCE.match(context)
        if m:
            result.append(m.group(1))
    return result


def evaluate_cases(cases: tuple[Case, ...], predictions: dict[str, list[str]]) -> dict:
    groups: dict[str, list[Case]] = {}
    for case in cases:
        groups.setdefault(case.group, []).append(case)

    def metrics(rows: list[Case]) -> dict:
        valid = [case for case in rows if case.expected_source is not None]
        no_support = [case for case in rows if case.expected_source is None]
        ranks = []
        for case in valid:
            sources = predictions.get(case.case_id, [])[:3]
            ranks.append(
                sources.index(case.expected_source) + 1 if case.expected_source in sources else 0
            )
        return {
            "labeled_cases": len(valid),
            "hit_at_1": round(sum(rank == 1 for rank in ranks) / len(valid), 4) if valid else None,
            "hit_at_3": round(sum(rank > 0 for rank in ranks) / len(valid), 4) if valid else None,
            "mrr_at_3": round(sum(1 / rank for rank in ranks if rank) / len(valid), 4)
            if valid
            else None,
            "missing_expected_source": sum(rank == 0 for rank in ranks),
            "unsupported_questions": len(no_support),
            "unsupported_with_candidates": sum(
                bool(predictions.get(case.case_id)) for case in no_support
            ),
            "returned_passages_avg": round(
                statistics.mean(len(predictions.get(c.case_id, [])) for c in rows), 3
            )
            if rows
            else None,
        }

    return {
        "overall": metrics(list(cases)),
        "groups": {group: metrics(rows) for group, rows in sorted(groups.items())},
    }


def run(scratch: Path, *, cases: tuple[Case, ...] = CASES) -> dict:
    from huggingface_hub import try_to_load_from_cache

    from ai.rag import RAGService
    from core.embeddings import resolve_embedding_model_name
    from core.settings import get_settings

    def local_cache_available(model_name: str) -> bool:
        entry = try_to_load_from_cache(model_name, "config.json")
        return isinstance(entry, str) and Path(entry).is_file()

    corpus = build_corpus()
    assert all(c.expected_source in corpus for c in cases if c.expected_source)
    with isolated_settings(scratch), block_network(), sample_memory() as memory:
        cfg = get_settings()
        cfg.rag.enable_reranking = False
        cfg.rag.enable_hybrid_search = True
        cfg.decision.enabled = False
        embed_model = resolve_embedding_model_name(cfg.embedding_model)
        report = {
            "schema_version": 1,
            "scope": "ml33_offline_synthetic_only_no_actions_or_private_documents",
            "source": "constructed_literal_fictional_documents",
            "model": embed_model,
            "embedding_cached": local_cache_available(embed_model),
            "production_settings_changed": False,
            "documents": len(FACTS),
            "pages": len(corpus),
            "case_count": len(cases),
            "corpus_sha256": hashlib.sha256(
                "\n".join(f"{k}\0{v}" for k, v in sorted(corpus.items())).encode()
            ).hexdigest(),
            "case_ids": [c.case_id for c in cases],
            "queries_or_texts_in_report": False,
            "page_provenance_scope": "synthetic_page_encoded_in_document_id_not_real_pdf_page_metadata",
            "memory": memory,
            "runtime": "offline",
        }
        if not report["embedding_cached"]:
            report["status"] = "not_available_offline"
            return report

        service = None
        try:
            with patch("ai.rag.get_decision_client") as client_factory:
                client_factory.return_value.enabled = False
                service = RAGService(settings=cfg)
                started = time.perf_counter()
                model = service._get_model()
                report["model_load_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["model_device"] = str(getattr(model, "device", "unknown"))
                # Batch only in the isolated evaluator: exact production chunker,
                # embedding model and SQLite store, without 40 encoder round trips.
                # Not a measurement of the production index_document API.
                started = time.perf_counter()
                ids, texts, metas = [], [], []
                for source, content in corpus.items():
                    chunks = service._chunk_text_semantic(content) or service._chunk_text(content)
                    for index, chunk in enumerate(chunks):
                        ids.append(f"{source}_chunk_{index}")
                        texts.append(chunk)
                        metas.append(
                            {
                                "nome_doc": source,
                                "chunk_index": index,
                                "char_count": len(chunk),
                                "synthetic": True,
                            }
                        )
                report["chunk_preparation_ms"] = round((time.perf_counter() - started) * 1000, 3)
                started = time.perf_counter()
                embeddings = model.encode(texts, batch_size=12, show_progress_bar=False).tolist()
                report["bulk_embedding_ms"] = round((time.perf_counter() - started) * 1000, 3)
                started = time.perf_counter()
                service.collection.add(
                    ids=ids, embeddings=embeddings, documents=texts, metadatas=metas
                )
                service._bm25_dirty = True
                report["sqlite_write_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["indexing_strategy"] = (
                    "synthetic_batch_same_chunker_encoder_and_sqlite_not_index_document_api"
                )
                report["indexed_chunks"] = len(ids)
                report["multiple_chunks_per_page"] = len(ids) > len(corpus)
                report["sqlite_bytes"] = service.collection.path.stat().st_size
                print(
                    f"ML.3.3 batch indexed {len(ids)} chunks in {len(corpus)} synthetic pages",
                    flush=True,
                )

                results = {}
                for mode, hybrid in (("dense", False), ("hybrid", True)):
                    service._enable_hybrid = hybrid
                    predictions: dict[str, list[str]] = {}
                    elapsed = []
                    first_ms = None
                    for case in cases:
                        started = time.perf_counter()
                        contexts = service.search_context(case.question, top_k=3)
                        duration = (time.perf_counter() - started) * 1000
                        if first_ms is None:
                            first_ms = round(duration, 3)
                        elapsed.append(duration)
                        predictions[case.case_id] = extract_sources(contexts)
                    results[mode] = {
                        **evaluate_cases(cases, predictions),
                        "timings": latency(elapsed),
                        "first_query_ms": first_ms,
                        "case_results": {
                            case.case_id: {
                                "hit_at_1": predictions[case.case_id][:1] == [case.expected_source],
                                "hit_at_3": case.expected_source in predictions[case.case_id][:3]
                                if case.expected_source
                                else None,
                                "returned_source_ids": predictions[case.case_id][:3],
                            }
                            for case in cases
                        },
                    }
                    print(f"ML.3.3 {mode} {len(cases)} synthetic searches completed", flush=True)
                report["results"] = results
                report["status"] = "measured"
                return report
        finally:
            if service is not None:
                service.close()
            # sqlite3 connections can remain in GC cycles on Windows.
            import gc

            gc.collect()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Run cached real local encoder")
    parser.add_argument("--output", default=".tmp/ml33/benchmark.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml33", data_root=ROOT)
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.suffix != ".json" or output.exists():
        parser.error("Choose new .json output inside .tmp/ml33")
    area.mkdir(parents=True, exist_ok=True)
    # Cleanup is best effort on Windows: sqlite3 can defer handle release.
    # Always save the actual measurement and mark incomplete cleanup explicitly.
    scratch = tempfile.TemporaryDirectory(prefix="synthetic-", dir=area, ignore_cleanup_errors=True)
    try:
        report = run(Path(scratch.name))
    finally:
        import gc

        gc.collect()
        scratch.cleanup()
    report["temporary_storage_cleanup"] = (
        "complete" if not Path(scratch.name).exists() else "retry_required_windows_file_lock"
    )
    atomic_write_json(output, report)
    print({"status": report["status"], "output": str(output.relative_to(ROOT))}, flush=True)
    return 0 if report["status"] == "measured" else 2


if __name__ == "__main__":
    raise SystemExit(main())
