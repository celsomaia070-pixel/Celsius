"""Tests for embedding model helpers."""

import pytest

from core.embeddings import (
    clear_sentence_transformer_cache,
    create_sentence_transformer,
    resolve_embedding_model_name,
    encode_retrieval_query,
    encode_static_descriptions,
)


def test_query_instruction_is_distinct_from_static_description_encoding():
    calls = []

    class Encoder:
        device = "cpu"
        prompts = {"query": "instruct"}

        def encode(self, texts, **kwargs):
            calls.append((texts, kwargs))
            return [[1.0] for _ in texts]

    encoder = Encoder()
    encode_static_descriptions(encoder, ["tool"])
    assert encode_retrieval_query(encoder, "request") == [1.0]
    assert calls == [
        (["tool"], {"batch_size": 4, "show_progress_bar": False}),
        (["request"], {"prompt_name": "query"}),
    ]


def test_encoding_cancellation_releases_shared_lock():
    from core import embeddings
    from core.operation_control import OperationCancelled, bind_control

    cancelled = False

    class Encoder:
        def encode(self, texts):
            nonlocal cancelled
            cancelled = True
            return [[1.0]]

    with bind_control(lambda: cancelled), pytest.raises(OperationCancelled):
        encode_static_descriptions(Encoder(), ["tool"])
    assert embeddings._MODEL_CACHE_LOCK.acquire(blocking=False)
    embeddings._MODEL_CACHE_LOCK.release()


def test_query_cache_is_per_turn_and_does_not_record_message_contents():
    from core.turn_metrics import TurnMetrics, bind_metrics

    calls = []

    class Encoder:
        prompts = {"query": "Instruct: web search\nQuery: "}

        def encode(self, texts, **kwargs):
            calls.append(kwargs)
            return [[1.0]]

    encoder = Encoder()
    first = TurnMetrics()
    with bind_metrics(first):
        encode_retrieval_query(encoder, "PRIVATE CONTENT")
        encode_retrieval_query(encoder, "PRIVATE CONTENT")
    assert len(calls) == 1
    assert "requested action" in calls[0]["prompt"]
    assert "PRIVATE" not in str(first.public_dict())
    assert "PRIVATE" not in str(first._retrieval_queries)
    assert "embedding_query" in first.phases
    with bind_metrics(TurnMetrics()):
        encode_retrieval_query(encoder, "PRIVATE CONTENT")
    assert len(calls) == 2


def test_static_encoding_cancels_between_cpu_batches():
    from core.operation_control import OperationCancelled, bind_control

    cancelled = False
    calls = []

    class Encoder:
        device = "cpu"

        def encode(self, texts, **kwargs):
            nonlocal cancelled
            calls.append(texts)
            cancelled = True
            return [[1.0] for _ in texts]

    with bind_control(lambda: cancelled), pytest.raises(OperationCancelled):
        encode_static_descriptions(Encoder(), ["tool"] * 10)
    assert len(calls) == 1 and len(calls[0]) == 4


class TestEmbeddingModelResolution:
    def test_resolves_qwen3_embedding_alias(self):
        assert resolve_embedding_model_name("qwen3-embedding-0.6b") == ("Qwen/Qwen3-Embedding-0.6B")

    def test_resolves_qwen3_embedding_alias_case_insensitive(self):
        assert resolve_embedding_model_name("QWEN3-EMBEDDING-4B") == ("Qwen/Qwen3-Embedding-4B")

    def test_keeps_custom_sentence_transformer_model(self):
        model = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        assert resolve_embedding_model_name(model) == model

    def test_create_sentence_transformer_uses_resolved_model(self, monkeypatch):
        loaded = []
        clear_sentence_transformer_cache()

        class DummySentenceTransformer:
            def __init__(self, model_name, **kwargs):
                loaded.append((model_name, kwargs))

        monkeypatch.setattr(
            "sentence_transformers.SentenceTransformer",
            DummySentenceTransformer,
        )

        create_sentence_transformer("qwen3-embedding-0.6b")

        assert loaded == [("Qwen/Qwen3-Embedding-0.6B", {"local_files_only": True})]
        clear_sentence_transformer_cache()

    def test_reuses_same_embedding_model(self, monkeypatch):
        from core.turn_metrics import TurnMetrics, bind_metrics

        loaded = []
        clear_sentence_transformer_cache()

        class DummySentenceTransformer:
            def __init__(self, model_name, **kwargs):
                loaded.append((model_name, kwargs))

        monkeypatch.setattr(
            "sentence_transformers.SentenceTransformer",
            DummySentenceTransformer,
        )

        cold, warm = TurnMetrics(), TurnMetrics()
        with bind_metrics(cold):
            first = create_sentence_transformer("qwen3-embedding-0.6b")
        with bind_metrics(warm):
            second = create_sentence_transformer("Qwen/Qwen3-Embedding-0.6B")

        assert first is second
        assert loaded == [("Qwen/Qwen3-Embedding-0.6B", {"local_files_only": True})]
        assert "embedding_load" in cold.phases
        assert "embedding_load" not in warm.phases
        clear_sentence_transformer_cache()

    def test_frozen_runtime_never_downloads_embedding_model(self, monkeypatch):
        loaded = []
        clear_sentence_transformer_cache()

        class DummySentenceTransformer:
            def __init__(self, model_name, **kwargs):
                loaded.append((model_name, kwargs))

        monkeypatch.setattr(
            "sentence_transformers.SentenceTransformer",
            DummySentenceTransformer,
        )
        monkeypatch.setattr("sys.frozen", True, raising=False)

        create_sentence_transformer("qwen3-embedding-0.6b")

        assert loaded == [("Qwen/Qwen3-Embedding-0.6B", {"local_files_only": True})]
        clear_sentence_transformer_cache()
