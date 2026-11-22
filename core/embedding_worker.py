"""Private local encoder process, bounded IPC and cancellation of native work."""

from __future__ import annotations

import atexit
import base64
import contextlib
import json
import multiprocessing
import os
import sys
import threading
import weakref
from typing import Any

from core.operation_control import cancellable_lock, check_control

_MAX_MESSAGE = 64 * 1024 * 1024
_DTYPES = {"float16", "float32", "float64", "int8", "uint8"}
_WORKERS: weakref.WeakSet = weakref.WeakSet()


def _close_workers():
    for worker in list(_WORKERS):
        with contextlib.suppress(Exception):
            worker.close()


atexit.register(_close_workers)


def _send(connection, payload):
    body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(body) > _MAX_MESSAGE:
        raise ValueError("Encoder IPC message exceeds its local limit")
    connection.send_bytes(body)


def _receive(connection):
    return json.loads(connection.recv_bytes(maxlength=_MAX_MESSAGE).decode("utf-8"))


def _load_native(name, threads):
    from sentence_transformers import SentenceTransformer

    if threads:
        import torch

        torch.set_num_threads(threads)
    return SentenceTransformer(name, local_files_only=True)


def _watch_parent():
    parent = multiprocessing.parent_process()
    if parent is None:
        return
    while parent.is_alive():
        threading.Event().wait(0.1)
    # Native constructors may still be running; the child owns no durable writes.
    os._exit(0)


def _worker(connection, name, threads, factory):
    for key in (
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
        "HF_DATASETS_OFFLINE",
        "HF_HUB_DISABLE_TELEMETRY",
    ):
        os.environ[key] = "1"
    threading.Thread(target=_watch_parent, daemon=True, name="encoder-parent-watch").start()
    try:
        model = factory(name, threads)
        _send(
            connection,
            {
                "ok": True,
                "metadata": {
                    "model_class": type(model).__name__,
                    "device": str(model.device),
                    "prompts": getattr(model, "prompts", {}),
                    "dimension": model.get_sentence_embedding_dimension(),
                    "max_seq_length": getattr(model, "max_seq_length", None),
                },
            },
        )
        while True:
            request = _receive(connection)
            if request["operation"] == "identity":
                from core.static_embedding_cache import _model_identity

                _send(connection, {"ok": True, "identity": _model_identity(model, request["name"])})
                continue
            if request["operation"] != "encode":
                raise ValueError("Unsupported encoder operation")
            import numpy as np

            values = np.asarray(model.encode(request["texts"], **request["options"]))
            if str(values.dtype) not in _DTYPES or values.ndim not in {1, 2}:
                raise ValueError("Encoder output must be a numeric vector or matrix")
            _send(
                connection,
                {
                    "ok": True,
                    "dtype": str(values.dtype),
                    "shape": list(values.shape),
                    "data": base64.b64encode(values.tobytes(order="C")).decode("ascii"),
                },
            )
    except (EOFError, BrokenPipeError):
        pass
    except BaseException as error:
        with contextlib.suppress(OSError, ValueError):
            _send(connection, {"ok": False, "error_type": type(error).__name__})
    finally:
        connection.close()


class IsolatedSentenceTransformer:
    """NumPy encode API backed by an owned, restartable worker; no disk messages."""

    def __init__(self, name: str, *, factory=None):
        self.name = name
        self._factory = factory or _load_native
        self._rpc_lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._process: Any = None
        self._connection: Any = None
        self._metadata: dict[str, Any] = {}
        self._closed = False
        torch = sys.modules.get("torch")
        self._threads = torch.get_num_threads() if torch is not None else None
        _WORKERS.add(self)
        with cancellable_lock(self._rpc_lock):
            self._ensure_process()

    @property
    def worker_pid(self):
        return self._process.pid if self._process else None

    @property
    def model_class(self):
        return self._metadata["model_class"]

    @property
    def device(self):
        return self._metadata["device"]

    @property
    def prompts(self):
        return self._metadata["prompts"]

    @property
    def max_seq_length(self):
        return self._metadata["max_seq_length"]

    def get_sentence_embedding_dimension(self):
        return self._metadata["dimension"]

    def get_embedding_dimension(self):
        return self.get_sentence_embedding_dimension()

    def _wait(self):
        while True:
            check_control()
            connection, process = self._connection, self._process
            if connection is None or process is None:
                raise RuntimeError("Encoder worker was closed")
            if connection.poll(0.025):
                result = _receive(connection)
                check_control()
                if result.get("ok") is not True:
                    raise RuntimeError(
                        "Local encoder failed: " + str(result.get("error_type", "unknown"))
                    )
                return result
            if not process.is_alive():
                raise RuntimeError("Local encoder process exited before its response")

    def _ensure_process(self):
        check_control()
        if self._process is not None and self._process.is_alive():
            return
        self._reset()
        with self._state_lock:
            if self._closed:
                raise RuntimeError("Encoder worker is closed")
            context = multiprocessing.get_context("spawn")
            parent, child = context.Pipe(duplex=True)
            process = context.Process(
                target=_worker,
                args=(child, self.name, self._threads, self._factory),
                name="CelsiusLocalEncoder",
                daemon=True,
            )
            self._process, self._connection = process, parent
            try:
                process.start()
            except BaseException:
                self._process, self._connection = None, None
                parent.close()
                raise
            finally:
                child.close()
        try:
            self._metadata = self._wait()["metadata"]
        except BaseException:
            self._reset()
            raise

    def _request(self, payload):
        with cancellable_lock(self._rpc_lock):
            try:
                self._ensure_process()
                check_control()
                _send(self._connection, payload)
                return self._wait()
            except BaseException:
                self._reset()
                raise

    def encode(self, texts, **options):
        if options.get("convert_to_tensor"):
            raise ValueError("The isolated encoder returns NumPy arrays")
        result = self._request({"operation": "encode", "texts": texts, "options": options})
        import numpy as np

        dtype, shape = result["dtype"], result["shape"]
        if dtype not in _DTYPES or not isinstance(shape, list) or len(shape) not in {1, 2}:
            raise ValueError("Invalid encoder matrix receipt")
        if any(type(size) is not int or size < 0 for size in shape):
            raise ValueError("Invalid encoder matrix shape")
        raw = base64.b64decode(result["data"], validate=True)
        values = np.frombuffer(raw, dtype=dtype).reshape(shape).copy()
        check_control()
        return values

    def catalog_identity(self, name):
        return self._request({"operation": "identity", "name": name})["identity"]

    def _reset(self):
        with self._state_lock:
            process, connection = self._process, self._connection
            self._process = self._connection = None
        if process is not None:
            if process.is_alive():
                process.terminate()
                process.join(timeout=0.5)
                if process.is_alive():
                    process.kill()
                    process.join(timeout=0.5)
            else:
                process.join(timeout=0.5)
            if process.is_alive():
                raise RuntimeError("Encoder worker could not be stopped")
            process.close()
        if connection is not None:
            connection.close()

    def close(self):
        with self._state_lock:
            self._closed = True
        self._reset()

    def __del__(self):
        with contextlib.suppress(Exception):
            self.close()
