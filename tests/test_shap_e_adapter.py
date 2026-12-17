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
"""Unit tests for ShapEInferenceAdapter."""

import os
import sys
from pathlib import Path
import numpy as np
import pytest
import trimesh

from ai_generation.generation_validator import MeshValidationError
from ai_generation.generator import TextTo3DGenerator
from ai_generation.model_manager import ModelManager, ModelStatus
from ai_generation.models.model_loader import ModelComponents
from ai_generation.models.shap_e_adapter import ShapEInferenceAdapter


class FakeShapEMesh:
    """Mock object simulating the output of Shap-E tri_mesh()."""

    def __init__(self, verts=None, faces=None, vertex_channels=None, vertex_colors=None):
        box = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
        self.verts = verts if verts is not None else np.asarray(box.vertices, dtype=np.float32)
        self.faces = faces if faces is not None else np.asarray(box.faces, dtype=np.int32)
        if vertex_channels is not None:
            self.vertex_channels = vertex_channels
        if vertex_colors is not None:
            self.vertex_colors = vertex_colors


class FakeTorchMesh:
    """Mock object simulating Shap-E TorchMesh with a .tri_mesh() method."""

    def __init__(self, verts=None, faces=None, vertex_channels=None, vertex_colors=None):
        self._inner = FakeShapEMesh(
            verts=verts,
            faces=faces,
            vertex_channels=vertex_channels,
            vertex_colors=vertex_colors,
        )

    def tri_mesh(self):
        return self._inner


class FakeTensor:
    """Mock tensor object with detach().cpu().numpy() interface."""

    def __init__(self, data):
        self._data = np.asarray(data)

    @property
    def shape(self):
        return self._data.shape

    def __getitem__(self, item):
        res = self._data[item]
        return FakeTensor(res)

    def __len__(self):
        return len(self._data)

    def detach(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self._data


class FakeTensorMesh:
    """Mock Shap-E mesh whose vertices and faces are torch-like tensors."""

    def __init__(self):
        box = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
        self.verts = FakeTensor(box.vertices)
        self.faces = FakeTensor(box.faces)


# ---------------------------------------------------------------------------
# Device configuration tests
# ---------------------------------------------------------------------------


def test_reexported_import():
    from ai_generation.shap_e_adapter import (
        ShapEInferenceAdapter as ReexportedAdapter,
    )

    assert ReexportedAdapter is ShapEInferenceAdapter


def test_device_detection():
    detected = ShapEInferenceAdapter.detect_device()
    assert detected in {"cpu", "cuda"}


def test_explicit_cpu_device():
    adapter = ShapEInferenceAdapter(device="cpu")
    assert adapter.device == "cpu"


def test_explicit_cuda_device():
    adapter = ShapEInferenceAdapter(device="cuda")
    assert adapter.device == "cuda"


def test_invalid_device_raises_value_error():
    with pytest.raises(ValueError, match="Invalid device"):
        ShapEInferenceAdapter(device="tpu_v4")


# ---------------------------------------------------------------------------
# Model loading and caching tests
# ---------------------------------------------------------------------------


def test_adapter_starts_unloaded():
    adapter = ShapEInferenceAdapter(device="cpu")
    assert adapter.is_loaded is False


def test_model_loading_and_caching():
    load_model_calls = []
    load_config_calls = []
    diffusion_calls = []

    def fake_load_model(name, device):
        load_model_calls.append((name, device))
        return f"model-{name}"

    def fake_load_config(name):
        load_config_calls.append(name)
        return {"config_name": name}

    def fake_diffusion_from_config(config):
        diffusion_calls.append(config)
        return "fake-diffusion"

    adapter = ShapEInferenceAdapter(device="cpu")

    # First load
    models = adapter.load_models(
        load_model_fn=fake_load_model,
        load_config_fn=fake_load_config,
        diffusion_from_config_fn=fake_diffusion_from_config,
    )

    assert adapter.is_loaded is True
    assert models["transmitter"] == "model-transmitter"
    assert models["model"] == "model-text300M"
    assert models["diffusion"] == "fake-diffusion"
    assert len(load_model_calls) == 2
    assert len(load_config_calls) == 1
    assert len(diffusion_calls) == 1

    # Second load (must use cache without re-invoking loaders)
    cached_models = adapter.load_models(
        load_model_fn=fake_load_model,
        load_config_fn=fake_load_config,
        diffusion_from_config_fn=fake_diffusion_from_config,
    )

    assert cached_models["transmitter"] is models["transmitter"]
    assert len(load_model_calls) == 2  # No new calls
    assert len(load_config_calls) == 1
    assert len(diffusion_calls) == 1


def test_unload_releases_models():
    adapter = ShapEInferenceAdapter(device="cpu")
    adapter.load_models(
        load_model_fn=lambda name, device: f"m-{name}",
        load_config_fn=lambda name: {},
        diffusion_from_config_fn=lambda cfg: "diff",
    )
    assert adapter.is_loaded is True

    adapter.unload()
    assert adapter.is_loaded is False


def test_model_loading_failure_wraps_runtime_error():
    def failing_loader(name, device):
        raise ValueError("Corrupt weights checkpoint")

    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(RuntimeError, match="Failed to load Shap-E model components"):
        adapter.load_models(
            load_model_fn=failing_loader,
            load_config_fn=lambda name: {},
            diffusion_from_config_fn=lambda cfg: "diff",
        )
    assert adapter.is_loaded is False


# ---------------------------------------------------------------------------
# Prompt conditioning & latent sampling tests
# ---------------------------------------------------------------------------


def test_sample_latents_passes_prompt_and_params():
    sampled_kwargs = {}

    def fake_sample_latents(**kwargs):
        sampled_kwargs.update(kwargs)
        return ["fake-latent-vector"]

    adapter = ShapEInferenceAdapter(device="cpu", guidance_scale=12.5, karras_steps=32)

    latents = adapter.sample_latents(
        prompt="a sleek red racing car",
        model="fake-model",
        diffusion="fake-diffusion",
        sample_latents_fn=fake_sample_latents,
    )

    assert latents == ["fake-latent-vector"]
    assert sampled_kwargs["batch_size"] == 1
    assert sampled_kwargs["model"] == "fake-model"
    assert sampled_kwargs["diffusion"] == "fake-diffusion"
    assert sampled_kwargs["guidance_scale"] == 12.5
    assert sampled_kwargs["model_kwargs"] == {"texts": ["a sleek red racing car"]}
    assert sampled_kwargs["karras_steps"] == 32
    assert sampled_kwargs["progress"] is False
    assert sampled_kwargs["clip_denoised"] is True
    assert sampled_kwargs["use_karras"] is True
    assert sampled_kwargs["use_fp16"] is False  # cpu device
    assert str(sampled_kwargs["device"]) == "cpu"


def test_sample_latents_cuda_oom_handling():
    """Verify that a CUDA OutOfMemoryError triggers unload, cache clearing, and actionable RuntimeError."""
    adapter = ShapEInferenceAdapter(device="cuda")
    adapter._model = "fake-model"
    adapter._transmitter = "fake-transmitter"
    adapter._diffusion = "fake-diffusion"
    assert adapter.is_loaded is True

    class MockCUDAOutOfMemoryError(RuntimeError):
        pass

    original_exc = MockCUDAOutOfMemoryError("CUDA out of memory. Tried to allocate 512.00 MiB")

    def failing_sample(**kwargs):
        raise original_exc

    with pytest.raises(RuntimeError, match="CUDA out of memory during Shap-E diffusion sampling") as exc_info:
        adapter.sample_latents(
            prompt="high resolution castle",
            model="fake-model",
            diffusion="fake-diffusion",
            sample_latents_fn=failing_sample,
        )

    # Verifies resources were freed
    assert adapter.is_loaded is False
    # Verifies original exception is preserved as __cause__
    assert exc_info.value.__cause__ is original_exc


def test_sample_latents_cuda_oom_cleanup_failure_does_not_mask_error():
    """Verify that if unload() fails during OOM handling, the original cause is still preserved."""
    adapter = ShapEInferenceAdapter(device="cuda")
    adapter._model = "fake-model"
    adapter._transmitter = "fake-transmitter"
    adapter._diffusion = "fake-diffusion"

    class MockCUDAOutOfMemoryError(RuntimeError):
        pass

    original_exc = MockCUDAOutOfMemoryError("CUDA out of memory. Driver error.")

    def failing_sample(**kwargs):
        raise original_exc

    # Sabotage unload() to simulate driver error during cleanup
    def broken_unload():
        raise RuntimeError("Cleanup crashed")

    adapter.unload = broken_unload

    with pytest.raises(RuntimeError, match="CUDA out of memory during Shap-E diffusion sampling") as exc_info:
        adapter.sample_latents(
            prompt="high resolution castle",
            model="fake-model",
            diffusion="fake-diffusion",
            sample_latents_fn=failing_sample,
        )

    assert exc_info.value.__cause__ is original_exc


# ---------------------------------------------------------------------------
# Mesh decoding & conversion tests
# ---------------------------------------------------------------------------


def test_decode_mesh_with_callable():
    decode_calls = []

    def fake_decode(transmitter, latent):
        decode_calls.append((transmitter, latent))
        return FakeShapEMesh()

    adapter = ShapEInferenceAdapter(device="cpu")
    mesh = adapter.decode_mesh(
        latent="latent-1",
        transmitter="fake-transmitter",
        decode_latent_mesh_fn=fake_decode,
    )

    assert isinstance(mesh, FakeShapEMesh)
    assert decode_calls == [("fake-transmitter", "latent-1")]


def test_decode_mesh_unwraps_torch_mesh():
    def fake_decode(transmitter, latent):
        return FakeTorchMesh()

    adapter = ShapEInferenceAdapter(device="cpu")
    mesh = adapter.decode_mesh(
        latent="latent-1",
        transmitter="fake-transmitter",
        decode_latent_mesh_fn=fake_decode,
    )
    assert isinstance(mesh, FakeShapEMesh)


def test_decode_mesh_with_transmitter_method():
    class TransmitterWithDecode:
        def decode_to_mesh(self, latent):
            return FakeShapEMesh()

    adapter = ShapEInferenceAdapter(device="cpu")
    mesh = adapter.decode_mesh(
        latent=["latent-item"],
        transmitter=TransmitterWithDecode(),
    )
    assert isinstance(mesh, FakeShapEMesh)


def test_decode_mesh_with_batched_tensor_latent():
    """Verify single-item batched tensor (1, 1024) is unwrapped to (1024,) before decoding."""
    decode_calls = []

    def fake_decode(transmitter, latent):
        decode_calls.append(latent)
        return FakeShapEMesh()

    adapter = ShapEInferenceAdapter(device="cpu")

    # 1. Batched 2D FakeTensor of shape (1, 1024) -> unwrapped to (1024,)
    batched_latent = FakeTensor(np.zeros((1, 1024)))
    adapter.decode_mesh(
        latent=batched_latent,
        transmitter="fake-transmitter",
        decode_latent_mesh_fn=fake_decode,
    )
    assert len(decode_calls) == 1
    assert getattr(decode_calls[0], "shape") == (1024,)

    # 2. Unbatched 1D FakeTensor of shape (1024,) - must NOT be unwrapped to scalar
    decode_calls.clear()
    unbatched_latent = FakeTensor(np.zeros(1024))
    adapter.decode_mesh(
        latent=unbatched_latent,
        transmitter="fake-transmitter",
        decode_latent_mesh_fn=fake_decode,
    )
    assert len(decode_calls) == 1
    assert getattr(decode_calls[0], "shape") == (1024,)

    # 3. Single-item tuple
    decode_calls.clear()
    tuple_latent = ("latent-tuple-item",)
    adapter.decode_mesh(
        latent=tuple_latent,
        transmitter="fake-transmitter",
        decode_latent_mesh_fn=fake_decode,
    )
    assert len(decode_calls) == 1
    assert decode_calls[0] == "latent-tuple-item"


def test_to_trimesh_from_shap_e_mesh():
    adapter = ShapEInferenceAdapter(device="cpu")
    raw = FakeShapEMesh()

    tm = adapter.to_trimesh(raw)

    assert isinstance(tm, trimesh.Trimesh)
    assert len(tm.vertices) == len(raw.verts)
    assert len(tm.faces) == len(raw.faces)


def test_to_trimesh_from_torch_mesh():
    adapter = ShapEInferenceAdapter(device="cpu")
    torch_mesh = FakeTorchMesh()

    tm = adapter.to_trimesh(torch_mesh)

    assert isinstance(tm, trimesh.Trimesh)
    assert len(tm.vertices) > 0
    assert len(tm.faces) > 0


def test_to_trimesh_from_tensor_mesh():
    adapter = ShapEInferenceAdapter(device="cpu")
    tensor_mesh = FakeTensorMesh()

    tm = adapter.to_trimesh(tensor_mesh)

    assert isinstance(tm, trimesh.Trimesh)
    assert len(tm.vertices) > 0
    assert len(tm.faces) > 0


def test_to_trimesh_passes_existing_trimesh():
    adapter = ShapEInferenceAdapter(device="cpu")
    existing = trimesh.creation.box()
    assert adapter.to_trimesh(existing) is existing


def test_to_trimesh_preserves_vertex_channels():
    """Verify valid vertex_channels dict from Shap-E is converted to mesh.visual.vertex_colors."""
    adapter = ShapEInferenceAdapter(device="cpu")
    box = trimesh.creation.box()
    num_verts = len(box.vertices)

    # Red vertex colors in [0.0, 1.0] range
    r = np.ones(num_verts, dtype=np.float32)
    g = np.zeros(num_verts, dtype=np.float32)
    b = np.zeros(num_verts, dtype=np.float32)
    channels = {"R": r, "G": g, "B": b}

    raw = FakeShapEMesh(verts=box.vertices, faces=box.faces, vertex_channels=channels)
    tm = adapter.to_trimesh(raw)

    assert isinstance(tm, trimesh.Trimesh)
    assert tm.visual.kind == "vertex"
    assert tm.visual.vertex_colors.shape == (num_verts, 4)
    # Check that red channel is 255, others 0, alpha 255
    assert (tm.visual.vertex_colors[:, 0] == 255).all()
    assert (tm.visual.vertex_colors[:, 1] == 0).all()
    assert (tm.visual.vertex_colors[:, 2] == 0).all()
    assert (tm.visual.vertex_colors[:, 3] == 255).all()


def test_to_trimesh_preserves_direct_vertex_colors_attribute():
    """Verify valid vertex_colors array on decoded mesh is attached to trimesh."""
    adapter = ShapEInferenceAdapter(device="cpu")
    box = trimesh.creation.box()
    num_verts = len(box.vertices)

    # RGBA uint8 colors
    colors = np.full((num_verts, 4), 180, dtype=np.uint8)
    raw = FakeShapEMesh(verts=box.vertices, faces=box.faces, vertex_colors=colors)
    tm = adapter.to_trimesh(raw)

    assert tm.visual.kind == "vertex"
    assert tm.visual.vertex_colors.shape == (num_verts, 4)
    assert (tm.visual.vertex_colors[:, 0] == 180).all()


def test_to_trimesh_rejects_invalid_vertex_colors_without_fabrication():
    """Verify mismatched, non-finite, or invalid colors are dropped and never fabricated."""
    adapter = ShapEInferenceAdapter(device="cpu")
    box = trimesh.creation.box()
    num_verts = len(box.vertices)

    # Case 1: Length mismatch (num_verts + 2 colors)
    bad_length = np.ones((num_verts + 2, 3), dtype=np.float32)
    mesh_bad_len = FakeShapEMesh(verts=box.vertices, faces=box.faces, vertex_colors=bad_length)
    tm1 = adapter.to_trimesh(mesh_bad_len)
    assert tm1.visual.kind != "vertex"

    # Case 2: Non-finite colors (contains NaN)
    nan_colors = np.ones((num_verts, 3), dtype=np.float32)
    nan_colors[0, 0] = np.nan
    mesh_nan = FakeShapEMesh(verts=box.vertices, faces=box.faces, vertex_colors=nan_colors)
    tm2 = adapter.to_trimesh(mesh_nan)
    assert tm2.visual.kind != "vertex"

    # Case 3: Out-of-bounds float colors (negative)
    oob_colors = np.full((num_verts, 3), -5.0, dtype=np.float32)
    mesh_oob = FakeShapEMesh(verts=box.vertices, faces=box.faces, vertex_colors=oob_colors)
    tm3 = adapter.to_trimesh(mesh_oob)
    assert tm3.visual.kind != "vertex"


# ---------------------------------------------------------------------------
# Validation & error handling tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("invalid_prompt", ["", "   ", None, 12345])
def test_generate_invalid_prompt_raises_value_error(invalid_prompt):
    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(ValueError, match="Prompt must be a non-empty string"):
        adapter.generate(invalid_prompt)


def test_to_trimesh_none_raises_validation_error():
    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(MeshValidationError, match="Decoded mesh is None"):
        adapter.to_trimesh(None)


def test_to_trimesh_missing_attributes_raises_validation_error():
    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(MeshValidationError, match="must provide 'verts'"):
        adapter.to_trimesh(object())


def test_to_trimesh_empty_geometry_raises_validation_error():
    adapter = ShapEInferenceAdapter(device="cpu")
    empty_mesh = FakeShapEMesh(
        verts=np.zeros((0, 3)),
        faces=np.zeros((0, 3)),
    )
    with pytest.raises(MeshValidationError, match="zero vertices"):
        adapter.to_trimesh(empty_mesh)


def test_to_trimesh_invalid_shape_raises_validation_error():
    adapter = ShapEInferenceAdapter(device="cpu")
    bad_shape_mesh = FakeShapEMesh(
        verts=np.zeros((4, 2)),  # 2D coordinates instead of 3D
        faces=np.zeros((2, 3)),
    )
    with pytest.raises(MeshValidationError, match="shape"):
        adapter.to_trimesh(bad_shape_mesh)


def test_validation_fails_on_nan_vertices():
    adapter = ShapEInferenceAdapter(device="cpu")
    nan_verts = np.array([
        [0.0, 0.0, 0.0],
        [1.0, np.nan, 0.0],
        [0.0, 1.0, 0.0],
    ])
    faces = np.array([[0, 1, 2]])
    nan_mesh = FakeShapEMesh(verts=nan_verts, faces=faces)

    with pytest.raises(MeshValidationError, match="non-finite vertex"):
        adapter.generate(
            prompt="a nan box",
            sample_latents_fn=lambda **kw: ["latent"],
            decode_latent_mesh_fn=lambda t, l: nan_mesh,
            components={"model": "m", "transmitter": "t", "diffusion": "d"},
        )


# ---------------------------------------------------------------------------
# Missing dependency handling tests
# ---------------------------------------------------------------------------


def _block_shap_e_imports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate missing shap_e package even when installed in the runtime."""
    targets = {
        name
        for name in list(sys.modules)
        if name == "shap_e" or name.startswith("shap_e.")
    }
    targets.update(
        {
            "shap_e",
            "shap_e.models",
            "shap_e.models.download",
            "shap_e.diffusion",
            "shap_e.diffusion.gaussian_diffusion",
            "shap_e.diffusion.sample",
            "shap_e.util",
            "shap_e.util.notebooks",
        }
    )
    for mod_name in targets:
        monkeypatch.setitem(sys.modules, mod_name, None)


def test_missing_shap_e_raises_import_error_on_load(monkeypatch):
    """When shap_e is not installed, calling real load_models raises clean ImportError."""
    _block_shap_e_imports(monkeypatch)
    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(ImportError, match="Shap-E is not installed"):
        adapter.load_models()


def test_missing_shap_e_raises_import_error_on_sample_latents(monkeypatch):
    _block_shap_e_imports(monkeypatch)
    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(ImportError, match="Shap-E is not installed"):
        adapter.sample_latents(
            prompt="chair",
            model="dummy-model",
            diffusion="dummy-diffusion",
        )


def test_missing_shap_e_raises_import_error_on_decode(monkeypatch):
    _block_shap_e_imports(monkeypatch)
    adapter = ShapEInferenceAdapter(device="cpu")
    with pytest.raises(ImportError, match="Shap-E is not installed"):
        adapter.decode_mesh(
            latent="latent",
            transmitter="dummy-transmitter",
        )


# ---------------------------------------------------------------------------
# Contract compliance & end-to-end integration tests
# ---------------------------------------------------------------------------


def test_generate_and_callable_interface():
    adapter = ShapEInferenceAdapter(device="cpu")

    def mock_sample(**kwargs):
        return ["mock-latent"]

    def mock_decode(transmitter, latent):
        return FakeShapEMesh()

    # Via generate()
    mesh1 = adapter.generate(
        prompt="a stone archway",
        sample_latents_fn=mock_sample,
        decode_latent_mesh_fn=mock_decode,
        components={"model": "m", "transmitter": "t", "diffusion": "d"},
    )
    assert isinstance(mesh1, trimesh.Trimesh)

    # Via __call__()
    mesh2 = adapter(
        prompt="a stone archway",
        sample_latents_fn=mock_sample,
        decode_latent_mesh_fn=mock_decode,
        components={"model": "m", "transmitter": "t", "diffusion": "d"},
    )
    assert isinstance(mesh2, trimesh.Trimesh)


def test_generate_with_model_components_dataclass():
    adapter = ShapEInferenceAdapter(device="cpu")

    comps = ModelComponents(
        text_model="text-model-instance",
        transmitter="transmitter-instance",
        device="cpu",
    )

    captured = {}

    def mock_sample(**kwargs):
        captured["model"] = kwargs["model"]
        return ["mock-latent"]

    def mock_decode(transmitter, latent):
        captured["transmitter"] = transmitter
        return FakeShapEMesh()

    mesh = adapter.generate(
        prompt="a wooden bowl",
        components=comps,
        sample_latents_fn=mock_sample,
        decode_latent_mesh_fn=mock_decode,
        # Supply diffusion so load_models() isn't triggered
        diffusion="diffusion-from-test",
    )

    assert isinstance(mesh, trimesh.Trimesh)
    assert captured["model"] == "text-model-instance"
    assert captured["transmitter"] == "transmitter-instance"


def test_integration_with_text_to_3d_generator(tmp_path):
    """Verify adapter integrates cleanly into TextTo3DGenerator as generation_fn."""
    adapter = ShapEInferenceAdapter(device="cpu")

    # Wire adapter methods with mock implementations to avoid downloads
    adapter._model = "mock-model"
    adapter._transmitter = "mock-transmitter"
    adapter._diffusion = "mock-diffusion"

    class AdapterWrapper:
        """Callable wrapper passing the mock hooks to adapter."""

        def __call__(self, prompt, components):
            return adapter(
                prompt=prompt,
                components=components,
                sample_latents_fn=lambda **kw: ["latent"],
                decode_latent_mesh_fn=lambda t, l: FakeShapEMesh(),
            )

    class MockModelLoader:
        def load_components(self):
            return ModelComponents(
                text_model="mock-model",
                transmitter="mock-transmitter",
                device="cpu",
            )

    manager = ModelManager(device="cpu")
    generator = TextTo3DGenerator(
        model_manager=manager,
        model_loader=MockModelLoader(),
        metadata_directory=tmp_path / "metadata",
        generation_fn=AdapterWrapper(),
    )

    result = generator.generate("A classic table")

    assert result.output_path.exists()
    assert manager.get_status("shap-e") == ModelStatus.READY
    assert result.metadata.prompt == "A classic table"


# ==============================================================================
# Phase B Hardening Tests: Cache Resolution, Inference Config & Auto-Unload
# ==============================================================================


def test_cache_dir_resolution_default(monkeypatch):
    """Verify default cache directory resolves to user-standard ~/.cache/shap_e."""
    monkeypatch.delenv("SHAP_E_CACHE_DIR", raising=False)
    resolved = ShapEInferenceAdapter.resolve_cache_dir()
    expected = (Path.home() / ".cache" / "shap_e").resolve()
    assert resolved == expected


def test_cache_dir_resolution_env_override(monkeypatch, tmp_path):
    """Verify SHAP_E_CACHE_DIR environment variable overrides default cache directory."""
    custom_cache = tmp_path / "custom_shap_e_cache"
    monkeypatch.setenv("SHAP_E_CACHE_DIR", str(custom_cache))

    resolved = ShapEInferenceAdapter.resolve_cache_dir()
    assert resolved == custom_cache.resolve()

    adapter = ShapEInferenceAdapter(device="cpu")
    assert adapter.cache_dir == custom_cache.resolve()


def test_cache_dir_resolution_explicit_argument(monkeypatch, tmp_path):
    """Verify explicit cache_dir argument takes precedence over SHAP_E_CACHE_DIR."""
    env_cache = tmp_path / "env_cache"
    arg_cache = tmp_path / "arg_cache"
    monkeypatch.setenv("SHAP_E_CACHE_DIR", str(env_cache))

    resolved = ShapEInferenceAdapter.resolve_cache_dir(arg_cache)
    assert resolved == arg_cache.resolve()

    adapter = ShapEInferenceAdapter(device="cpu", cache_dir=arg_cache)
    assert adapter.cache_dir == arg_cache.resolve()


def test_load_models_passes_cache_dir_to_supporting_loaders(tmp_path):
    """Verify load_models passes resolved cache_dir to loader callables supporting it."""
    custom_cache = tmp_path / "model_weights"
    adapter = ShapEInferenceAdapter(device="cpu", cache_dir=custom_cache)

    captured_kwargs = {}

    def mock_load_model(name, device, **kwargs):
        captured_kwargs[name] = kwargs
        return f"model-{name}"

    def mock_load_config(name, **kwargs):
        captured_kwargs[f"config-{name}"] = kwargs
        return {"name": name}

    def mock_diff_from_config(cfg):
        return f"diff-{cfg['name']}"

    result = adapter.load_models(
        load_model_fn=mock_load_model,
        load_config_fn=mock_load_config,
        diffusion_from_config_fn=mock_diff_from_config,
    )

    assert result["cache_dir"] == custom_cache.resolve()
    assert captured_kwargs["transmitter"].get("cache_dir") == str(custom_cache.resolve())
    assert captured_kwargs["text300M"].get("cache_dir") == str(custom_cache.resolve())
    assert captured_kwargs["config-diffusion"].get("cache_dir") == str(custom_cache.resolve())


def test_inference_config_defaults(monkeypatch):
    """Verify default values for device, guidance_scale, karras_steps, and auto_unload."""
    monkeypatch.delenv("POLYGEN_SHAP_E_DEVICE", raising=False)
    monkeypatch.delenv("POLYGEN_SHAP_E_STEPS", raising=False)
    monkeypatch.delenv("POLYGEN_SHAP_E_GUIDANCE_SCALE", raising=False)
    monkeypatch.delenv("POLYGEN_SHAP_E_AUTO_UNLOAD", raising=False)

    adapter = ShapEInferenceAdapter()
    assert adapter.guidance_scale == 15.0
    assert adapter.karras_steps == 64
    assert adapter.auto_unload is False
    assert adapter.device in ("cpu", "cuda")


def test_inference_config_env_overrides(monkeypatch):
    """Verify environment variables correctly override inference settings."""
    monkeypatch.setenv("POLYGEN_SHAP_E_DEVICE", "cpu")
    monkeypatch.setenv("POLYGEN_SHAP_E_STEPS", "32")
    monkeypatch.setenv("POLYGEN_SHAP_E_GUIDANCE_SCALE", "12.5")
    monkeypatch.setenv("POLYGEN_SHAP_E_AUTO_UNLOAD", "true")

    adapter = ShapEInferenceAdapter()
    assert adapter.device == "cpu"
    assert adapter.karras_steps == 32
    assert adapter.guidance_scale == 12.5
    assert adapter.auto_unload is True


def test_inference_config_explicit_overrides_env(monkeypatch):
    """Verify constructor arguments take precedence over environment variables."""
    monkeypatch.setenv("POLYGEN_SHAP_E_DEVICE", "cpu")
    monkeypatch.setenv("POLYGEN_SHAP_E_STEPS", "32")
    monkeypatch.setenv("POLYGEN_SHAP_E_GUIDANCE_SCALE", "12.5")
    monkeypatch.setenv("POLYGEN_SHAP_E_AUTO_UNLOAD", "false")

    adapter = ShapEInferenceAdapter(
        device="cpu",
        karras_steps=16,
        guidance_scale=8.0,
        auto_unload=True,
    )
    assert adapter.karras_steps == 16
    assert adapter.guidance_scale == 8.0
    assert adapter.auto_unload is True


def test_inference_config_invalid_values(monkeypatch):
    """Verify safe validation and errors for invalid device, steps, or scale."""
    # Invalid device
    with pytest.raises(ValueError, match="Invalid device"):
        ShapEInferenceAdapter(device="tpu")

    # Invalid steps (negative or non-integer)
    with pytest.raises(ValueError, match="Invalid karras_steps"):
        ShapEInferenceAdapter(karras_steps=0)

    with pytest.raises(ValueError, match="Invalid karras_steps"):
        ShapEInferenceAdapter(karras_steps=-10)

    # Invalid guidance scale (negative)
    with pytest.raises(ValueError, match="Invalid guidance_scale"):
        ShapEInferenceAdapter(guidance_scale=-1.0)

    # Invalid env values
    monkeypatch.setenv("POLYGEN_SHAP_E_STEPS", "invalid_number")
    with pytest.raises(ValueError, match="Invalid POLYGEN_SHAP_E_STEPS"):
        ShapEInferenceAdapter(device="cpu")

    monkeypatch.setenv("POLYGEN_SHAP_E_STEPS", "64")
    monkeypatch.setenv("POLYGEN_SHAP_E_GUIDANCE_SCALE", "invalid_float")
    with pytest.raises(ValueError, match="Invalid POLYGEN_SHAP_E_GUIDANCE_SCALE"):
        ShapEInferenceAdapter(device="cpu")


def test_auto_unload_default_preserves_models():
    """Verify default auto_unload=False preserves cached models after generation."""
    adapter = ShapEInferenceAdapter(device="cpu", auto_unload=False)
    adapter._transmitter = "mock-transmitter"
    adapter._model = "mock-model"
    adapter._diffusion = "mock-diffusion"
    assert adapter.is_loaded is True

    mesh = adapter.generate(
        prompt="A wooden chair",
        sample_latents_fn=lambda **kw: ["latent"],
        decode_latent_mesh_fn=lambda t, l: FakeShapEMesh(),
    )
    assert mesh is not None
    # Models must remain cached in memory
    assert adapter.is_loaded is True
    assert adapter._transmitter == "mock-transmitter"


def test_auto_unload_enabled_unloads_after_success():
    """Verify auto_unload=True releases model references on successful generation."""
    adapter = ShapEInferenceAdapter(device="cpu", auto_unload=True)
    adapter._transmitter = "mock-transmitter"
    adapter._model = "mock-model"
    adapter._diffusion = "mock-diffusion"
    assert adapter.is_loaded is True

    mesh = adapter.generate(
        prompt="A smooth pebble",
        sample_latents_fn=lambda **kw: ["latent"],
        decode_latent_mesh_fn=lambda t, l: FakeShapEMesh(),
    )
    assert mesh is not None
    # Models must be unloaded
    assert adapter.is_loaded is False
    assert adapter._transmitter is None
    assert adapter._model is None
    assert adapter._diffusion is None


def test_auto_unload_enabled_unloads_after_failure():
    """Verify auto_unload=True releases model references even when generation fails."""
    adapter = ShapEInferenceAdapter(device="cpu", auto_unload=True)
    adapter._transmitter = "mock-transmitter"
    adapter._model = "mock-model"
    adapter._diffusion = "mock-diffusion"
    assert adapter.is_loaded is True

    def failing_sample(**kw):
        raise RuntimeError("Sampling failure simulation")

    with pytest.raises(RuntimeError, match="Sampling failure simulation"):
        adapter.generate(
            prompt="A crystal orb",
            sample_latents_fn=failing_sample,
        )

    # Models must be unloaded despite failure
    assert adapter.is_loaded is False
    assert adapter._transmitter is None
    assert adapter._model is None
    assert adapter._diffusion is None


def test_auto_unload_subsequent_generation_reloads_cleanly():
    """Verify adapter can perform multiple generations when auto_unload=True by reloading cleanly."""
    adapter = ShapEInferenceAdapter(device="cpu", auto_unload=True)
    load_count = 0

    def mock_load_model(name, device, **kw):
        nonlocal load_count
        load_count += 1
        return f"m-{name}"

    # First generation
    mesh1 = adapter.generate(
        prompt="First asset",
        load_model_fn=mock_load_model,
        load_config_fn=lambda name, **kw: {"name": name},
        diffusion_from_config_fn=lambda cfg: "diff",
        sample_latents_fn=lambda **kw: ["latent"],
        decode_latent_mesh_fn=lambda t, l: FakeShapEMesh(),
    )
    assert mesh1 is not None
    assert adapter.is_loaded is False
    assert load_count == 2  # transmitter + text300M

    # Second generation reloads cleanly without state corruption
    mesh2 = adapter.generate(
        prompt="Second asset",
        load_model_fn=mock_load_model,
        load_config_fn=lambda name, **kw: {"name": name},
        diffusion_from_config_fn=lambda cfg: "diff",
        sample_latents_fn=lambda **kw: ["latent"],
        decode_latent_mesh_fn=lambda t, l: FakeShapEMesh(),
    )
    assert mesh2 is not None
    assert adapter.is_loaded is False
    assert load_count == 4  # reloaded cleanly for second job


def test_default_cache_dir_scoped_and_restored_on_success(tmp_path):
    """Verify shap_e default_cache_dir is temporarily scoped during loading and restored on success."""
    import types
    orig_fn = lambda: "/orig/path"
    fake_mod = types.SimpleNamespace(default_cache_dir=orig_fn)

    captured_cache_during_call = None

    def mock_load_model(name, device, **kw):
        nonlocal captured_cache_during_call
        captured_cache_during_call = fake_mod.default_cache_dir()
        return f"model-{name}"

    adapter = ShapEInferenceAdapter(device="cpu", cache_dir=tmp_path / "custom")
    adapter.load_models(
        load_model_fn=mock_load_model,
        load_config_fn=lambda name, **kw: {"name": name},
        diffusion_from_config_fn=lambda cfg: "diff",
        download_module=fake_mod,
    )

    # During call, default_cache_dir must reflect resolved cache_dir
    assert captured_cache_during_call == str((tmp_path / "custom").resolve())
    # After call, default_cache_dir must be restored to orig_fn
    assert fake_mod.default_cache_dir is orig_fn


def test_default_cache_dir_restored_on_failure(tmp_path):
    """Verify shap_e default_cache_dir is restored even if model loading raises an exception."""
    import types
    orig_fn = lambda: "/orig/path"
    fake_mod = types.SimpleNamespace(default_cache_dir=orig_fn)

    def failing_load_model(name, device, **kw):
        raise RuntimeError("Load failure simulation")

    adapter = ShapEInferenceAdapter(device="cpu", cache_dir=tmp_path / "custom")
    with pytest.raises(RuntimeError, match="Failed to load Shap-E model components"):
        adapter.load_models(
            load_model_fn=failing_load_model,
            load_config_fn=lambda name, **kw: {"name": name},
            diffusion_from_config_fn=lambda cfg: "diff",
            download_module=fake_mod,
        )

    # After exception, default_cache_dir must be restored to orig_fn
    assert fake_mod.default_cache_dir is orig_fn
