"""Serviço RAG híbrido com busca vetorial, BM25 e reordenação cross-encoder.

Faz:
- Fatiamento semântico (respeita a estrutura do documento)
- Busca vetorial densa no banco vetorial local SQLite
- Busca por palavras com BM25 via rank-bm25
- Nota híbrida: mistura ajustável de BM25 + denso
- Reordenação cross-encoder com CrossEncoder do sentence-transformers
- Proteção com circuit breaker
- Seguro para threads com RLock
"""

import hashlib
import os
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi  # type: ignore[import-not-found,import-untyped]
from sentence_transformers import CrossEncoder

from core.circuit_breaker import get_circuit_breaker
from core.decisions import DecisionClient, evaluate_rag_chunk, get_decision_client
from core.embeddings import create_sentence_transformer
from core.module_tool_access import protect_service, protect_source, require_sources
from core.operation_control import (
    OperationCancelled,
    OperationTimeoutError,
    cancellable_lock,
    check_control,
)
from core.rag_catalog import (
    document_summaries as read_document_summaries,
)
from core.rag_catalog import (
    trusted_rag_chunk,
)
from core.rag_isolation import (
    rag_db_path,
    rag_owner_id,
    trusted_chunk_metadata,
)
from core.rag_source_provenance import SourceLedger, SourceReceipt, sha256
from core.settings import get_settings
from core.turn_metrics import current_metrics, phase
from core.vector_store import LocalVectorCollection

logger: Any = None
try:
    from core.logging_config import get_logger

    logger = get_logger(__name__)
except Exception:
    import logging

    logger = logging.getLogger(__name__)

# Circuit breaker da busca RAG (vetores locais + embeddings)
_rag_search_cb = get_circuit_breaker("rag:search", failure_threshold=5, recovery_timeout=60)
_rag_index_cb = get_circuit_breaker("rag:index", failure_threshold=3, recovery_timeout=120)


def _tokenize_for_bm25(text: str) -> list[str]:
    """Tokenizador simples para BM25: minúsculas e espaços."""
    return text.lower().split()


_COMPOUND_QUERY_RE = re.compile(
    r"\s+e\s+(?=(?:(?:em|de|para|por)\s+"
    r"(?:que|qual|quais|quanto|quantos|quanta|quantas)|"
    r"qual|quais|quando|onde|como|quem|quanto|quantos|quanta|quantas|"
    r"o que|por que|porque)\b)",
    re.IGNORECASE,
)


def split_compound_query(query: str) -> list[str]:
    """Separa perguntas com duas ou mais demandas interrogativas explícitas."""
    text = (query or "").strip()
    if not text:
        return []
    parts = [part.strip(" \t,;") for part in _COMPOUND_QUERY_RE.split(text)]
    if len(parts) < 2 or any(len(part.split()) < 2 for part in parts):
        return [text]
    return [part for part in parts if part]


@protect_service("knowledge")
class RAGService:
    """RAG híbrido seguro para threads, com vetores locais, BM25 e reranking."""

    CHUNK_SIZE = 600
    CHUNK_OVERLAP = 80
    TOP_K = 5
    FINAL_TOP_K = 3
    DISTANCE_THRESHOLD = 1.5

    def __init__(self, settings: Any | None = None):
        self.settings = settings or get_settings()
        self._model: Any | None = None
        self._cross_encoder: CrossEncoder | None = None
        self._client: LocalVectorCollection | None = None
        self._collection: LocalVectorCollection | None = None
        self._active_rag_owner: str | None = None
        self._lock = threading.RLock()
        self._legacy_rebuild_checked = False
        self._experimental_cache: Any | None = None
        self._experimental_cache_fallbacks = 0
        self._experimental_cache_successes = 0

        # Estado do BM25
        self._bm25: BM25Okapi | None = None
        self._bm25_corpus_tokens: list[list[str]] = []
        self._bm25_doc_ids: list[str] = []
        self._bm25_documents_by_id: dict[str, str] = {}
        self._bm25_metadata_by_id: dict[str, dict[str, Any]] = {}
        self._bm25_dirty = False  # Marca para reconstruir depois

        rag_settings = getattr(self.settings, "rag", self.settings)
        self.CHUNK_SIZE = getattr(rag_settings, "chunk_size", self.CHUNK_SIZE)
        self.CHUNK_OVERLAP = getattr(rag_settings, "chunk_overlap", self.CHUNK_OVERLAP)
        self.TOP_K = getattr(rag_settings, "top_k", self.TOP_K)
        self.FINAL_TOP_K = getattr(rag_settings, "final_top_k", self.FINAL_TOP_K)
        self.DISTANCE_THRESHOLD = getattr(
            rag_settings,
            "distance_threshold",
            self.DISTANCE_THRESHOLD,
        )
        self._bm25_weight = getattr(rag_settings, "bm25_weight", 0.3)
        self._dense_weight = getattr(rag_settings, "dense_weight", 0.7)
        self._enable_hybrid = getattr(rag_settings, "enable_hybrid_search", True)
        self._enable_reranking = getattr(rag_settings, "enable_reranking", True)
        self._reranker_model_name = getattr(
            rag_settings,
            "reranker_model",
            "cross-encoder/ms-marco-MiniLM-L-6-v2",
        )
        self._rerank_top_k = getattr(rag_settings, "rerank_top_k", 10)
        self._experimental_cache_flag = bool(
            getattr(rag_settings, "experimental_exact_cache", False)
        )
        self._experimental_cache_budget_mb = int(
            getattr(rag_settings, "experimental_cache_budget_mb", 256)
        )
        self._experimental_cache_max_accounts = int(
            getattr(rag_settings, "experimental_cache_max_accounts", 2)
        )

        # Normaliza os pesos
        total_w = self._bm25_weight + self._dense_weight
        if total_w > 0:
            self._bm25_weight /= total_w
            self._dense_weight /= total_w

        self._init_collection()

    def _get_model(self) -> Any:
        if self._model is None:
            self._model = create_sentence_transformer(self.settings.embedding_model)
        return self._model

    def _get_cross_encoder(self) -> CrossEncoder | None:
        if self._cross_encoder is None:
            logger.info("lazy_loading_cross_encoder model=%s", self._reranker_model_name)
            try:
                self._cross_encoder = CrossEncoder(
                    self._reranker_model_name,
                    local_files_only=True,
                )
            except Exception as exc:
                logger.warning(
                    "reranker_unavailable_using_hybrid_order model=%s error=%s",
                    self._reranker_model_name,
                    exc,
                )
                self._enable_reranking = False
                return None
        return self._cross_encoder

    def _init_collection(self) -> None:
        """Bind the shared service to the current trusted principal's private DB."""
        with self._lock:
            owner = rag_owner_id()
            if self._client is None or self._active_rag_owner != owner:
                data_dir = getattr(self.settings, "data_dir", self.settings.base_dir)
                self._client = LocalVectorCollection(rag_db_path(data_dir, owner))
                self._collection = self._client
                self._active_rag_owner = owner
                # A BM25 index is never reusable between accounts.
                self._bm25 = None
                self._bm25_corpus_tokens = []
                self._bm25_doc_ids = []
                self._bm25_documents_by_id = {}
                self._bm25_metadata_by_id = {}
                self._bm25_dirty = True

    def warmup(self) -> None:
        """Paga antes os custos do primeiro uso (índice, modelos) em segundo plano.

        No começo tudo isso rodava na primeira pergunta, e a primeira
        resposta demorava minutos. Rodar uma vez na abertura tira
        esse custo da primeira conversa.
        """
        try:
            with self._lock:
                self._rebuild_managed_documents_once()
                if self.collection.count() > 0:
                    self._ensure_bm25_ready()
                    self._get_model()
                    if self._enable_reranking:
                        self._get_cross_encoder()
            logger.info("rag_warmup_completed")
        except Exception as exc:
            logger.warning("rag_warmup_failed error=%s", exc)

    @property
    def collection(self) -> LocalVectorCollection:
        self._init_collection()
        assert self._collection is not None
        return self._collection

    def _trusted_rag_chunk(
        self,
        owner: str,
        chunk_id: str,
        text: str,
        meta: dict,
        *,
        ledger: SourceLedger | None = None,
    ) -> bool:
        """Require current managed-source ledger proof, or old unverified RAG rules."""
        return trusted_rag_chunk(self.settings, owner, chunk_id, text, meta, ledger=ledger)

    def _ensure_bm25_ready(self) -> None:
        """Reconstrói o índice BM25 só quando está marcado como sujo."""
        self._init_collection()  # Switch owner even if a previous cache is warm.
        if not self._bm25_dirty and self._bm25 is not None:
            return
        try:
            all_data = self.collection.get()
            if not all_data["ids"]:
                self._bm25 = None
                self._bm25_corpus_tokens = []
                self._bm25_doc_ids = []
                self._bm25_documents_by_id = {}
                self._bm25_metadata_by_id = {}
                self._bm25_dirty = False
                return

            owner = rag_owner_id()
            raw = zip(
                all_data["ids"],
                all_data["documents"],
                all_data.get("metadatas") or [{} for _ in all_data["ids"]],
                strict=True,
            )
            authorized = [
                (item_id, document, meta)
                for item_id, document, meta in raw
                if self._trusted_rag_chunk(owner, item_id, document, meta)
            ]
            self._bm25_doc_ids = [entry[0] for entry in authorized]
            documents = [entry[1] for entry in authorized]
            metadatas = [entry[2] for entry in authorized]
            self._bm25_corpus_tokens = [_tokenize_for_bm25(doc) for doc in documents]
            if not self._bm25_doc_ids:
                # All rows may have been revoked/tampered; BM25Okapi([])
                # raises ZeroDivisionError. Fail closed without ranking.
                self._bm25 = None
                self._bm25_documents_by_id = {}
                self._bm25_metadata_by_id = {}
                self._bm25_dirty = False
                return
            self._bm25_documents_by_id = dict(zip(self._bm25_doc_ids, documents, strict=False))
            self._bm25_metadata_by_id = dict(zip(self._bm25_doc_ids, metadatas, strict=False))
            self._bm25 = BM25Okapi(self._bm25_corpus_tokens)
            self._bm25_dirty = False
            logger.info("bm25_index_rebuilt doc_count=%s", len(self._bm25_doc_ids))
        except Exception as e:
            logger.warning("bm25_rebuild_failed error=%s", e)
            self._bm25 = None

    def _rebuild_managed_documents_once(self) -> None:
        """Legacy global files have no reliable owner: NEVER assign them to accounts."""
        if rag_owner_id() != "local":
            return
        if self._legacy_rebuild_checked or self.collection.count() > 0:
            return
        self._legacy_rebuild_checked = True
        try:
            from core.business_records import BusinessRecordService
            from core.modules import MODULE_KNOWLEDGE
            from processors import processar_arquivo

            records = BusinessRecordService(settings=self.settings).list_by_module(MODULE_KNOWLEDGE)
            storage_dir = Path(self.settings.data_dir) / "documents" / "files"
            for record in records:
                stored_name = record.fields.get("arquivo_local", "")
                original_name = record.fields.get("nome_arquivo", record.title)
                source_path = (storage_dir / stored_name).resolve()
                if not stored_name or source_path.parent != storage_dir.resolve():
                    continue
                if not source_path.is_file():
                    continue
                text = str(processar_arquivo(str(source_path), base_dir=source_path.parent)).strip()
                if len(text) < 10 or text.lower().startswith(("erro", "formato '")):
                    continue
                self.index_document(
                    text,
                    original_name,
                    {
                        "record_id": record.id,
                        "category": record.fields.get("categoria", ""),
                        "document_type": record.fields.get("tipo", "Outro"),
                        "origin": record.fields.get("origem", ""),
                    },
                )
            if records:
                logger.info("local_vector_index_rebuilt document_count=%s", len(records))
        except Exception as exc:
            logger.warning("local_vector_index_rebuild_failed error=%s", exc)

    def _chunk_text_semantic(self, text: str) -> list[str]:
        """Fatiamento semântico que respeita a estrutura do documento.

        Passos:
        1. Quebra nas grandes divisões de seção (\\n\\n, títulos)
        2. Dentro da seção, quebra por frases
        3. Junta frases curtas em trechos do tamanho alvo
        4. Soma sobreposição para manter o contexto
        """
        if not text or not text.strip():
            return []

        # Step 1: Split by major section breaks
        sections = re.split(r"\n{2,}", text)

        # Step 2: Further split long sections by sentences
        chunks = []
        for section in sections:
            section = section.strip()
            if not section:
                continue

            # If section is small enough, keep as-is
            if len(section) <= self.CHUNK_SIZE * 1.5:
                chunks.append(section)
                continue

            # Split by sentences (Portuguese/English)
            sentences = re.split(r"(?<=[.!?])\s+", section)

            # Step 3: Merge sentences into chunks
            current_chunk: list[str] = []
            current_size = 0

            for sentence in sentences:
                sentence_size = len(sentence)

                if current_size + sentence_size > self.CHUNK_SIZE and current_chunk:
                    # Emit current chunk
                    chunks.append(" ".join(current_chunk))
                    # Keep last sentence for overlap
                    if len(current_chunk) > 1:
                        current_chunk = [current_chunk[-1]]
                        current_size = len(current_chunk[0])
                    else:
                        current_chunk = []
                        current_size = 0

                current_chunk.append(sentence)
                current_size += sentence_size

            # Emit final chunk
            if current_chunk:
                chunks.append(" ".join(current_chunk))

        # Step 4: Add overlap between chunks
        if len(chunks) <= 1:
            return chunks

        overlapped = [chunks[0]]
        for i in range(1, len(chunks)):
            # Add last part of previous chunk as context
            prev_words = chunks[i - 1].split()[-20:]  # Last 20 words
            if prev_words:
                overlap_text = " ".join(prev_words) + " " + chunks[i]
                # Respect size limit
                if len(overlap_text) > self.CHUNK_SIZE * 1.5:
                    overlap_text = chunks[i]
                overlapped.append(overlap_text)
            else:
                overlapped.append(chunks[i])

        return overlapped

    def _chunk_text(
        self, text: str, size: int | None = None, overlap: int | None = None
    ) -> list[str]:
        """Legacy character-based chunking (fallback)."""
        size = size or self.CHUNK_SIZE
        overlap = overlap or self.CHUNK_OVERLAP
        chunks = []
        start = 0
        while start < len(text):
            end = start + size
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk.strip())
            start = end - overlap
        return chunks

    def _experimental_dense_results(
        self, embeddings: list[list[float]], n_results: int
    ) -> dict[str, list[list[Any]]] | None:
        """Optional research cache; always revalidate IDs through the RAG gate.

        Permission/provenance failures are NEVER treated as performance fallback.
        The legacy exact path remains the default and the emergency fallback.
        """
        from core.rag_revocation_authority import ENV_ROOT

        if not self._experimental_cache_flag or rag_owner_id() == "local" or n_results > 30:
            return None
        if not os.environ.get(ENV_ROOT):
            logger.warning("rag_experimental_cache_requires_external_revocation_authority")
            return None
        try:
            from core.rag_experimental_cache import MultiTenantCache

            if self._experimental_cache is None:
                self._experimental_cache = MultiTenantCache(
                    self.settings.data_dir,
                    budget_bytes=self._experimental_cache_budget_mb * 1024 * 1024,
                    max_accounts=self._experimental_cache_max_accounts,
                )
            cached = self._experimental_cache.query(
                np.asarray(embeddings[0], dtype=np.float32),
                top_k=min(n_results, 30),
            )
            current = self.collection.get_by_ids(cached["ids"])
            safe = []
            for item_id, saved_text, distance in zip(
                cached["ids"], cached["documents"], cached["distances"], strict=True
            ):
                actual = current.get(item_id)
                if actual is None or actual[0] != saved_text:
                    continue
                doc, metadata = actual
                if self._trusted_rag_chunk(rag_owner_id(), item_id, doc, metadata):
                    safe.append((item_id, doc, distance, metadata))
            self._experimental_cache_successes += 1
            return {
                "ids": [[x[0] for x in safe]],
                "documents": [[x[1] for x in safe]],
                "distances": [[x[2] for x in safe]],
                "metadatas": [[x[3] for x in safe]],
            }
        except (PermissionError, OperationTimeoutError):
            raise
        except Exception as exc:
            # Cache can fail due to memory pressure, outdated snapshots or
            # missing optional infrastructure. This is NOT authorization.
            self._experimental_cache_fallbacks += 1
            logger.warning("rag_experimental_cache_failed_using_exact_path error=%s", exc)
            if self._experimental_cache is not None:
                self._experimental_cache.close()
                self._experimental_cache = None
            return None

    def _exact_dense_results(self, query_embedding, fetch_size):
        owner = rag_owner_id()
        ledger = None

        def allowed(item_id, document, metadata):
            nonlocal ledger
            if metadata.get("provenance_mode") == "managed" and ledger is None:
                ledger = SourceLedger(self.settings.data_dir)
            return self._trusted_rag_chunk(owner, item_id, document, metadata, ledger=ledger)

        return self.collection.query(
            query_embeddings=query_embedding, n_results=fetch_size, candidate_filter=allowed
        )

    def _dense_search(
        self,
        query: str,
        n_results: int,
    ) -> tuple[list[str], list[str], list[float], list[dict[str, Any]]]:
        """Run dense search, merging explicit sub-questions without duplicates."""
        subqueries = split_compound_query(query)
        if len(subqueries) <= 1:
            return self._dense_search_single(query, n_results)
        owner = rag_owner_id()
        merged: dict[str, tuple[str, str, float, dict[str, Any]]] = {}
        for subquery in subqueries:
            if rag_owner_id() != owner:
                raise PermissionError("A identidade mudou durante a busca composta.")
            rows = self._dense_search_single(subquery, n_results)
            if rag_owner_id() != owner:
                raise PermissionError("A identidade mudou durante a busca composta.")
            for item_id, document, distance, metadata in zip(*rows, strict=True):
                current = merged.get(item_id)
                if current is None or distance < current[2]:
                    merged[item_id] = (item_id, document, distance, metadata)
        current_rows = self.collection.get_by_ids(list(merged)) if merged else {}
        ordered = [
            row
            for row in sorted(merged.values(), key=lambda item: item[2])
            if current_rows.get(row[0]) == (row[1], row[3])
            and self._trusted_rag_chunk(owner, row[0], row[1], row[3])
        ][:n_results]
        check_control()
        if rag_owner_id() != owner:
            raise PermissionError("A identidade mudou durante a busca composta.")
        return (
            [row[0] for row in ordered],
            [row[1] for row in ordered],
            [row[2] for row in ordered],
            [row[3] for row in ordered],
        )

    def _dense_search_single(
        self,
        query: str,
        n_results: int,
    ) -> tuple[list[str], list[str], list[float], list[dict[str, Any]]]:
        """Run one dense vector search against the local vector store.

        Returns (doc_ids, documents, distances).
        """
        check_control()
        if n_results <= 0:
            return [], [], [], []
        owner = rag_owner_id()
        fetch_size = min(n_results, self.collection.count())
        if fetch_size <= 0:
            return [], [], [], []
        with phase("rag_embedding"):
            model = self._get_model()
            query_embedding = model.encode([query], show_progress_bar=False).tolist()
        check_control()
        if rag_owner_id() != owner:
            raise PermissionError("A identidade mudou durante a busca.")
        results = self._experimental_dense_results(query_embedding, fetch_size)
        if results is None:
            results = self._exact_dense_results(query_embedding, fetch_size)
        doc_ids = results["ids"][0] if results["ids"] else []
        documents = results["documents"][0] if results["documents"] else []
        distances = results["distances"][0] if results["distances"] else []
        metadatas = results["metadatas"][0] if results.get("metadatas") else []
        current = self.collection.get_by_ids(doc_ids)
        visible = [
            (item_id, doc, dist, meta)
            for item_id, doc, dist, meta in zip(
                doc_ids, documents, distances, metadatas, strict=True
            )
            if item_id in current
            and current[item_id] == (doc, meta)
            and self._trusted_rag_chunk(owner, item_id, doc, meta)
        ]
        check_control()
        return (
            [row[0] for row in visible],
            [row[1] for row in visible],
            [row[2] for row in visible],
            [row[3] for row in visible],
        )

    def _bm25_search(self, query: str, n_results: int) -> tuple[list[str], list[float]]:
        """Run BM25 keyword search.

        Returns (doc_ids, bm25_scores).
        """
        self._ensure_bm25_ready()
        if self._bm25 is None or not self._bm25_doc_ids:
            return [], []

        query_tokens = _tokenize_for_bm25(query)
        scores = self._bm25.get_scores(query_tokens)

        # Get top-n indices sorted by score descending
        top_indices = np.argsort(scores)[::-1][:n_results]

        result_ids = []
        result_scores = []
        for idx in top_indices:
            score = float(scores[idx])
            if score <= 0:
                continue
            result_ids.append(self._bm25_doc_ids[idx])
            result_scores.append(score)

        return result_ids, result_scores

    def _normalize_scores(self, scores: list[float]) -> list[float]:
        """Min-max normalize scores to [0, 1]."""
        if not scores:
            return []
        min_s = min(scores)
        max_s = max(scores)
        if max_s - min_s < 1e-9:
            return [1.0] * len(scores)
        return [(s - min_s) / (max_s - min_s) for s in scores]

    def _hybrid_search(self, query: str, n_results: int) -> list[dict[str, Any]]:
        """Combine dense + BM25 search with weighted scoring.

        Returns a list of dicts with keys: id, document, score, dense_dist, bm25_score.
        """
        # Fetch extra candidates for better fusion
        fetch_k = max(n_results * 3, 15)

        # --- Dense search ---
        dense_ids, dense_docs, dense_dists, dense_metas = self._dense_search(query, fetch_k)
        # Convert cosine distance to similarity: sim = 1 - dist
        dense_sims = [1.0 - d for d in dense_dists]

        # --- BM25 search ---
        bm25_ids, bm25_raw_scores = self._bm25_search(query, fetch_k)

        # Build combined score map
        all_ids = set(dense_ids) | set(bm25_ids)
        combined: dict[str, dict[str, Any]] = {}
        for doc_id in all_ids:
            combined[doc_id] = {
                "id": doc_id,
                "document": None,
                "metadata": self._bm25_metadata_by_id.get(doc_id, {}),
                "dense_score": 0.0,
                "bm25_score": 0.0,
                "dense_dist": None,
            }

        # Fill dense scores (normalize)
        if dense_sims:
            norm_dense = self._normalize_scores(dense_sims)
            for doc_id, sim, dist, doc, meta in zip(
                dense_ids,
                norm_dense,
                dense_dists,
                dense_docs,
                dense_metas,
                strict=False,
            ):
                if doc_id in combined:
                    combined[doc_id]["dense_score"] = sim
                    combined[doc_id]["dense_dist"] = dist
                    combined[doc_id]["document"] = doc
                    combined[doc_id]["metadata"] = meta or {}

        # Fill BM25 scores (normalize)
        if bm25_raw_scores:
            norm_bm25 = self._normalize_scores(bm25_raw_scores)
            for doc_id, score in zip(bm25_ids, norm_bm25, strict=False):
                if doc_id in combined:
                    combined[doc_id]["bm25_score"] = score

        # If BM25 has no results, fall back to dense only
        if not bm25_ids:
            for item in combined.values():
                item["score"] = item["dense_score"]
        elif not dense_ids:
            # If dense has no results, fall back to BM25 only
            for item in combined.values():
                item["score"] = item["bm25_score"]
                item["document"] = self._bm25_documents_by_id.get(item["id"])
        else:
            dense_weight = self._dense_weight
            bm25_weight = self._bm25_weight
            # Weighted combination
            for item in combined.values():
                if item["document"] is None:
                    item["document"] = self._bm25_documents_by_id.get(item["id"])
                item["score"] = (
                    bm25_weight * item["bm25_score"] + dense_weight * item["dense_score"]
                )

        # Sort by combined score descending, take top-n
        ranked = sorted(combined.values(), key=lambda x: x["score"], reverse=True)
        return ranked[:n_results]

    def _rerank(
        self, query: str, candidates: list[dict[str, Any]], top_k: int
    ) -> list[dict[str, Any]]:
        """Re-rank candidates using a cross-encoder model."""
        if not candidates:
            return []

        check_control()
        ce = self._get_cross_encoder()
        check_control()
        if ce is None:
            return candidates[:top_k]
        pairs = [(query, c["document"]) for c in candidates if c["document"]]
        if not pairs:
            return candidates[:top_k]

        with phase("rag_rerank"):
            ce_scores = ce.predict(pairs, show_progress_bar=False)  # type: ignore[arg-type]
        check_control()

        for candidate, ce_score in zip(candidates, ce_scores, strict=False):
            candidate["rerank_score"] = float(ce_score)

        candidates.sort(key=lambda x: x.get("rerank_score", float("-inf")), reverse=True)
        return candidates[:top_k]

    def _rag_relevance_gate(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        client: DecisionClient,
    ) -> list[dict[str, Any]]:
        """Score chunks with the decision layer; prune only when it is safe to.

        The default posture is "keep". Relevant text is never dropped because a
        0.5B model was unsure: pruning additionally requires
        ``decision.rag_prune_enabled`` and a finished calibration (see
        :func:`core.decisions.evaluate_rag_chunk`).

        Only *removes* context (never adds), capped at the settings' max to
        bound latency since each chunk costs one /v1/systemone request.
        """
        decision_settings = getattr(self.settings, "decision", None)
        if not decision_settings or not decision_settings.enabled:
            return candidates

        max_scored = max(1, int(decision_settings.rag_max_gated_chunks))
        scored = 0
        kept: list[dict[str, Any]] = []
        pruned = 0
        for candidate in candidates:
            document = candidate.get("document")
            if document and scored < max_scored:
                scored += 1
                verdict = evaluate_rag_chunk(client, decision_settings, query=query, chunk=document)
                if verdict.keep:
                    kept.append(candidate)
                else:
                    pruned += 1
                    logger.info("rag gate removeu trecho: %s", verdict.reason)
            else:
                kept.append(candidate)
        if scored:
            logger.info("rag gate: %d trechos avaliados, %d removidos", scored, pruned)
        return kept

    def index_document(
        self,
        text: str,
        doc_name: str,
        metadata: dict[str, Any] | None = None,
        *,
        _source_receipt: SourceReceipt | None = None,
        _before_commit: Callable[[], None] | None = None,
        _atomic_managed_commit: bool = False,
    ) -> int:
        if not _rag_index_cb.allow_request():
            logger.warning("rag_index_cb_open doc_name=%s", doc_name)
            return 0

        with cancellable_lock(self._lock):
            owner = rag_owner_id()
            # Verified PDF page text comes from original file bytes, not a
            # fabricated page number passed through a tool/metadata field.
            ledger = SourceLedger(self.settings.data_dir) if _source_receipt else None
            if (
                ledger
                and _source_receipt is not None
                and (
                    _source_receipt.owner_id != owner or not ledger.validate_source(_source_receipt)
                )
            ):
                raise PermissionError("Arquivo de origem revogado, modificado ou não autorizado.")
            pages = (
                ledger.verified_pdf_pages(_source_receipt)
                if ledger and _source_receipt is not None
                else []
            )
            chunk_rows: list[tuple[str, int | None, str | None]] = []
            if pages:
                for page_no, page_text in pages:
                    source_page_digest = sha256(page_text.encode("utf-8"))
                    page_chunks = self._chunk_text_semantic(page_text) or self._chunk_text(
                        page_text
                    )
                    chunk_rows.extend((part, page_no, source_page_digest) for part in page_chunks)
            else:
                chunks_fallback = self._chunk_text_semantic(text) or self._chunk_text(text)
                chunk_rows = [(part, None, None) for part in chunks_fallback]
            chunks = [part for part, _page, _digest in chunk_rows]
            if not chunks:
                return 0
            try:
                model = self._get_model()
                from core.embeddings import encode_static_descriptions

                with phase("rag_embedding"):
                    embeddings = np.asarray(encode_static_descriptions(model, chunks)).tolist()
                # Account DB separation is primary; stable scoped IDs also avoid
                # accidental collision inside a shared index during migration.
                if owner == "local":
                    ids = [f"{doc_name}_chunk_{i}" for i in range(len(chunks))]
                else:
                    prefix = hashlib.sha256((owner + "\0" + doc_name).encode("utf-8")).hexdigest()
                    ids = [f"account_{prefix}_chunk_{i}" for i in range(len(chunks))]
                metadatas = []
                for i, (chunk, page, page_digest) in enumerate(chunk_rows):
                    meta = trusted_chunk_metadata(
                        owner=owner,
                        doc_name=doc_name,
                        text=text,
                        chunk=chunk,
                        chunk_index=i,
                        untrusted_metadata=metadata,
                    )
                    if _source_receipt is not None:
                        meta.update(
                            {
                                "provenance_mode": "managed",
                                "source_record_id": _source_receipt.record_id,
                                "source_file_sha256": _source_receipt.sha256,
                                "source_revision": _source_receipt.revision,
                                "stored_filename": _source_receipt.stored_filename,
                                "source_file_verified": True,
                                "source_page": page,
                                "page_text_sha256": page_digest,
                                "page_verified": page is not None,
                            }
                        )
                    metadatas.append(meta)
                # Preserve the previous index if embedding or metadata validation
                # fails. Upsert replacements first, remove obsolete IDs afterward.
                from core.resource_access import require_module

                require_module("knowledge", "write")
                require_sources("knowledge")
                if rag_owner_id() != owner:
                    raise PermissionError("A conta mudou durante a indexação RAG.")
                prior_chunks = self.collection.get(where={"nome_doc": doc_name})
                if _source_receipt is None and any(
                    meta.get("provenance_mode") == "managed"
                    for meta in prior_chunks.get("metadatas", [])
                ):
                    raise PermissionError(
                        "Uma fonte gerenciada não pode ser substituída por texto sem origem."
                    )
                old_ids = set(prior_chunks["ids"])
                check_control()
                if _before_commit is not None:
                    _before_commit()
                if _atomic_managed_commit:
                    if ledger is None or _source_receipt is None:
                        raise ValueError("Atomic managed commit requires a verified source")
                    self.collection.replace_managed_document_atomic(
                        ids=ids,
                        embeddings=embeddings,
                        documents=chunks,
                        metadatas=metadatas,
                        receipt=_source_receipt,
                        ledger=ledger,
                        document_name=doc_name,
                        pages=[(page, digest) for _chunk, page, digest in chunk_rows],
                    )
                else:
                    self.collection.add(
                        ids=ids,
                        embeddings=embeddings,
                        documents=chunks,
                        metadatas=metadatas,
                    )
                    stale = sorted(old_ids - set(ids))
                    if ledger and _source_receipt:
                        ledger.register_passages(
                            _source_receipt,
                            [
                                (id_, chunk, page, digest)
                                for id_, (chunk, page, digest) in zip(ids, chunk_rows, strict=True)
                            ],
                        )
                    if stale:
                        self.collection.delete(ids=stale)
                _rag_index_cb.record_success()
                self._bm25_dirty = True
                logger.info("document_indexed doc_name=%s chunks=%s", doc_name, len(chunks))
                return len(chunks)
            except (OperationCancelled, OperationTimeoutError):
                raise
            except Exception:
                _rag_index_cb.record_failure()
                raise

    def _fresh_authorized_candidates(
        self, candidates: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Discard stale, revoked, tampered or out-of-scope chunks before use."""
        owner = rag_owner_id()
        if owner != self._active_rag_owner:
            # A principal switch must never reuse the other account's candidates.
            return []
        current = self.collection.get_by_ids([str(c.get("id")) for c in candidates])
        safe = []
        for candidate in candidates:
            record = current.get(str(candidate.get("id")))
            if record is None:
                continue
            text, metadata = record
            if candidate.get("document") != text or not self._trusted_rag_chunk(
                owner, str(candidate.get("id")), text, metadata
            ):
                continue
            safe.append({**candidate, "document": text, "metadata": metadata})
        return safe

    def search_context(self, query: str, top_k: int | None = None) -> list[str]:
        """Search with hybrid approach: dense + BM25, then cross-encoder re-ranking."""
        check_control()
        if not _rag_search_cb.allow_request():
            logger.warning("rag_search_cb_open")
            return []

        with cancellable_lock(self._lock):
            owner = rag_owner_id()
            self._init_collection()
            top_k = top_k or self.TOP_K

            self._rebuild_managed_documents_once()
            if self.collection.count() == 0:
                return []

            try:
                if self._enable_hybrid:
                    # Hybrid search: combine dense + BM25
                    rerank_pool = min(self._rerank_top_k, top_k * 3)
                    candidates = self._hybrid_search(query, rerank_pool)

                    # Apply distance threshold filter
                    candidates = [
                        c
                        for c in candidates
                        if c["dense_dist"] is None or c["dense_dist"] < self.DISTANCE_THRESHOLD
                    ]

                    candidates = self._fresh_authorized_candidates(candidates)
                    # Never send deleted / unauthorized passages to a reranker.
                    if self._enable_reranking and candidates:
                        candidates = self._rerank(query, candidates, top_k)
                    else:
                        candidates = candidates[:top_k]
                else:
                    # Dense-only fallback
                    doc_ids, documents, distances, metadatas = self._dense_search(query, top_k)
                    candidates = [
                        {
                            "id": doc_id,
                            "document": doc,
                            "metadata": meta or {},
                            "dense_dist": dist,
                            "score": 1.0 - dist,
                        }
                        for doc_id, doc, dist, meta in zip(
                            doc_ids,
                            documents,
                            distances,
                            metadatas,
                            strict=False,
                        )
                        if dist < self.DISTANCE_THRESHOLD
                    ][:top_k]
                    candidates = self._fresh_authorized_candidates(candidates)

                check_control()
                decision_client = get_decision_client()
                if decision_client.enabled and candidates:
                    candidates = self._rag_relevance_gate(query, candidates, decision_client)

                # Revalidate role, module access, principal and current SQLite
                # rows *after* any slow inference and immediately before release.
                from core.resource_access import require_module

                require_sources("knowledge")
                require_module("knowledge", "read")
                if rag_owner_id() != owner:
                    return []
                candidates = self._fresh_authorized_candidates(candidates)
                selected = [candidate for candidate in candidates if candidate.get("document")][
                    : self.FINAL_TOP_K
                ]
                metrics = current_metrics()
                if metrics is not None and getattr(
                    getattr(self.settings, "rag", None), "experimental_answer_shadow", False
                ):
                    for candidate in selected:
                        meta = candidate.get("metadata") or {}
                        chunk_id = candidate.get("id")
                        doc_id = meta.get("source_record_id")
                        if (
                            meta.get("provenance_mode") == "managed"
                            and isinstance(chunk_id, str)
                            and isinstance(doc_id, str)
                            and len(metrics.shadow_candidates) < 12
                        ):
                            metrics.shadow_candidates.append((doc_id, chunk_id))
                resultados = [self._format_context_candidate(c) for c in selected]
                check_control()
                _rag_search_cb.record_success()
                return resultados
            except OperationTimeoutError:
                raise
            except Exception as e:
                _rag_search_cb.record_failure()
                logger.warning("rag_search_failed error=%s", e)
                return []

    @staticmethod
    def _format_context_candidate(candidate: dict[str, Any]) -> str:
        meta = candidate.get("metadata") or {}
        source = meta.get("nome_doc") or candidate.get("id") or "documento"
        chunk_index = meta.get("chunk_index")
        if meta.get("provenance_mode") == "managed" and meta.get("page_verified") is True:
            page = meta.get("source_page")
            if isinstance(page, int) and page > 0:
                return f"[Fonte: {source}, página {page}, trecho {chunk_index}]\n{candidate['document']}"
        if chunk_index is not None:
            return f"[Fonte: {source}, trecho {chunk_index}]\n{candidate['document']}"
        return f"[Fonte: {source}]\n{candidate['document']}"

    def list_documents(self) -> str:
        with self._lock:
            if self.collection.count() == 0:
                return "Nenhum documento indexado."

            all_data = self.collection.get()
            names = set()
            for item_id, doc, meta in zip(
                all_data["ids"], all_data["documents"], all_data["metadatas"], strict=True
            ):
                if self._trusted_rag_chunk(rag_owner_id(), item_id, doc, meta):
                    names.add(meta.get("nome_doc", "desconhecido"))

            result = f"Documentos indexados ({len(names)}):\n"
            for name in sorted(names):
                result += f"- {name}\n"
            return result

    def document_summaries(self) -> list[dict[str, Any]]:
        """Return committed metadata without waiting for the embedding engine."""
        return read_document_summaries(self.settings)

    def remove_document(self, doc_name: str) -> str:
        with self._lock:
            try:
                from core.resource_access import require_module

                require_module("knowledge", "write")
                require_sources("knowledge")
                existing = self.collection.get(where={"nome_doc": doc_name})
                if existing["ids"]:
                    self.collection.delete(ids=existing["ids"])
                    self._bm25_dirty = True
                    return f"Documento '{doc_name}' removido ({len(existing['ids'])} chunks)."
                return f"Documento '{doc_name}' nao encontrado."
            except Exception as e:
                return f"Erro ao remover: {e}"

    def close(self) -> None:
        with self._lock:
            if self._experimental_cache is not None:
                self._experimental_cache.close()
                self._experimental_cache = None
            if self._client:
                self._client = None
                self._collection = None
                self._bm25 = None
                self._bm25_corpus_tokens = []
                self._bm25_doc_ids = []
                self._active_rag_owner = None
                self._cross_encoder = None


# Global instance for backward compatibility
_rag_service: RAGService | None = None


@protect_source("knowledge")
def get_rag_service() -> RAGService:
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
    return _rag_service


# Backward compatibility functions
def indexar_documento(texto: str, nome_doc: str, metadados: dict[str, Any] | None = None) -> int:
    return get_rag_service().index_document(texto, nome_doc, metadados)


def buscar_contexto(query: str, top_k: int | None = None) -> list[str]:
    return get_rag_service().search_context(query, top_k)


def listar_documentos() -> str:
    return get_rag_service().list_documents()


def remover_documento(nome_doc: str) -> str:
    return get_rag_service().remove_document(nome_doc)
