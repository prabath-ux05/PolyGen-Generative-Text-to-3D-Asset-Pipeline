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


def test_config_rejects_invalid_guidance_scale():
    with pytest.raises(ValueError):
        ShapEInferenceConfig(guidance_scale=0)


def test_config_rejects_invalid_sigma_range():
    with pytest.raises(ValueError):
        ShapEInferenceConfig(sigma_min=10, sigma_max=5)


def test_config_rejects_negative_s_churn():
    with pytest.raises(ValueError):
        ShapEInferenceConfig(s_churn=-1)


def test_config_rejects_non_finite_values():
    with pytest.raises(ValueError):
        ShapEInferenceConfig(guidance_scale=float("inf"))


def test_config_loads_values_from_environment(monkeypatch):
    monkeypatch.setenv("POLYGEN_SHAPE_E_DEVICE", "cpu")
    monkeypatch.setenv("POLYGEN_SHAPE_E_BATCH_SIZE", "2")
    monkeypatch.setenv("POLYGEN_SHAPE_E_GUIDANCE_SCALE", "12.5")
    monkeypatch.setenv("POLYGEN_SHAPE_E_KARRAS_STEPS", "24")
    monkeypatch.setenv("POLYGEN_SHAPE_E_PROGRESS", "true")
    monkeypatch.setenv("POLYGEN_SHAPE_E_USE_KARRAS", "false")

    config = ShapEInferenceConfig.from_env()

    assert config.device == "cpu"
    assert config.batch_size == 2
    assert config.guidance_scale == 12.5
    assert config.karras_steps == 24
    assert config.progress is True
    assert config.use_karras is False


def test_config_uses_defaults_when_environment_is_missing(monkeypatch):
    for name in (
        "POLYGEN_SHAPE_E_DEVICE",
        "POLYGEN_SHAPE_E_BATCH_SIZE",
        "POLYGEN_SHAPE_E_GUIDANCE_SCALE",
        "POLYGEN_SHAPE_E_KARRAS_STEPS",
        "POLYGEN_SHAPE_E_SIGMA_MIN",
        "POLYGEN_SHAPE_E_SIGMA_MAX",
        "POLYGEN_SHAPE_E_USE_KARRAS",
        "POLYGEN_SHAPE_E_CLIP_DENOISED",
        "POLYGEN_SHAPE_E_PROGRESS",
        "POLYGEN_SHAPE_E_S_CHURN",
    ):
        monkeypatch.delenv(name, raising=False)

    config = ShapEInferenceConfig.from_env()

    assert config.batch_size == 1
    assert config.karras_steps == 16
    assert config.device is None
    assert config.progress is False


def test_config_rejects_invalid_environment_boolean(monkeypatch):
    monkeypatch.setenv("POLYGEN_SHAPE_E_PROGRESS", "sometimes")

    with pytest.raises(ValueError):
        ShapEInferenceConfig.from_env()


def test_config_to_dict_returns_settings():
    config = ShapEInferenceConfig(device="cpu", batch_size=2)

    data = config.to_dict()

    assert data["device"] == "cpu"
    assert data["batch_size"] == 2
    assert data["karras_steps"] == 16
