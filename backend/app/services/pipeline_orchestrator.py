"""Pipeline orchestrator coordinating end-to-end Text-to-3D asset generation."""

import logging
import threading
import time
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

import trimesh

from ai_generation.exporter import MeshExporter
from ai_generation.generation_validator import MeshValidator
from ai_generation.glb_validator import validate_glb_file
from ai_generation.models.remote_3d_base import (
    Remote3DProvider,
    RemoteGenerationStage,
    RemoteProviderConfigError,
    RemoteProviderError,
    RemoteProviderResponseError,
    RemoteProviderTimeoutError,
)
from ai_generation.models.remote_provider_registry import build_remote_3d_provider
from backend.app.schemas.generation import OutputFormat, QualityMode
from backend.app.schemas.generation_job import GenerationJobStatus
from backend.app.services.generation_job_service import (
    GenerationJobService,
    generation_job_service,
)
from backend.app.services.prompt_interpreter import UnsupportedPromptError, interpret_prompt
from backend.app.services.synthetic_adapter import SyntheticGeometryAdapter
from mesh_processing.mesh_inspector import inspect_mesh
from mesh_processing.uv_mapper import generate_uv
from texture_engine.material_builder import build_pbr_material

logger = logging.getLogger(__name__)

DEFAULT_OUTPUT_DIR = Path("artifacts/generated")


class PipelineExecutionError(Exception):
    """Raised when an error occurs during pipeline orchestration."""

    pass


_COMPLEX_PROCEDURAL_CATEGORIES = frozenset(
    {"car", "table", "chair", "spaceship", "castle", "robot"}
)


def verify_exported_glb(
    export_path: Path,
    expected_multi_part: bool = False,
) -> dict[str, Any]:
    """Independently verify that an exported GLB file is valid and non-empty."""
    report = validate_glb_file(
        export_path,
        expected_multi_part=expected_multi_part,
    )
    if not report.valid:
        raise PipelineExecutionError("; ".join(report.errors))

    return {
        "bytes": report.bytes,
        "scenes": report.scenes,
        "nodes": report.nodes,
        "meshes": report.meshes,
        "primitives": report.primitives,
        "materials": report.materials,
        "textures": report.textures,
        "triangles": report.triangles,
        "has_normals": report.has_normals,
        "has_uvs": report.has_uvs,
        "warnings": list(report.warnings),
    }


def sanitize_pipeline_error(exc: Exception) -> str:
    """Convert an internal pipeline exception into a safe, client-facing error message.

    Ensures internal filesystem paths, stack trace artifacts, or sensitive system details
    are not exposed to API clients.
    """
    msg = str(exc)

    if isinstance(exc, (RemoteProviderConfigError, RemoteProviderTimeoutError, RemoteProviderResponseError, RemoteProviderError)):
        return str(exc)

    if isinstance(exc, UnsupportedPromptError):
        return str(exc)

    if isinstance(exc, PipelineExecutionError) and (
        "Exported GLB file" in msg
        or "placeholder primitive" in msg
    ):
        return msg

    if "Only GLB format is supported" in msg or "not yet supported" in msg:
        return "Requested 3D format is not supported for textured pipeline export."

    if "not currently available or configured" in msg or "unsupported" in msg:
        return "The configured generation adapter is unavailable or unsupported."

    from ai_generation.generation_validator import MeshValidationError

    if isinstance(exc, MeshValidationError):
        return "Generated 3D geometry failed mesh quality validation."

    if "CUDA out of memory" in msg or "out of memory" in msg.lower():
        return "3D asset generation ran out of GPU memory. Please try again with a simpler prompt."

    if "Shap-E is not installed" in msg or "not installed" in msg.lower():
        return "The neural generation engine is not available on this server."

    return "An internal error occurred during 3D asset generation."


class GenerationPipelineOrchestrator:
    """Orchestrates end-to-end 3D asset generation across modular pipeline stages."""

    def __init__(
        self,
        job_service: GenerationJobService | None = None,
        output_dir: Path | str | None = None,
        neural_adapter: Any | None = None,
        remote_provider: Remote3DProvider | None = None,
        exporter: Any | None = None,
    ):
        self.job_service = job_service or generation_job_service
        self.output_dir = Path(output_dir or DEFAULT_OUTPUT_DIR)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.mesh_validator = MeshValidator()
        self._exporter: Any | None = exporter
        self._neural_adapter = neural_adapter
        self._remote_provider: Remote3DProvider | None = remote_provider
        self._inference_lock = threading.Lock()

    @property
    def remote_provider(self) -> Remote3DProvider:
        """Lazily initialize and return the configured remote 3D provider."""
        if self._remote_provider is None:
            self._remote_provider = build_remote_3d_provider()
        return self._remote_provider

    @remote_provider.setter
    def remote_provider(self, val: Remote3DProvider | None) -> None:
        self._remote_provider = val

    @property
    def exporter(self) -> Any:
        """Return the mesh exporter, dynamically respecting output_dir or custom exporter."""
        if self._exporter is not None:
            return self._exporter
        return MeshExporter(output_dir=self.output_dir)

    @exporter.setter
    def exporter(self, val: Any) -> None:
        self._exporter = val

    @property
    def neural_adapter(self) -> Any:
        """Lazily initialize and return the neural inference adapter."""
        if self._neural_adapter is None:
            from ai_generation.models.shap_e_adapter import ShapEInferenceAdapter

            self._neural_adapter = ShapEInferenceAdapter()
        return self._neural_adapter

    def run_pipeline(
        self,
        job_id: UUID | str,
        prompt: str,
        output_format: OutputFormat = OutputFormat.GLB,
        adapter_name: str = "synthetic",
        quality_mode: QualityMode | None = None,
    ) -> Path:
        """Execute the end-to-end generation, inspection, UV mapping, material, and export workflow.

        Args:
            job_id: Unique UUID of the generation job.
            prompt: Text prompt describing the target asset.
            output_format: Target 3D file format (defaults to GLB).
            adapter_name: Generation adapter ("synthetic", "neural", or "remote").
            quality_mode: Optional explicit QualityMode ("preview" or "high").

        Returns:
            The Path to the exported 3D asset file.

        Raises:
            PipelineExecutionError: If any pipeline stage fails.
        """
        parsed_id = UUID(str(job_id))

        if adapter_name == "synthetic":
            engine_label = "procedural_preview"
            is_synthetic_flag = True
        elif adapter_name == "neural":
            engine_label = "local_shap_e"
            is_synthetic_flag = False
        elif adapter_name == "remote":
            engine_label = f"remote_{self.remote_provider.provider_name}"
            is_synthetic_flag = False
        else:
            engine_label = None
            is_synthetic_flag = None

        # 1. Transition job to PROCESSING
        try:
            self.job_service.update_job_status(
                job_id=parsed_id,
                new_status=GenerationJobStatus.PROCESSING,
                generation_engine=engine_label,
                is_synthetic=is_synthetic_flag,
                stage_message="Initializing generation pipeline",
            )
        except Exception as exc:
            logger.error(f"Failed to transition job {parsed_id} to PROCESSING: {exc}")
            raise PipelineExecutionError(f"Job state transition failed: {exc}") from exc

        try:
            # 2. Format validation check (Stage 2 supports GLB)
            format_value = (
                output_format.value
                if hasattr(output_format, "value")
                else str(output_format)
            )
            if output_format != OutputFormat.GLB and format_value.lower() != "glb":
                raise PipelineExecutionError(
                    f"Format '{format_value}' is not yet supported for textured pipeline export. "
                    "Only GLB format is supported in this stage."
                )

            t_start = time.perf_counter()

            # Remote high-quality provider path (strictly isolated — zero fallback to synthetic/Shap-E)
            if adapter_name == "remote":
                self.output_dir.mkdir(parents=True, exist_ok=True)
                target_glb_path = (self.output_dir / f"{parsed_id}.glb").resolve()

                def _on_stage(stage: RemoteGenerationStage) -> None:
                    self.job_service.update_job_stage(
                        parsed_id,
                        stage_message=stage.message,
                        generation_engine=engine_label,
                        is_synthetic=False,
                    )

                remote_result = self.remote_provider.generate_glb(
                    prompt=prompt,
                    output_path=target_glb_path,
                    on_stage=_on_stage,
                )
                export_path = Path(remote_result.glb_path)
                glb_stats = verify_exported_glb(export_path, expected_multi_part=False)
                t_end = time.perf_counter()

                logger.info(
                    "Pipeline completed job=%s adapter=remote provider=%s models=%s "
                    "bytes=%d glb_stats=%s stage_timings=%s total_ms=%.1f",
                    parsed_id,
                    remote_result.provider,
                    remote_result.models_used,
                    remote_result.file_size_bytes,
                    glb_stats,
                    remote_result.stage_timings_ms,
                    (t_end - t_start) * 1000.0,
                )

                model_url = f"/api/v1/generations/{parsed_id}/asset"
                self.job_service.update_job_status(
                    job_id=parsed_id,
                    new_status=GenerationJobStatus.COMPLETED,
                    model_url=model_url,
                    generation_engine=engine_label,
                    is_synthetic=False,
                    stage_message="Remote 3D asset verified and ready",
                )
                return export_path

            # 3. Adapter selection (synthetic preview or local experimental Shap-E)
            if adapter_name == "synthetic":
                raw_asset = SyntheticGeometryAdapter.generate_scene(prompt=prompt)
            elif adapter_name == "neural":
                # Strictly serialize neural inference to protect GPU VRAM (RTX 2050 4GB budget)
                with self._inference_lock:
                    if hasattr(self.neural_adapter, "generate") and callable(
                        self.neural_adapter.generate
                    ):
                        raw_asset = self.neural_adapter.generate(prompt=prompt)
                    else:
                        raw_asset = self.neural_adapter(prompt=prompt)
            else:
                raise PipelineExecutionError(
                    f"Adapter '{adapter_name}' is not currently available or configured."
                )

            t_gen = time.perf_counter()

            # 4–7. Geometry validation, inspection, UV projection, and PBR materials
            if isinstance(raw_asset, trimesh.Scene):
                processed_scene = trimesh.Scene()
                total_verts = 0
                total_faces = 0
                t_val_acc = 0.0
                t_insp_acc = 0.0
                t_uv_acc = 0.0
                t_mat_acc = 0.0

                for geom_name, raw_part in raw_asset.geometry.items():
                    tv0 = time.perf_counter()
                    self.mesh_validator.validate_or_raise(raw_part)
                    tv1 = time.perf_counter()
                    t_val_acc += tv1 - tv0

                    _ = inspect_mesh(raw_part)
                    ti1 = time.perf_counter()
                    t_insp_acc += ti1 - tv1

                    uv_part = generate_uv(raw_part)
                    tu1 = time.perf_counter()
                    t_uv_acc += tu1 - ti1

                    part_spec = raw_part.metadata.get("material_spec")
                    if isinstance(part_spec, dict):
                        material = build_pbr_material(
                            name=f"{part_spec.get('name', geom_name)}_{parsed_id.hex[:6]}",
                            base_color_factor=tuple(part_spec["base_color_factor"]),
                            metallic_factor=float(part_spec["metallic_factor"]),
                            roughness_factor=float(part_spec["roughness_factor"]),
                            double_sided=bool(part_spec.get("double_sided", False)),
                        )
                    else:
                        mat_props = (
                            SyntheticGeometryAdapter.resolve_material_properties(prompt)
                            if adapter_name == "synthetic"
                            else {
                                "base_color_factor": (210, 195, 175, 255),
                                "metallic_factor": 0.2,
                                "roughness_factor": 0.6,
                            }
                        )
                        material = build_pbr_material(
                            name=f"PolyGen_{geom_name}_{parsed_id.hex[:6]}",
                            base_color_factor=mat_props["base_color_factor"],
                            metallic_factor=mat_props["metallic_factor"],
                            roughness_factor=mat_props["roughness_factor"],
                            double_sided=False,
                        )
                    uv_part.visual.material = material
                    tm1 = time.perf_counter()
                    t_mat_acc += tm1 - tu1

                    processed_scene.add_geometry(uv_part, node_name=geom_name, geom_name=geom_name)
                    total_verts += len(uv_part.vertices)
                    total_faces += len(uv_part.faces)

                export_target: Any = processed_scene
                t_pre_export = time.perf_counter()
                part_count = len(processed_scene.geometry)
                val_ms = t_val_acc * 1000.0
                insp_ms = t_insp_acc * 1000.0
                uv_ms = t_uv_acc * 1000.0
                mat_ms = t_mat_acc * 1000.0
            else:
                # Single-mesh path (neural inference and backward-compatible mocks)
                self.mesh_validator.validate_or_raise(raw_asset)
                tv1 = time.perf_counter()

                _ = inspect_mesh(raw_asset)
                ti1 = time.perf_counter()

                uv_mesh = generate_uv(raw_asset)
                tu1 = time.perf_counter()

                if adapter_name == "synthetic":
                    mat_props = SyntheticGeometryAdapter.resolve_material_properties(prompt)
                else:
                    mat_props = {
                        "base_color_factor": (210, 195, 175, 255),
                        "metallic_factor": 0.2,
                        "roughness_factor": 0.6,
                    }
                material = build_pbr_material(
                    name=f"PolyGen_Mat_{parsed_id.hex[:8]}",
                    base_color_factor=mat_props["base_color_factor"],
                    metallic_factor=mat_props["metallic_factor"],
                    roughness_factor=mat_props["roughness_factor"],
                    double_sided=False,
                )
                uv_mesh.visual.material = material
                t_pre_export = time.perf_counter()

                export_target = uv_mesh
                part_count = 1
                total_verts = len(uv_mesh.vertices)
                total_faces = len(uv_mesh.faces)
                val_ms = (tv1 - t_gen) * 1000.0
                insp_ms = (ti1 - tv1) * 1000.0
                uv_ms = (tu1 - ti1) * 1000.0
                mat_ms = (t_pre_export - tu1) * 1000.0

            # 8. GLB mesh export
            export_path = self.exporter.export(
                mesh=export_target,
                file_format=format_value.lower(),
                filename=str(parsed_id),
            )

            # 8b. Independently verify the exported GLB before marking job COMPLETED
            if format_value.lower() == "glb":
                parsed_for_check = (
                    interpret_prompt(prompt) if adapter_name == "synthetic" else None
                )
                expect_multi_part = bool(
                    adapter_name == "synthetic"
                    and parsed_for_check is not None
                    and parsed_for_check.category in _COMPLEX_PROCEDURAL_CATEGORIES
                )
                glb_stats = verify_exported_glb(
                    Path(export_path),
                    expected_multi_part=expect_multi_part,
                )
            else:
                glb_stats = None
            t_end = time.perf_counter()

            logger.info(
                "Pipeline completed job=%s adapter=%s parts=%d verts=%d faces=%d glb_stats=%s "
                "gen_ms=%.1f validate_ms=%.1f inspect_ms=%.1f uv_ms=%.1f mat_ms=%.1f "
                "export_ms=%.1f total_ms=%.1f",
                parsed_id,
                adapter_name,
                part_count,
                total_verts,
                total_faces,
                glb_stats,
                (t_gen - t_start) * 1000.0,
                val_ms,
                insp_ms,
                uv_ms,
                mat_ms,
                (t_end - t_pre_export) * 1000.0,
                (t_end - t_start) * 1000.0,
            )

            # 9. Formulate asset URL for client retrieval
            model_url = f"/api/v1/generations/{parsed_id}/asset"

            # 10. Transition job to COMPLETED
            self.job_service.update_job_status(
                job_id=parsed_id,
                new_status=GenerationJobStatus.COMPLETED,
                model_url=model_url,
                generation_engine=engine_label,
                is_synthetic=is_synthetic_flag,
                stage_message="3D asset verified and ready",
            )

            return export_path

        except Exception as exc:
            # Log full exception with traceback securely on the server
            logger.exception(f"Generation pipeline failed for job {parsed_id}: {exc}")

            # Store sanitized message safe for client exposure
            safe_message = sanitize_pipeline_error(exc)
            try:
                self.job_service.update_job_status(
                    job_id=parsed_id,
                    new_status=GenerationJobStatus.FAILED,
                    error_message=safe_message,
                )
            except Exception as update_err:
                logger.error(f"Failed to record failure status for job {parsed_id}: {update_err}")

            raise PipelineExecutionError(safe_message) from exc


# Shared global instance
pipeline_orchestrator = GenerationPipelineOrchestrator()
