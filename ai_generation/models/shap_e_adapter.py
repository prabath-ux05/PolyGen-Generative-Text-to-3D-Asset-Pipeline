"""Isolated Shap-E inference adapter for text-to-3D mesh generation.

Provides prompt-conditioned latent diffusion sampling, mesh decoding,
trimesh conversion, geometry validation, and model lifecycle management.
Follows the generation_fn(prompt, components) contract and uses lazy
imports so the rest of the project and test suite run without shap-e installed.
"""

import inspect
import os
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union
import numpy as np
import trimesh

from ai_generation.generation_validator import MeshValidator, MeshValidationError


class ShapEInferenceAdapter:
    """Inference adapter for OpenAI's Shap-E text-to-3D model.

    Manages model loading and caching, latent diffusion sampling,
    mesh decoding via the transmitter, and conversion to validated
    trimesh.Trimesh geometry.
    """

    ADAPTER_NAME: str = "shap_e_inference_adapter"
    IS_SYNTHETIC: bool = False

    DEFAULT_GUIDANCE_SCALE: float = 15.0
    DEFAULT_KARRAS_STEPS: int = 64
    DEFAULT_AUTO_UNLOAD: bool = False

    def __init__(
        self,
        device: Optional[str] = None,
        guidance_scale: Optional[float] = None,
        karras_steps: Optional[int] = None,
        mesh_validator: Optional[MeshValidator] = None,
        cache_dir: Optional[Union[str, Path]] = None,
        auto_unload: Optional[bool] = None,
    ):
        """Initialize the Shap-E inference adapter.

        Args:
            device: Compute device ('cpu', 'cuda', 'cuda:X', or None for auto-detect / env override).
            guidance_scale: Classifier-free guidance scale (default 15.0 or env override).
            karras_steps: Number of diffusion sampling steps (default 64 or env override).
            mesh_validator: Optional custom MeshValidator instance.
            cache_dir: Optional cache directory for model checkpoints (defaults to SHAP_E_CACHE_DIR or ~/.cache/shap_e).
            auto_unload: If True, release model references and CUDA cache after generation (default False).
        """
        self.device = self._resolve_device(device)
        self.guidance_scale = self._resolve_guidance_scale(guidance_scale)
        self.karras_steps = self._resolve_karras_steps(karras_steps)
        self.mesh_validator = mesh_validator or MeshValidator()
        self.cache_dir = self.resolve_cache_dir(cache_dir)
        self.auto_unload = self._resolve_auto_unload(auto_unload)

        # Model component cache
        self._transmitter: Optional[Any] = None
        self._model: Optional[Any] = None
        self._diffusion: Optional[Any] = None

    @classmethod
    def resolve_cache_dir(cls, cache_dir: Optional[Union[str, Path]] = None) -> Path:
        """Resolve the directory used to cache Shap-E model checkpoints.

        Precedence:
            1. Explicit cache_dir parameter (if non-empty).
            2. SHAP_E_CACHE_DIR environment variable (if set and non-empty).
            3. Platform-standard user cache default: ~/.cache/shap_e.
        """
        if cache_dir is not None and str(cache_dir).strip():
            return Path(cache_dir).expanduser().resolve()

        env_cache = os.getenv("SHAP_E_CACHE_DIR")
        if env_cache is not None and env_cache.strip():
            return Path(env_cache.strip()).expanduser().resolve()

        return (Path.home() / ".cache" / "shap_e").resolve()

    @staticmethod
    def detect_device() -> str:
        """Detect best available compute device (CUDA if available, else CPU)."""
        try:
            import torch

            if torch.cuda.is_available():
                return "cuda"
        except (ImportError, Exception):
            pass
        return "cpu"

    @classmethod
    def _resolve_device(cls, device: Optional[str] = None) -> str:
        """Validate and resolve device string from argument or environment."""
        target_device = device
        if target_device is None or target_device == "auto":
            env_device = os.getenv("POLYGEN_SHAP_E_DEVICE")
            if env_device and env_device.strip() and env_device.strip().lower() != "auto":
                target_device = env_device.strip()
            else:
                return cls.detect_device()

        device_clean = str(target_device).strip().lower()
        if device_clean != "cpu" and not device_clean.startswith("cuda"):
            raise ValueError(
                f"Invalid device '{target_device}'. Must be 'cpu', 'cuda', or start with 'cuda:'."
            )
        return device_clean

    @classmethod
    def _resolve_karras_steps(cls, karras_steps: Optional[int] = None) -> int:
        """Resolve and validate karras diffusion steps from argument or environment."""
        steps = karras_steps
        if steps is None:
            env_steps = os.getenv("POLYGEN_SHAP_E_STEPS")
            if env_steps and env_steps.strip():
                try:
                    steps = int(env_steps.strip())
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid POLYGEN_SHAP_E_STEPS '{env_steps}'. Must be a positive integer."
                    ) from exc
            else:
                steps = cls.DEFAULT_KARRAS_STEPS

        try:
            steps_int = int(steps)
        except (ValueError, TypeError) as exc:
            raise ValueError(
                f"Invalid karras_steps '{steps}'. Must be a positive integer."
            ) from exc

        if steps_int <= 0:
            raise ValueError(
                f"Invalid karras_steps '{steps}'. Must be greater than 0."
            )
        return steps_int

    @classmethod
    def _resolve_guidance_scale(cls, guidance_scale: Optional[float] = None) -> float:
        """Resolve and validate classifier-free guidance scale from argument or environment."""
        scale = guidance_scale
        if scale is None:
            env_scale = os.getenv("POLYGEN_SHAP_E_GUIDANCE_SCALE")
            if env_scale and env_scale.strip():
                try:
                    scale = float(env_scale.strip())
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid POLYGEN_SHAP_E_GUIDANCE_SCALE '{env_scale}'. Must be a non-negative float."
                    ) from exc
            else:
                scale = cls.DEFAULT_GUIDANCE_SCALE

        try:
            scale_float = float(scale)
        except (ValueError, TypeError) as exc:
            raise ValueError(
                f"Invalid guidance_scale '{scale}'. Must be a non-negative float."
            ) from exc

        if scale_float < 0.0:
            raise ValueError(
                f"Invalid guidance_scale '{scale}'. Must be non-negative (>= 0.0)."
            )
        return scale_float

    @classmethod
    def _resolve_auto_unload(cls, auto_unload: Optional[bool] = None) -> bool:
        """Resolve auto_unload setting from argument or environment."""
        if auto_unload is not None:
            return bool(auto_unload)
        env_val = os.getenv("POLYGEN_SHAP_E_AUTO_UNLOAD")
        if env_val is not None:
            return env_val.strip().lower() in ("1", "true", "yes", "on")
        return cls.DEFAULT_AUTO_UNLOAD

    @staticmethod
    def _call_loader_fn(fn: Callable, *args: Any, **kwargs: Any) -> Any:
        """Call a loader function, passing keyword arguments only if accepted or if fn accepts **kwargs."""
        try:
            sig = inspect.signature(fn)
            params = sig.parameters
            has_var_kw = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
            )
            if has_var_kw:
                return fn(*args, **kwargs)
            filtered = {k: v for k, v in kwargs.items() if k in params}
            return fn(*args, **filtered)
        except (ValueError, TypeError):
            try:
                return fn(*args, **kwargs)
            except TypeError:
                return fn(*args)

    @property
    def is_loaded(self) -> bool:
        """Check whether all required model components are loaded."""
        return (
            self._transmitter is not None
            and self._model is not None
            and self._diffusion is not None
        )

    def load_models(
        self,
        load_model_fn: Optional[Callable] = None,
        load_config_fn: Optional[Callable] = None,
        diffusion_from_config_fn: Optional[Callable] = None,
        cache_dir: Optional[Union[str, Path]] = None,
        download_module: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Load and cache the Shap-E model components.

        Reuses already loaded models if available. Supports custom loader
        callables for unit testing and dependency injection.

        Returns:
            Dict containing transmitter, model, and diffusion components.

        Raises:
            ImportError: If shap-e is not installed.
            RuntimeError: If model loading fails.
        """
        active_cache_dir = (
            self.resolve_cache_dir(cache_dir)
            if cache_dir is not None
            else self.cache_dir
        )
        cache_dir_str = str(active_cache_dir)

        if self.is_loaded:
            return {
                "transmitter": self._transmitter,
                "model": self._model,
                "diffusion": self._diffusion,
                "device": self.device,
                "cache_dir": active_cache_dir,
            }

        # Resolve loader functions (lazy import if not injected)
        real_download_mod = None
        if (
            load_model_fn is None
            or load_config_fn is None
            or diffusion_from_config_fn is None
        ):
            try:
                import shap_e.models.download as real_download_mod
                from shap_e.models.download import (
                    load_model as real_load_model,
                    load_config as real_load_config,
                )
                from shap_e.diffusion.gaussian_diffusion import (
                    diffusion_from_config as real_diffusion_from_config,
                )

                load_model_fn = load_model_fn or real_load_model
                load_config_fn = load_config_fn or real_load_config
                diffusion_from_config_fn = (
                    diffusion_from_config_fn or real_diffusion_from_config
                )
            except ImportError as exc:
                raise ImportError(
                    "Shap-E is not installed. Please install the shap-e package "
                    "before loading model weights."
                ) from exc

        download_mod = download_module or real_download_mod
        if download_mod is None:
            import sys
            download_mod = sys.modules.get("shap_e.models.download")

        orig_default_cache_dir = None
        if download_mod is not None and hasattr(download_mod, "default_cache_dir"):
            orig_default_cache_dir = getattr(download_mod, "default_cache_dir", None)
            try:
                download_mod.default_cache_dir = lambda: cache_dir_str
            except Exception:
                orig_default_cache_dir = None

        try:
            transmitter = self._call_loader_fn(
                load_model_fn,
                "transmitter",
                device=self.device,
                cache_dir=cache_dir_str,
            )
            model = self._call_loader_fn(
                load_model_fn,
                "text300M",
                device=self.device,
                cache_dir=cache_dir_str,
            )
            diff_config = self._call_loader_fn(
                load_config_fn,
                "diffusion",
                cache_dir=cache_dir_str,
            )
            diffusion = diffusion_from_config_fn(diff_config)

            self._transmitter = transmitter
            self._model = model
            self._diffusion = diffusion

            return {
                "transmitter": self._transmitter,
                "model": self._model,
                "diffusion": self._diffusion,
                "device": self.device,
                "cache_dir": active_cache_dir,
            }
        except Exception as exc:
            self.unload()
            raise RuntimeError(
                f"Failed to load Shap-E model components: {exc}"
            ) from exc
        finally:
            if orig_default_cache_dir is not None and download_mod is not None:
                try:
                    download_mod.default_cache_dir = orig_default_cache_dir
                except Exception:
                    pass

    def unload(self) -> None:
        """Release loaded model components and clear GPU cache if applicable."""
        self._transmitter = None
        self._model = None
        self._diffusion = None

        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except (ImportError, Exception):
            pass

    def sample_latents(
        self,
        prompt: str,
        model: Optional[Any] = None,
        diffusion: Optional[Any] = None,
        batch_size: int = 1,
        guidance_scale: Optional[float] = None,
        karras_steps: Optional[int] = None,
        sample_latents_fn: Optional[Callable] = None,
    ) -> Any:
        """Sample 3D latents conditioned on the input text prompt.

        Args:
            prompt: Text prompt describing the 3D asset.
            model: Optional diffusion model (defaults to cached model).
            diffusion: Optional diffusion sampler (defaults to cached diffusion).
            batch_size: Number of latent samples to generate (default 1).
            guidance_scale: Guidance scale (defaults to instance setting).
            karras_steps: Sampling steps (defaults to instance setting).
            sample_latents_fn: Optional custom sample_latents function for testing.

        Returns:
            Sampled latent or collection of latents.
        """
        active_model = model or self._model
        active_diffusion = diffusion or self._diffusion

        if active_model is None or active_diffusion is None:
            models = self.load_models()
            active_model = active_model or models["model"]
            active_diffusion = active_diffusion or models["diffusion"]

        scale = self.guidance_scale if guidance_scale is None else float(guidance_scale)
        steps = self.karras_steps if karras_steps is None else int(karras_steps)

        if sample_latents_fn is None:
            try:
                from shap_e.diffusion.sample import sample_latents as real_sample_latents

                sample_latents_fn = real_sample_latents
            except ImportError as exc:
                raise ImportError(
                    "Shap-E is not installed. Please install the shap-e package "
                    "to sample latents."
                ) from exc

        try:
            use_fp16 = self.device != "cpu"
            torch_device = None
            try:
                import torch

                torch_device = torch.device(self.device)
            except Exception:
                pass

            latents = sample_latents_fn(
                batch_size=batch_size,
                model=active_model,
                diffusion=active_diffusion,
                guidance_scale=scale,
                model_kwargs=dict(texts=[prompt]),
                progress=False,
                clip_denoised=True,
                use_fp16=use_fp16,
                use_karras=True,
                karras_steps=steps,
                sigma_min=1e-3,
                sigma_max=160,
                s_churn=0,
                device=torch_device,
            )
            return latents
        except Exception as exc:
            # Check specifically for CUDA OutOfMemoryError
            is_cuda_oom = False
            try:
                import torch

                if hasattr(torch.cuda, "OutOfMemoryError") and isinstance(
                    exc, torch.cuda.OutOfMemoryError
                ):
                    is_cuda_oom = True
            except (ImportError, Exception):
                pass

            if not is_cuda_oom:
                exc_type_name = type(exc).__name__
                exc_msg = str(exc).lower()
                if "outofmemoryerror" in exc_type_name.lower() or (
                    "out of memory" in exc_msg
                    and ("cuda" in exc_msg or "gpu" in exc_msg)
                ):
                    is_cuda_oom = True

            if is_cuda_oom:
                try:
                    self.unload()
                except Exception:
                    pass

                raise RuntimeError(
                    "CUDA out of memory during Shap-E diffusion sampling. "
                    "Try reducing prompt complexity, lowering karras_steps, or switching to CPU device."
                ) from exc

            raise RuntimeError(
                f"Failed to sample Shap-E latents: {exc}"
            ) from exc

    def decode_mesh(
        self,
        latent: Any,
        transmitter: Optional[Any] = None,
        decode_latent_mesh_fn: Optional[Callable] = None,
    ) -> Any:
        """Decode a latent representation into a Shap-E mesh.

        Args:
            latent: Latent representation from sample_latents.
            transmitter: Optional transmitter model (defaults to cached transmitter).
            decode_latent_mesh_fn: Optional custom decode function for testing.

        Returns:
            Decoded Shap-E mesh object (typically TorchMesh or TriMesh).
        """
        active_transmitter = transmitter or self._transmitter
        if active_transmitter is None:
            models = self.load_models()
            active_transmitter = models["transmitter"]

        # Support single latent passed from batch (list, tuple, or batched tensor)
        single_latent = latent
        if isinstance(latent, (list, tuple)) and len(latent) > 0:
            single_latent = latent[0]
        elif hasattr(latent, "shape") and hasattr(latent, "__getitem__"):
            shape = getattr(latent, "shape", ())
            if len(shape) >= 2 and shape[0] == 1:
                single_latent = latent[0]

        if decode_latent_mesh_fn is not None:
            try:
                raw = decode_latent_mesh_fn(active_transmitter, single_latent)
                if hasattr(raw, "tri_mesh") and callable(raw.tri_mesh):
                    return raw.tri_mesh()
                return raw
            except Exception as exc:
                raise RuntimeError(f"Failed to decode mesh: {exc}") from exc

        # Check if transmitter has direct decode method
        if hasattr(active_transmitter, "decode_to_mesh"):
            try:
                raw = active_transmitter.decode_to_mesh(single_latent)
                if hasattr(raw, "tri_mesh") and callable(raw.tri_mesh):
                    return raw.tri_mesh()
                return raw
            except Exception as exc:
                raise RuntimeError(f"Failed to decode mesh: {exc}") from exc

        # Fallback to standard shap_e utility
        try:
            from shap_e.util.notebooks import decode_latent_mesh as real_decode

            raw = real_decode(active_transmitter, single_latent)
            if hasattr(raw, "tri_mesh") and callable(raw.tri_mesh):
                return raw.tri_mesh()
            return raw
        except ImportError as exc:
            raise ImportError(
                "Shap-E is not installed. Please install the shap-e package "
                "to decode meshes."
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Failed to decode mesh: {exc}") from exc

    def to_trimesh(self, decoded_mesh: Any) -> trimesh.Trimesh:
        """Convert a decoded Shap-E mesh into a trimesh.Trimesh object.

        Args:
            decoded_mesh: Mesh object with verts and faces attributes,
                          TorchMesh with tri_mesh() method,
                          or existing trimesh.Trimesh.

        Returns:
            trimesh.Trimesh geometry.

        Raises:
            MeshValidationError: If the mesh data is invalid or cannot be converted.
        """
        if isinstance(decoded_mesh, trimesh.Trimesh):
            return decoded_mesh

        if decoded_mesh is None:
            raise MeshValidationError("Decoded mesh is None")

        # Unwrap if TorchMesh object with tri_mesh() method
        source_mesh = decoded_mesh
        if hasattr(decoded_mesh, "tri_mesh") and callable(decoded_mesh.tri_mesh):
            decoded_mesh = decoded_mesh.tri_mesh()

        verts = getattr(
            decoded_mesh, "verts", getattr(decoded_mesh, "vertices", None)
        )
        faces = getattr(decoded_mesh, "faces", None)

        if verts is None or faces is None:
            raise MeshValidationError(
                "Decoded mesh must provide 'verts' (or 'vertices') and 'faces' attributes"
            )

        # Convert torch Tensor to numpy array if applicable
        if hasattr(verts, "detach"):
            verts = verts.detach().cpu().numpy()
        elif not isinstance(verts, np.ndarray):
            verts = np.asarray(verts)

        if hasattr(faces, "detach"):
            faces = faces.detach().cpu().numpy()
        elif not isinstance(faces, np.ndarray):
            faces = np.asarray(faces)

        if verts.ndim != 2 or verts.shape[1] != 3:
            raise MeshValidationError(
                f"Vertex array must have shape (N, 3), got shape {verts.shape}"
            )

        if faces.ndim != 2 or faces.shape[1] != 3:
            raise MeshValidationError(
                f"Faces array must have shape (M, 3), got shape {faces.shape}"
            )

        if len(verts) == 0:
            raise MeshValidationError("Decoded mesh has zero vertices")

        if len(faces) == 0:
            raise MeshValidationError("Decoded mesh has zero faces")

        try:
            mesh = trimesh.Trimesh(
                vertices=verts.astype(np.float64),
                faces=faces.astype(np.int64),
                process=False,
            )
        except Exception as exc:
            raise MeshValidationError(
                f"Failed to construct trimesh.Trimesh: {exc}"
            ) from exc

        # Attach valid vertex colors if available from decoded mesh
        vertex_colors = self._extract_vertex_colors(decoded_mesh, len(verts))
        if vertex_colors is None and source_mesh is not decoded_mesh:
            vertex_colors = self._extract_vertex_colors(source_mesh, len(verts))

        if vertex_colors is not None:
            try:
                mesh.visual.vertex_colors = vertex_colors
            except Exception:
                pass

        return mesh

    @staticmethod
    def _extract_vertex_colors(
        mesh_obj: Any, num_vertices: int
    ) -> Optional[np.ndarray]:
        """Extract and validate vertex colors from decoded mesh if present."""
        if mesh_obj is None:
            return None

        raw_colors = None

        # Check Shap-E vertex_channels dict
        channels = getattr(mesh_obj, "vertex_channels", None)
        if (
            isinstance(channels, dict)
            and "R" in channels
            and "G" in channels
            and "B" in channels
        ):
            try:
                r = (
                    channels["R"].detach().cpu().numpy()
                    if hasattr(channels["R"], "detach")
                    else np.asarray(channels["R"])
                )
                g = (
                    channels["G"].detach().cpu().numpy()
                    if hasattr(channels["G"], "detach")
                    else np.asarray(channels["G"])
                )
                b = (
                    channels["B"].detach().cpu().numpy()
                    if hasattr(channels["B"], "detach")
                    else np.asarray(channels["B"])
                )
                if r.ndim == 1 and g.ndim == 1 and b.ndim == 1:
                    raw_colors = np.column_stack([r, g, b])
            except Exception:
                raw_colors = None

        # Fallback to direct vertex_colors or colors attributes
        if raw_colors is None:
            for attr in ("vertex_colors", "colors"):
                val = getattr(mesh_obj, attr, None)
                if val is not None:
                    try:
                        raw_colors = (
                            val.detach().cpu().numpy()
                            if hasattr(val, "detach")
                            else np.asarray(val)
                        )
                        break
                    except Exception:
                        raw_colors = None

        if raw_colors is None:
            return None

        # Validation: Must be 2D array of shape (N, 3) or (N, 4)
        if not isinstance(raw_colors, np.ndarray) or raw_colors.ndim != 2:
            return None

        if raw_colors.shape[0] != num_vertices:
            return None

        if raw_colors.shape[1] not in (3, 4):
            return None

        # Must be finite
        if not np.isfinite(raw_colors).all():
            return None

        # Normalize/convert values:
        # If float in [0.0, 1.0], scale to [0, 255] uint8
        # If already [0, 255] integer or float, convert to uint8
        try:
            if np.issubdtype(raw_colors.dtype, np.floating):
                min_val = float(np.min(raw_colors))
                max_val = float(np.max(raw_colors))
                if min_val >= 0.0 and max_val <= 1.0:
                    return np.clip(
                        np.round(raw_colors * 255.0), 0, 255
                    ).astype(np.uint8)
                elif min_val >= 0.0 and max_val <= 255.0:
                    return np.clip(
                        np.round(raw_colors), 0, 255
                    ).astype(np.uint8)
                else:
                    return None
            elif np.issubdtype(raw_colors.dtype, np.integer):
                min_val = int(np.min(raw_colors))
                max_val = int(np.max(raw_colors))
                if min_val >= 0 and max_val <= 255:
                    return raw_colors.astype(np.uint8)
                else:
                    return None
            else:
                return None
        except Exception:
            return None

    def validate_mesh(self, mesh: trimesh.Trimesh) -> Any:
        """Validate the resulting trimesh using MeshValidator.

        Raises:
            MeshValidationError: If geometry validation fails.
        """
        return self.mesh_validator.validate_or_raise(mesh)

    def _resolve_components(
        self, components: Optional[Any]
    ) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
        """Extract transmitter, text_model, and diffusion from components if provided."""
        if components is None:
            return None, None, None

        transmitter = None
        model = None
        diffusion = None

        if hasattr(components, "transmitter"):
            transmitter = components.transmitter
        elif isinstance(components, dict):
            transmitter = components.get("transmitter")

        if hasattr(components, "text_model"):
            model = components.text_model
        elif hasattr(components, "model"):
            model = components.model
        elif isinstance(components, dict):
            model = components.get("text_model") or components.get("model")

        if hasattr(components, "diffusion"):
            diffusion = components.diffusion
        elif isinstance(components, dict):
            diffusion = components.get("diffusion")

        return transmitter, model, diffusion

    def generate(
        self,
        prompt: str,
        components: Optional[Any] = None,
        **kwargs: Any,
    ) -> trimesh.Trimesh:
        """Generate a validated 3D mesh from a text prompt.

        Follows the generation_fn(prompt, components) contract.

        Args:
            prompt: Text prompt describing the 3D asset.
            components: Optional pre-loaded ModelComponents or dict.
            **kwargs: Additional parameters (guidance_scale, karras_steps, custom hooks).

        Returns:
            Validated trimesh.Trimesh object.

        Raises:
            ValueError: If prompt is empty or invalid.
            ImportError: If shap-e is required but not installed.
            RuntimeError: If latent sampling or mesh decoding fails.
            MeshValidationError: If the produced mesh fails quality validation.
        """
        if not prompt or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("Prompt must be a non-empty string.")

        cleaned_prompt = prompt.strip()
        should_auto_unload = bool(kwargs.get("auto_unload", self.auto_unload))

        try:
            # Extract pre-loaded components if supplied
            c_transmitter, c_model, c_diffusion = self._resolve_components(components)

            # Ensure required models are available
            active_transmitter = (
                c_transmitter or kwargs.get("transmitter") or self._transmitter
            )
            active_model = c_model or kwargs.get("model") or self._model
            active_diffusion = (
                c_diffusion or kwargs.get("diffusion") or self._diffusion
            )

            if (
                active_transmitter is None
                or active_model is None
                or active_diffusion is None
            ):
                loaded = self.load_models(
                    load_model_fn=kwargs.get("load_model_fn"),
                    load_config_fn=kwargs.get("load_config_fn"),
                    diffusion_from_config_fn=kwargs.get("diffusion_from_config_fn"),
                    cache_dir=kwargs.get("cache_dir", self.cache_dir),
                    download_module=kwargs.get("download_module"),
                )
                active_transmitter = active_transmitter or loaded["transmitter"]
                active_model = active_model or loaded["model"]
                active_diffusion = active_diffusion or loaded["diffusion"]

            # Sample latents
            sample_latents_fn = kwargs.get("sample_latents_fn")
            guidance_scale = kwargs.get("guidance_scale", self.guidance_scale)
            karras_steps = kwargs.get("karras_steps", self.karras_steps)

            latents = self.sample_latents(
                prompt=cleaned_prompt,
                model=active_model,
                diffusion=active_diffusion,
                batch_size=1,
                guidance_scale=guidance_scale,
                karras_steps=karras_steps,
                sample_latents_fn=sample_latents_fn,
            )

            # Decode mesh
            decode_latent_mesh_fn = kwargs.get("decode_latent_mesh_fn")
            raw_mesh = self.decode_mesh(
                latent=latents,
                transmitter=active_transmitter,
                decode_latent_mesh_fn=decode_latent_mesh_fn,
            )

            # Convert to trimesh
            mesh = self.to_trimesh(raw_mesh)

            # Validate geometry
            self.validate_mesh(mesh)

            return mesh
        finally:
            if should_auto_unload:
                self.unload()

    def __call__(
        self,
        prompt: str,
        components: Optional[Any] = None,
        **kwargs: Any,
    ) -> trimesh.Trimesh:
        """Allow the adapter instance to be invoked directly as generation_fn."""
        return self.generate(prompt, components, **kwargs)
