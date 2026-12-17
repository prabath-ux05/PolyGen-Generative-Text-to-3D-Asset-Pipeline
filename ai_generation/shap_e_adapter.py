"""Shap-E text-to-3D inference adapter."""

import math
import os
from dataclasses import dataclass
from typing import Any, Callable, Optional

import numpy as np


class ShapEInferenceError(RuntimeError):
    """Raised when Shap-E inference fails."""


@dataclass
class ShapEInferenceConfig:
    """Settings used by the Shap-E inference adapter."""

    device: Optional[str] = None
    batch_size: int = 1
    guidance_scale: float = 15.0
    karras_steps: int = 16
    sigma_min: float = 1e-3
    sigma_max: float = 160.0
    use_karras: bool = True
    clip_denoised: bool = True
    progress: bool = False
    s_churn: float = 0.0

    def __post_init__(self):
        if self.batch_size < 1:
            raise ValueError("batch_size must be at least 1")

        if self.karras_steps < 1:
            raise ValueError("karras_steps must be at least 1")

        numeric_values = {
            "guidance_scale": self.guidance_scale,
            "sigma_min": self.sigma_min,
            "sigma_max": self.sigma_max,
            "s_churn": self.s_churn,
        }

        for name, value in numeric_values.items():
            if not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")

        if self.guidance_scale <= 0:
            raise ValueError("guidance_scale must be positive")

        if self.sigma_min <= 0 or self.sigma_max <= self.sigma_min:
            raise ValueError("Invalid sigma range")

        if self.s_churn < 0:
            raise ValueError("s_churn cannot be negative")

        if self.device is not None:
            self.device = self.device.strip().lower() or None

    @staticmethod
    def _read_bool(name: str, default: bool) -> bool:
        raw = os.getenv(name)

        if raw is None:
            return default

        value = raw.strip().lower()

        if value in {"1", "true", "yes", "on"}:
            return True

        if value in {"0", "false", "no", "off"}:
            return False

        raise ValueError(f"{name} must be a valid boolean")

    @classmethod
    def from_env(cls):
        """Create Shap-E settings from POLYGEN_SHAPE_E_* variables."""

        raw_device = os.getenv("POLYGEN_SHAPE_E_DEVICE", "").strip()

        return cls(
            device=raw_device or None,
            batch_size=int(os.getenv("POLYGEN_SHAPE_E_BATCH_SIZE", "1")),
            guidance_scale=float(
                os.getenv("POLYGEN_SHAPE_E_GUIDANCE_SCALE", "15.0")
            ),
            karras_steps=int(
                os.getenv("POLYGEN_SHAPE_E_KARRAS_STEPS", "16")
            ),
            sigma_min=float(
                os.getenv("POLYGEN_SHAPE_E_SIGMA_MIN", "0.001")
            ),
            sigma_max=float(
                os.getenv("POLYGEN_SHAPE_E_SIGMA_MAX", "160.0")
            ),
            use_karras=cls._read_bool(
                "POLYGEN_SHAPE_E_USE_KARRAS", True
            ),
            clip_denoised=cls._read_bool(
                "POLYGEN_SHAPE_E_CLIP_DENOISED", True
            ),
            progress=cls._read_bool(
                "POLYGEN_SHAPE_E_PROGRESS", False
            ),
            s_churn=float(
                os.getenv("POLYGEN_SHAPE_E_S_CHURN", "0.0")
            ),
        )

    def to_dict(self):
        """Return JSON-friendly inference settings."""
        return {
            "device": self.device or "auto",
            "batch_size": self.batch_size,
            "guidance_scale": self.guidance_scale,
            "karras_steps": self.karras_steps,
            "sigma_min": self.sigma_min,
            "sigma_max": self.sigma_max,
            "use_karras": self.use_karras,
            "clip_denoised": self.clip_denoised,
            "progress": self.progress,
            "s_churn": self.s_churn,
        }


@dataclass
class ShapEComponents:
    """Loaded components required for text-to-3D inference."""

    text_model: Any
    transmitter: Any
    diffusion: Any
    device: Any


class ShapEInferenceAdapter:
    """Connect the PolyGen engine to official Shap-E inference."""

    def __init__(
        self,
        config: Optional[ShapEInferenceConfig] = None,
        backend: Optional[dict] = None,
        mesh_converter: Optional[Callable] = None,
    ):
        self.config = config or ShapEInferenceConfig()
        self._backend = backend
        self._mesh_converter = mesh_converter or self._convert_mesh
        self._components: Optional[ShapEComponents] = None

    @property
    def is_loaded(self) -> bool:
        """Return whether Shap-E components have been loaded."""
        return self._components is not None

    def _load_backend(self) -> dict:
        """Import Shap-E functions only when inference is requested."""
        try:
            import torch
            from shap_e.diffusion.sample import sample_latents
            from shap_e.diffusion.gaussian_diffusion import (
                diffusion_from_config,
            )
            from shap_e.models.download import load_model, load_config
            from shap_e.util.notebooks import decode_latent_mesh

            return {
                "torch": torch,
                "sample_latents": sample_latents,
                "diffusion_from_config": diffusion_from_config,
                "load_model": load_model,
                "load_config": load_config,
                "decode_latent_mesh": decode_latent_mesh,
            }
        except ImportError as exc:
            raise ShapEInferenceError(
                "Shap-E is not installed. Install the official OpenAI "
                "Shap-E repository and its dependencies first."
            ) from exc

    def _resolve_device(self, backend: dict):
        """Select the configured device or detect available hardware."""
        torch = backend["torch"]

        if self.config.device:
            return torch.device(self.config.device)

        device_name = (
            "cuda" if torch.cuda.is_available() else "cpu"
        )
        return torch.device(device_name)

    def load_components(self) -> ShapEComponents:
        """Load and cache the text model, transmitter, and diffusion."""
        if self._components is not None:
            return self._components

        backend = self._backend or self._load_backend()

        try:
            device = self._resolve_device(backend)

            transmitter = backend["load_model"](
                "transmitter",
                device=device,
            )

            text_model = backend["load_model"](
                "text300M",
                device=device,
            )

            diffusion_config = backend["load_config"]("diffusion")
            diffusion = backend["diffusion_from_config"](
                diffusion_config
            )

            self._components = ShapEComponents(
                text_model=text_model,
                transmitter=transmitter,
                diffusion=diffusion,
                device=device,
            )

            return self._components

        except Exception as exc:
            self._components = None
            raise ShapEInferenceError(
                f"Could not load Shap-E components: {exc}"
            ) from exc

    @staticmethod
    def _to_numpy(value):
        """Convert tensor-like mesh values into NumPy arrays."""
        if hasattr(value, "detach"):
            value = value.detach().cpu().numpy()
        return np.asarray(value)

    def _convert_mesh(self, shap_e_mesh):
        """Convert the decoded Shap-E mesh into a Trimesh object."""
        try:
            import trimesh

            vertices = self._to_numpy(shap_e_mesh.verts)
            faces = self._to_numpy(shap_e_mesh.faces)

            return trimesh.Trimesh(
                vertices=vertices,
                faces=faces,
                process=False,
            )
        except Exception as exc:
            raise ShapEInferenceError(
                f"Could not convert generated mesh: {exc}"
            ) from exc

    def generate_mesh(self, prompt: str):
        """Generate one 3D mesh from a text prompt."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("A non-empty text prompt is required")

        backend = self._backend or self._load_backend()

        try:
            components = self.load_components()

            latents = backend["sample_latents"](
                batch_size=self.config.batch_size,
                model=components.text_model,
                diffusion=components.diffusion,
                guidance_scale=self.config.guidance_scale,
                model_kwargs={
                    "texts": [prompt.strip()] * self.config.batch_size
                },
                progress=self.config.progress,
                clip_denoised=self.config.clip_denoised,
                use_fp16=components.device.type == "cuda",
                use_karras=self.config.use_karras,
                karras_steps=self.config.karras_steps,
                sigma_min=self.config.sigma_min,
                sigma_max=self.config.sigma_max,
                s_churn=self.config.s_churn,
            )

            if not latents:
                raise ShapEInferenceError(
                    "Shap-E returned no latent representations"
                )

            decoded = backend["decode_latent_mesh"](
                components.transmitter,
                latents[0],
            )

            shap_e_mesh = decoded.tri_mesh()
            return self._mesh_converter(shap_e_mesh)

        except ShapEInferenceError:
            raise
        except Exception as exc:
            raise ShapEInferenceError(
                f"Text-to-3D inference failed: {exc}"
            ) from exc

    def unload(self) -> None:
        """Release references to loaded model components."""
        self._components = None
"""Re-export ShapEInferenceAdapter from ai_generation.models.shap_e_adapter."""

from ai_generation.models.shap_e_adapter import ShapEInferenceAdapter

__all__ = ["ShapEInferenceAdapter"]
