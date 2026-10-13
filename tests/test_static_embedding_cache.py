"""Cache do catálogo: reuso, invalidação, corrupção, cancelamento e isolamento."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from core import static_embedding_cache as cache
from core.embeddings import encode_retrieval_query
from core.operation_control import OperationCancelled, bind_control
from core.turn_metrics import TurnMetrics, bind_metrics


class Transformer:
    __module__ = "sentence_transformers.models.Transformer"

    def __init__(self):
        self.auto_model = SimpleNamespace(
            dtype="torch.float32",
            config=SimpleNamespace(_commit_hash="a" * 40, to_dict=lambda: {"hidden_size": 2}),
        )

    def get_config_dict(self):
        return {"max_seq_length": 1024}


class Encoder:
    device = "cpu"
    prompts = {"query": "instruction"}
    default_prompt_name = None
    truncate_dim = None

    def __init__(self):
        self.module = Transformer()
        self._modules = {"0": self.module}
        self.calls = []

    def _first_module(self):
        return self.module

    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, texts, **kwargs):
        self.calls.append(list(texts))
        return np.array([[len(text), 1.25] for text in texts], dtype=np.float32)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr("core.settings.get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(cache, "version", lambda _: "test-version")
    return tmp_path, Encoder()


def encode(model, texts, **kwargs):
    return cache.encode_catalog_descriptions(
        model, texts, catalog="tools", model_name="test", **kwargs
    )


def test_reuses_across_encoder_instances_and_returns_only_requested_vectors(setup):
    root, first = setup
    expected = encode(first, ["document tool", "inventory tool"])
    second = Encoder()
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        actual = encode(second, ["inventory tool", "document tool", "document tool"])
    assert not second.calls
    for vector, index in zip(actual, [1, 0, 0], strict=True):
        np.testing.assert_array_equal(vector, expected[index])
        assert vector.dtype == expected[index].dtype
    serialized = next(root.rglob("*.json")).read_text()
    assert "document tool" not in serialized and "inventory tool" not in serialized
    assert "static_catalog_cache" in metrics.phases


def test_changed_description_only_recomputes_that_entry(setup):
    _, model = setup
    encode(model, ["first", "second"])
    model.calls.clear()
    encode(model, ["first changed", "second"])
    assert model.calls == [["first changed"]]


@pytest.mark.parametrize("changed", ["revision", "prompt", "dimension", "package", "device"])
def test_model_encoding_identity_invalidates_cache(setup, monkeypatch, changed):
    _, model = setup
    encode(model, ["tool"])
    next_model = Encoder()
    if changed == "revision":
        next_model.module.auto_model.config._commit_hash = "b" * 40
    elif changed == "prompt":
        next_model.prompts = {"query": "new"}
    elif changed == "dimension":
        next_model.truncate_dim = 1
    elif changed == "package":
        monkeypatch.setattr(cache, "version", lambda _: "next-version")
    else:
        next_model.device = "cuda:0"
    encode(next_model, ["tool"])
    assert next_model.calls == [["tool"]]


@pytest.mark.parametrize(
    "failure", ["json", "digest", "nan", "dimension", "size", "schema", "overflow", "dtype"]
)
def test_corrupted_cache_is_a_miss_not_a_wrong_vector(setup, monkeypatch, failure):
    root, model = setup
    expected = encode(model, ["tool"])
    path = next(root.rglob("*.json"))
    record = json.loads(path.read_text())
    if failure == "json":
        path.write_text("{")
    elif failure == "size":
        monkeypatch.setattr(cache, "_MAX_BYTES", 1)
    else:
        entry = next(iter(record["entries"].values()))
        if failure == "digest":
            entry["vector"][0] += 1
        elif failure == "nan":
            entry["vector"][0] = float("nan")
        elif failure == "overflow":
            entry["vector"][0] = 10**400
            record["digest"] = cache._digest(record["entries"])
        elif failure == "dtype":
            entry["dtype"] = "object"
            record["digest"] = cache._digest(record["entries"])
        elif failure == "dimension":
            entry["vector"] = [1.0]
            record["digest"] = cache._digest(record["entries"])
        else:
            record["schema"] = 99
        path.write_text(json.dumps(record))
    model.calls.clear()
    actual = encode(model, ["tool"])
    assert model.calls == [["tool"]]
    np.testing.assert_array_equal(actual, expected)


def test_unversioned_encoder_does_not_persist(setup):
    root, model = setup
    model.module.auto_model.config._commit_hash = None
    encode(model, ["tool"])
    encode(model, ["tool"])
    assert len(model.calls) == 2 and not list(root.rglob("*.json"))


@pytest.mark.parametrize(
    "module_name", ["custom.plugin", "sentence_transformers.base.modules.transformer"]
)
def test_module_layout_is_verified_including_current_library(setup, monkeypatch, module_name):
    root, model = setup
    monkeypatch.setattr(Transformer, "__module__", module_name)
    encode(model, ["tool"])
    assert bool(list(root.rglob("*.json"))) == (module_name != "custom.plugin")


def test_new_dimension_api_is_supported_without_deprecated_method(setup, monkeypatch):
    _, model = setup
    monkeypatch.setattr(model, "get_embedding_dimension", lambda: 2, raising=False)
    monkeypatch.setattr(
        model, "get_sentence_embedding_dimension", lambda: pytest.fail("deprecated API")
    )
    encode(model, ["tool"])
    assert model.calls == [["tool"]]


def test_read_only_or_unsafe_cache_does_not_fail_or_encode_twice(setup, monkeypatch):
    _, model = setup

    def denied(*args, **kwargs):
        raise PermissionError("read only")

    monkeypatch.setattr(cache, "atomic_write_json", denied)
    encode(model, ["tool"])
    assert model.calls == [["tool"]]
    model.calls.clear()
    monkeypatch.setattr(cache, "validate_managed_path", denied)
    encode(model, ["tool"])
    assert model.calls == [["tool"]]


def test_query_never_creates_a_persistent_entry(setup):
    root, model = setup
    encode(model, ["public tool"])
    path = next(root.rglob("*.json"))
    before = path.read_bytes()
    encode_retrieval_query(model, "private customer conversation")
    assert path.read_bytes() == before
    assert len(list(root.rglob("*.json"))) == 1


def test_cancellation_after_encode_does_not_publish_cache_and_releases_lock(setup, monkeypatch):
    from core import embeddings

    root, model = setup
    cancelled = False
    original = model.encode

    def cancel(texts, **kwargs):
        nonlocal cancelled
        result = original(texts, **kwargs)
        cancelled = True
        return result

    monkeypatch.setattr(model, "encode", cancel)
    with bind_control(lambda: cancelled), pytest.raises(OperationCancelled):
        encode(model, ["tool"])
    assert not list(root.rglob("*.json"))
    assert embeddings._MODEL_CACHE_LOCK.acquire(blocking=False)
    embeddings._MODEL_CACHE_LOCK.release()


def test_cancellation_is_checked_even_on_cache_hit(setup):
    _, model = setup
    encode(model, ["tool"])
    with bind_control(lambda: True), pytest.raises(OperationCancelled):
        encode(Encoder(), ["tool"])


def test_timeout_never_publishes_partial_cache(setup, monkeypatch):
    from core.operation_control import OperationTimeoutError

    root, model = setup

    def timeout(*args, **kwargs):
        raise OperationTimeoutError()

    monkeypatch.setattr(model, "encode", timeout)
    with pytest.raises(OperationTimeoutError):
        encode(model, ["tool"])
    assert not list(root.rglob("*.json"))


def test_cache_path_cannot_follow_a_link_outside_data_root(setup, tmp_path):
    root, model = setup
    external = root.parent / (root.name + "-external")
    external.mkdir()
    try:
        (root / "cache").symlink_to(external, target_is_directory=True)
    except OSError:
        pytest.skip("Criação de links não disponível neste Windows")
    encode(model, ["tool"])
    assert not list(external.rglob("*.json"))
