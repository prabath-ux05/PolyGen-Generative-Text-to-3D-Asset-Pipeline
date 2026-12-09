"""Tests for the Shap-E inference adapter."""

from types import SimpleNamespace

import numpy as np
import pytest

from ai_generation.shap_e_adapter import (
    ShapEInferenceAdapter,
    ShapEInferenceConfig,
    ShapEInferenceError,
)


class FakeTorch:
    class cuda:
        @staticmethod
        def is_available():
            return False

    @staticmethod
    def device(name):
        return SimpleNamespace(type=name)


@pytest.fixture
def fake_backend():
    calls = []

    def load_model(name, device):
        calls.append(("load_model", name))
        return f"model-{name}"

    def load_config(name):
        calls.append(("load_config", name))
        return f"config-{name}"

    def diffusion_from_config(config):
        calls.append(("diffusion", config))
        return "fake-diffusion"

    def sample_latents(**kwargs):
        calls.append(("sample", kwargs))
        return ["fake-latent"]

    def decode_latent_mesh(transmitter, latent):
        calls.append(("decode", transmitter, latent))
        return SimpleNamespace(
            tri_mesh=lambda: SimpleNamespace(
                verts=np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]]),
                faces=np.array([[0, 1, 2]]),
            )
        )

    backend = {
        "torch": FakeTorch,
        "load_model": load_model,
        "load_config": load_config,
        "diffusion_from_config": diffusion_from_config,
        "sample_latents": sample_latents,
        "decode_latent_mesh": decode_latent_mesh,
    }

    return backend, calls


def test_config_rejects_invalid_batch_size():
    with pytest.raises(ValueError):
        ShapEInferenceConfig(batch_size=0)


def test_config_rejects_invalid_karras_steps():
    with pytest.raises(ValueError):
        ShapEInferenceConfig(karras_steps=0)


def test_adapter_starts_unloaded(fake_backend):
    backend, _ = fake_backend
    adapter = ShapEInferenceAdapter(backend=backend)

    assert adapter.is_loaded is False


def test_load_components_caches_models(fake_backend):
    backend, calls = fake_backend
    adapter = ShapEInferenceAdapter(backend=backend)

    first = adapter.load_components()
    second = adapter.load_components()

    assert first is second
    assert adapter.is_loaded is True
    assert first.device.type == "cpu"
    assert len([c for c in calls if c[0] == "load_model"]) == 2


def test_generate_mesh_uses_text_prompt(fake_backend):
    backend, calls = fake_backend
    adapter = ShapEInferenceAdapter(
        backend=backend,
        mesh_converter=lambda mesh: mesh,
    )

    result = adapter.generate_mesh("A wooden chair")

    assert result.verts.shape == (3, 3)
    assert result.faces.shape == (1, 3)

    sample_call = next(c for c in calls if c[0] == "sample")
    assert sample_call[1]["model_kwargs"]["texts"] == [
        "A wooden chair"
    ]
    assert sample_call[1]["use_fp16"] is False


def test_generate_mesh_rejects_empty_prompt(fake_backend):
    backend, _ = fake_backend
    adapter = ShapEInferenceAdapter(backend=backend)

    with pytest.raises(ValueError):
        adapter.generate_mesh("  ")


def test_unload_clears_loaded_components(fake_backend):
    backend, _ = fake_backend
    adapter = ShapEInferenceAdapter(backend=backend)

    adapter.load_components()
    adapter.unload()

    assert adapter.is_loaded is False


def test_empty_latents_raise_error(fake_backend):
    backend, _ = fake_backend
    backend["sample_latents"] = lambda **kwargs: []

    adapter = ShapEInferenceAdapter(
        backend=backend,
        mesh_converter=lambda mesh: mesh,
    )

    with pytest.raises(ShapEInferenceError):
        adapter.generate_mesh("A small table")
