"""Layer checkpoints preserve math, hook cleanup and cancellation scope across callers."""

import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
import torch

from core.embeddings import encode_static_descriptions
from core.operation_control import OperationCancelled, bind_control


class First(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.entered = {1: threading.Event(), 2: threading.Event()}
        self.release = {1: threading.Event(), 2: threading.Event()}

    def forward(self, values):
        label = int(values[0, 0])
        self.entered[label].set()
        assert self.release[label].wait(5)
        return values


class Second(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.seen = []

    def forward(self, values):
        self.seen.append(int(values[0, 0]))
        return values * 3


class Encoder(torch.nn.Module):
    device = "cpu"

    def __init__(self):
        super().__init__()
        self.first, self.second = First(), Second()
        self.hooks_during = []
        self.fail = False

    def forward(self, values):
        values = self.first(values)
        if self.fail:
            raise ValueError("FALHA FICTICIA DO ENCODER")
        return self.second(values)

    def encode(self, texts, **_kwargs):
        self.hooks_during.append(sum(len(module._forward_pre_hooks) for module in self.modules()))
        with torch.inference_mode():
            return self(torch.tensor([[float(text)] for text in texts])).numpy()


def hook_counts(model):
    return [len(module._forward_pre_hooks) for module in model.modules()]


def test_stop_between_layers_does_not_run_the_next_layer_and_model_recovers():
    model, stop = Encoder(), threading.Event()

    def controlled():
        with bind_control(stop.is_set):
            return encode_static_descriptions(model, ["1"])

    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(controlled)
        try:
            assert model.first.entered[1].wait(2)
            stop.set()
        finally:
            model.first.release[1].set()
        with pytest.raises(OperationCancelled):
            pending.result(timeout=5)
    assert model.second.seen == []
    assert hook_counts(model) == [0, 0, 0]
    np.testing.assert_array_equal(encode_static_descriptions(model, ["1"]), [[3.0]])
    assert hook_counts(model) == [0, 0, 0]


def test_a_shared_model_does_not_apply_another_callers_stop_signal():
    model, stop = Encoder(), threading.Event()

    def alpha():
        with bind_control(stop.is_set):
            return encode_static_descriptions(model, ["1"])

    def beta_direct():
        with bind_control(lambda: False):
            return model.encode(["2"])

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(alpha)
        second = None
        try:
            assert model.first.entered[1].wait(2)
            second = executor.submit(beta_direct)
            assert model.first.entered[2].wait(2)
            stop.set()
            model.first.release[2].set()
            np.testing.assert_array_equal(second.result(timeout=2), [[6.0]])
        finally:
            model.first.release[1].set()
            model.first.release[2].set()
        with pytest.raises(OperationCancelled):
            first.result(timeout=5)
    assert model.second.seen == [2]
    assert hook_counts(model) == [0, 0, 0]


def test_plain_encoding_without_control_does_not_install_hooks():
    model = Encoder()
    model.first.release[1].set()
    np.testing.assert_array_equal(encode_static_descriptions(model, ["1"]), [[3.0]])
    assert model.hooks_during == [0]


def test_existing_user_hooks_and_cleanup_are_preserved():
    model, stop = Encoder(), threading.Event()
    finished = []
    handle = model.register_forward_hook(lambda *_args: finished.append(True), always_call=True)

    def controlled():
        with bind_control(stop.is_set):
            return encode_static_descriptions(model, ["1"])

    try:
        with ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(controlled)
            try:
                assert model.first.entered[1].wait(2)
                stop.set()
            finally:
                model.first.release[1].set()
            with pytest.raises(OperationCancelled):
                pending.result(timeout=5)
        assert finished == [True]
        assert model.second.seen == [1]
        assert len(model._forward_hooks) == 1 and hook_counts(model) == [0, 0, 0]
    finally:
        handle.remove()


@pytest.mark.parametrize("opaque", ["_orig_mod", "_hf_hook", "_compiled_call_impl"])
def test_opaque_and_compiled_models_keep_batch_boundary_behavior(opaque):
    model = Encoder()
    setattr(model, opaque, model._call_impl if opaque == "_compiled_call_impl" else object())
    model.first.release[1].set()
    with bind_control(lambda: False):
        np.testing.assert_array_equal(encode_static_descriptions(model, ["1"]), [[3.0]])
    assert model.hooks_during == [0]
    assert hook_counts(model) == [0, 0, 0]


def test_hooks_are_removed_after_an_encoder_error():
    model = Encoder()
    model.first.release[1].set()
    model.fail = True
    with bind_control(lambda: False), pytest.raises(ValueError, match="FALHA FICTICIA"):
        encode_static_descriptions(model, ["1"])
    assert hook_counts(model) == [0, 0, 0]
    model.fail = False
    with bind_control(lambda: False):
        np.testing.assert_array_equal(encode_static_descriptions(model, ["1"]), [[3.0]])
    assert hook_counts(model) == [0, 0, 0]


def test_other_devices_keep_the_existing_batch_boundary():
    model = Encoder()
    model.device = "cuda"
    model.first.release[1].set()
    with bind_control(lambda: False):
        np.testing.assert_array_equal(encode_static_descriptions(model, ["1"]), [[3.0]])
    assert model.hooks_during == [0]
    assert hook_counts(model) == [0, 0, 0]
