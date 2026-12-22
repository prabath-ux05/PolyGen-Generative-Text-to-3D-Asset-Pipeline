"""Focused integration tests for the Text-to-3D pipeline orchestrator and asset delivery."""

import math
import sys
import threading
import time
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
import trimesh
from fastapi.testclient import TestClient

# Ensure root directory is on sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.core.config import get_pipeline_adapter
from backend.app.main import app
from backend.app.schemas.generation import OutputFormat
from backend.app.schemas.generation_job import (
    GenerationJobResponse,
    GenerationJobStatus,
)
from backend.app.services.generation_job_service import generation_job_service
from backend.app.services.pipeline_orchestrator import (
    GenerationPipelineOrchestrator,
    PipelineExecutionError,
    pipeline_orchestrator,
    sanitize_pipeline_error,
)
from backend.app.services.synthetic_adapter import SyntheticGeometryAdapter

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_job_store_and_overrides():
    """Ensure in-memory job store and dependency overrides are reset for each test."""
    generation_job_service.clear()
    app.dependency_overrides.clear()
    yield
    generation_job_service.clear()
    app.dependency_overrides.clear()


# ==============================================================================
# 1. Synthetic Geometry Adapter Unit Tests
# ==============================================================================


def test_synthetic_adapter_properties_and_generation():
    """Verify SyntheticGeometryAdapter metadata and primitive generation."""
    assert SyntheticGeometryAdapter.IS_SYNTHETIC is True
    assert SyntheticGeometryAdapter.ADAPTER_NAME == "synthetic_geometry_adapter"

    # Default box
    mesh_box = SyntheticGeometryAdapter.generate("A wooden storage crate")
    assert mesh_box is not None
    assert len(mesh_box.vertices) > 0
    assert len(mesh_box.faces) > 0
    assert mesh_box.is_watertight

    # Sphere keyword
    mesh_sphere = SyntheticGeometryAdapter.generate("A magical crystal orb")
    assert mesh_sphere is not None
    assert len(mesh_sphere.vertices) > 0

    # Cylinder keyword
    mesh_cyl = SyntheticGeometryAdapter.generate("An ancient Greek pillar")
    assert mesh_cyl is not None
    assert len(mesh_cyl.vertices) > 0


# ==============================================================================
# 2. Pipeline Orchestrator Unit & Integration Tests (Safe Error Handling)
# ==============================================================================


def test_pipeline_orchestrator_successful_execution(tmp_path):
    """Verify successful end-to-end orchestration: pending -> processing -> completed."""
    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
    )

    job = generation_job_service.create_job(
        prompt="A wooden dining table",
        output_format=OutputFormat.GLB,
    )
    assert job.status == GenerationJobStatus.PENDING
    assert job.model_url is None

    # Run pipeline with synthetic adapter
    exported_path = orchestrator.run_pipeline(
        job_id=job.job_id,
        prompt=job.prompt,
        output_format=job.output_format,
        adapter_name="synthetic",
    )

    # Asset verification
    assert exported_path.exists()
    assert exported_path.suffix == ".glb"
    assert exported_path.stat().st_size > 0

    # Job status verification
    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job is not None
    assert updated_job.status == GenerationJobStatus.COMPLETED
    assert updated_job.error_message is None
    assert updated_job.model_url == f"/api/v1/generations/{job.job_id}/asset"


def test_pipeline_orchestrator_failure_handling_and_safe_error_message(tmp_path):
    """Verify that errors transition job to FAILED with sanitized error message (no leaks)."""
    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
    )

    job = generation_job_service.create_job(
        prompt="A fantasy shield",
        output_format=OutputFormat.GLB,
    )

    # Run pipeline with invalid adapter
    with pytest.raises(PipelineExecutionError) as exc_info:
        orchestrator.run_pipeline(
            job_id=job.job_id,
            prompt=job.prompt,
            output_format=job.output_format,
            adapter_name="nonexistent_neural_model",
        )

    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job is not None
    assert updated_job.status == GenerationJobStatus.FAILED
    assert updated_job.error_message is not None

    # Verify sanitized, categorized error message without filesystem paths or stack traces
    assert updated_job.error_message == "The configured generation adapter is unavailable or unsupported."
    assert "C:\\" not in updated_job.error_message
    assert "nonexistent_neural_model" not in updated_job.error_message
    assert str(exc_info.value) == updated_job.error_message


def test_pipeline_orchestrator_unsupported_format_fails_safely(tmp_path):
    """Verify requesting OBJ format in Stage 2 cleanly transitions to FAILED with safe message."""
    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
    )

    job = generation_job_service.create_job(
        prompt="A textured potion bottle",
        output_format=OutputFormat.OBJ,
    )

    with pytest.raises(PipelineExecutionError):
        orchestrator.run_pipeline(
            job_id=job.job_id,
            prompt=job.prompt,
            output_format=job.output_format,
            adapter_name="synthetic",
        )

    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job.status == GenerationJobStatus.FAILED
    assert updated_job.error_message == "Requested 3D format is not supported for textured pipeline export."


def test_sanitize_pipeline_error_edge_cases():
    """Verify error sanitization across various exception types."""
    # Custom exception with filesystem paths
    file_err = OSError("Failed to open C:\\Users\\secret\\model.glb: Permission denied")
    sanitized = sanitize_pipeline_error(file_err)
    assert "C:\\" not in sanitized
    assert "secret" not in sanitized
    assert sanitized == "An internal error occurred during 3D asset generation."


# ==============================================================================
# 3. Server-Controlled Adapter Selection & Security Tests
# ==============================================================================


def test_client_header_cannot_override_server_none_configuration():
    """Verify that client headers (X-Pipeline-Adapter) CANNOT enable synthetic generation.

    Server-controlled configuration is the sole authority.
    """
    # Ensure server configuration is 'none' (default)
    app.dependency_overrides[get_pipeline_adapter] = lambda: "none"

    payload = {
        "prompt": "A crystal healing potion flask",
        "output_format": "glb",
    }
    # Malicious or unauthorized client attempts to force synthetic mode
    headers = {"X-Pipeline-Adapter": "synthetic"}

    response = client.post("/api/v1/generations", json=payload, headers=headers)
    assert response.status_code == 503
    assert response.json()["detail"] == "Text-to-3D generation engine is not yet integrated."
    assert len(generation_job_service._jobs) == 0


def test_post_generations_with_server_synthetic_configuration(tmp_path):
    """Verify POST /api/v1/generations when server configuration explicitly enables synthetic mode."""
    app.dependency_overrides[get_pipeline_adapter] = lambda: "synthetic"

    with patch.object(pipeline_orchestrator, "output_dir", tmp_path / "assets"):
        (tmp_path / "assets").mkdir(parents=True, exist_ok=True)

        payload = {
            "prompt": "A futuristic red sports car",
            "output_format": "glb",
        }

        response = client.post("/api/v1/generations", json=payload)
        assert response.status_code == 202

        data = response.json()
        job_id = data["job_id"]
        assert data["prompt"] == payload["prompt"]
        assert data["output_format"] == "glb"

        # In TestClient, BackgroundTasks run synchronously before post() returns
        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        completed_job = status_resp.json()
        assert completed_job["status"] == "completed"
        assert completed_job["model_url"] == f"/api/v1/generations/{job_id}/asset"

        # Verify asset streaming
        asset_resp = client.get(completed_job["model_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.headers["content-type"] == "model/gltf-binary"
        assert len(asset_resp.content) > 0


# ==============================================================================
# 4. Asset Delivery Route Tests (Security & State Validation)
# ==============================================================================


def test_asset_retrieval_pending_or_processing_conflict():
    """Verify GET /{job_id}/asset returns HTTP 409 Conflict when asset is not ready."""
    job = generation_job_service.create_job(
        prompt="A medieval anvil",
        output_format=OutputFormat.GLB,
    )
    # Pending state
    resp = client.get(f"/api/v1/generations/{job.job_id}/asset")
    assert resp.status_code == 409
    assert "is not ready" in resp.json()["detail"]

    # Processing state
    generation_job_service.update_job_status(job.job_id, GenerationJobStatus.PROCESSING)
    resp2 = client.get(f"/api/v1/generations/{job.job_id}/asset")
    assert resp2.status_code == 409
    assert "is not ready" in resp2.json()["detail"]


def test_asset_retrieval_failed_job_conflict():
    """Verify GET /{job_id}/asset returns HTTP 409 when the job failed."""
    job = generation_job_service.create_job(
        prompt="A broken model",
        output_format=OutputFormat.GLB,
    )
    generation_job_service.update_job_status(
        job.job_id,
        GenerationJobStatus.PROCESSING,
    )
    generation_job_service.update_job_status(
        job.job_id,
        GenerationJobStatus.FAILED,
        error_message="Mesh validation failed.",
    )

    resp = client.get(f"/api/v1/generations/{job.job_id}/asset")
    assert resp.status_code == 409
    assert "failed" in resp.json()["detail"]


def test_asset_retrieval_unknown_job_returns_404():
    """Verify GET /{job_id}/asset for nonexistent job returns HTTP 404."""
    random_id = uuid.uuid4()
    resp = client.get(f"/api/v1/generations/{random_id}/asset")
    assert resp.status_code == 404
    assert f"'{random_id}' not found" in resp.json()["detail"]


def test_asset_retrieval_missing_file_on_disk_returns_404(tmp_path):
    """Verify GET /{job_id}/asset returns 404 if file was removed from disk."""
    with patch.object(pipeline_orchestrator, "output_dir", tmp_path / "empty_dir"):
        (tmp_path / "empty_dir").mkdir(parents=True, exist_ok=True)

        job = generation_job_service.create_job(
            prompt="A ghost model",
            output_format=OutputFormat.GLB,
        )
        generation_job_service.update_job_status(
            job.job_id,
            GenerationJobStatus.PROCESSING,
        )
        generation_job_service.update_job_status(
            job.job_id,
            GenerationJobStatus.COMPLETED,
            model_url=f"/api/v1/generations/{job.job_id}/asset",
        )

        resp = client.get(f"/api/v1/generations/{job.job_id}/asset")
        assert resp.status_code == 404
        assert "not found on disk" in resp.json()["detail"]


def test_obj_format_still_returns_503_with_server_synthetic_adapter():
    """Verify OBJ format in Stage 2 returns 503 even when server has synthetic adapter enabled."""
    app.dependency_overrides[get_pipeline_adapter] = lambda: "synthetic"

    payload = {
        "prompt": "A futuristic sci-fi helmet",
        "output_format": "obj",
    }
    response = client.post("/api/v1/generations", json=payload)
    assert response.status_code == 503
    assert "not yet integrated for OBJ" in response.json()["detail"]


def test_default_without_server_synthetic_config_returns_503():
    """Verify default request without server synthetic configuration preserves 503 baseline contract."""
    payload = {"prompt": "A medieval tower", "output_format": "glb"}
    response = client.post("/api/v1/generations", json=payload)
    assert response.status_code == 503
    assert response.json()["detail"] == "Text-to-3D generation engine is not yet integrated."


# ==============================================================================
# 5. Neural Adapter Integration & Concurrency Serialization Tests
# ==============================================================================


def test_pipeline_orchestrator_neural_adapter_successful_execution(tmp_path):
    """Verify end-to-end execution with adapter_name='neural' producing validated GLB."""
    mock_mesh = trimesh.creation.box(extents=(1.0, 1.0, 1.0))

    class MockNeuralAdapter:
        def generate(self, prompt):
            assert prompt == "A majestic stone gargoyle"
            return mock_mesh

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=MockNeuralAdapter(),
    )

    job = generation_job_service.create_job(
        prompt="A majestic stone gargoyle",
        output_format=OutputFormat.GLB,
    )
    assert job.status == GenerationJobStatus.PENDING

    export_path = orchestrator.run_pipeline(
        job_id=job.job_id,
        prompt=job.prompt,
        output_format=job.output_format,
        adapter_name="neural",
    )

    assert export_path.exists()
    assert export_path.suffix == ".glb"
    assert export_path.stat().st_size > 0

    # Verify job status updated to COMPLETED with model_url
    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job.status == GenerationJobStatus.COMPLETED
    assert updated_job.model_url == f"/api/v1/generations/{job.job_id}/asset"
    assert updated_job.error_message is None

    # Verify GLB mesh can be reloaded and has visual/material
    loaded_glb = trimesh.load(export_path)
    assert loaded_glb is not None


def test_pipeline_orchestrator_neural_adapter_oom_failure_handling(tmp_path):
    """Verify that a neural CUDA OOM error safely transitions job to FAILED without hanging."""
    class FailingNeuralAdapter:
        def generate(self, prompt):
            raise RuntimeError("CUDA out of memory during Shap-E diffusion sampling.")

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=FailingNeuralAdapter(),
    )

    job = generation_job_service.create_job(
        prompt="A massive detailed castle",
        output_format=OutputFormat.GLB,
    )

    with pytest.raises(PipelineExecutionError) as exc_info:
        orchestrator.run_pipeline(
            job_id=job.job_id,
            prompt=job.prompt,
            output_format=job.output_format,
            adapter_name="neural",
        )

    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job.status == GenerationJobStatus.FAILED
    assert "GPU memory" in updated_job.error_message
    assert str(exc_info.value) == updated_job.error_message


def test_pipeline_orchestrator_neural_adapter_missing_dependency_fails_safely(tmp_path):
    """Verify that missing Shap-E package cleanly transitions job to FAILED with safe message."""
    class MissingDependencyAdapter:
        def generate(self, prompt):
            raise ImportError("Shap-E is not installed. Please install the shap-e package.")

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=MissingDependencyAdapter(),
    )

    job = generation_job_service.create_job(
        prompt="A simple chair",
        output_format=OutputFormat.GLB,
    )

    with pytest.raises(PipelineExecutionError):
        orchestrator.run_pipeline(
            job_id=job.job_id,
            prompt=job.prompt,
            output_format=job.output_format,
            adapter_name="neural",
        )

    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job.status == GenerationJobStatus.FAILED
    assert updated_job.error_message == "The neural generation engine is not available on this server."


def test_post_generations_with_server_neural_configuration(tmp_path):
    """Verify POST /api/v1/generations when server configuration explicitly enables neural mode."""
    app.dependency_overrides[get_pipeline_adapter] = lambda: "neural"

    mock_mesh = trimesh.creation.cylinder(radius=0.5, height=2.0)

    class MockNeuralAdapter:
        def generate(self, prompt):
            return mock_mesh

    with patch.object(pipeline_orchestrator, "output_dir", tmp_path / "assets"), \
         patch.object(pipeline_orchestrator, "_neural_adapter", MockNeuralAdapter()):
        (tmp_path / "assets").mkdir(parents=True, exist_ok=True)

        payload = {
            "prompt": "An ancient stone pillar",
            "output_format": "glb",
        }

        response = client.post("/api/v1/generations", json=payload)
        assert response.status_code == 202

        data = response.json()
        job_id = data["job_id"]

        # BackgroundTasks run synchronously in TestClient
        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        completed_job = status_resp.json()
        assert completed_job["status"] == "completed"
        assert completed_job["model_url"] == f"/api/v1/generations/{job_id}/asset"

        # Verify asset download
        asset_resp = client.get(completed_job["model_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.headers["content-type"] == "model/gltf-binary"
        assert len(asset_resp.content) > 0


def test_client_header_cannot_force_neural_when_server_configured_none():
    """Verify client headers (X-Pipeline-Adapter: neural) CANNOT force neural execution when server is 'none'."""
    app.dependency_overrides[get_pipeline_adapter] = lambda: "none"

    payload = {"prompt": "A magical portal", "output_format": "glb"}
    headers = {"X-Pipeline-Adapter": "neural"}

    response = client.post("/api/v1/generations", json=payload, headers=headers)
    assert response.status_code == 503
    assert response.json()["detail"] == "Text-to-3D generation engine is not yet integrated."
    assert len(generation_job_service._jobs) == 0


def test_neural_inference_concurrency_serialization(tmp_path):
    """Verify concurrent neural generation requests serialize inference through _inference_lock."""
    active_inferences = 0
    max_concurrent_inferences = 0
    lock_monitor = threading.Lock()

    class ConcurrencyMonitoringAdapter:
        def generate(self, prompt):
            nonlocal active_inferences, max_concurrent_inferences
            with lock_monitor:
                active_inferences += 1
                if active_inferences > max_concurrent_inferences:
                    max_concurrent_inferences = active_inferences
            # Simulate GPU inference latency
            time.sleep(0.05)
            with lock_monitor:
                active_inferences -= 1
            return trimesh.creation.box()

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=ConcurrencyMonitoringAdapter(),
    )

    jobs = [
        generation_job_service.create_job(prompt=f"Asset {i}", output_format=OutputFormat.GLB)
        for i in range(3)
    ]

    threads = []
    for job in jobs:
        t = threading.Thread(
            target=orchestrator.run_pipeline,
            kwargs={
                "job_id": job.job_id,
                "prompt": job.prompt,
                "output_format": job.output_format,
                "adapter_name": "neural",
            },
        )
        threads.append(t)
        t.start()

    for t in threads:
        t.join()

    # Crucial assertion: inference was strictly serialized (max 1 concurrent caller)
    assert max_concurrent_inferences == 1
    # All 3 jobs completed successfully
    for job in jobs:
        completed = generation_job_service.get_job(job.job_id)
        assert completed.status == GenerationJobStatus.COMPLETED


def test_lock_released_during_mesh_export(tmp_path):
    """Verify _inference_lock is NOT held during post-inference stages (UV, export)."""
    was_unlocked_during_export = None

    class LockCheckingExporter:
        def __init__(self, output_dir, orchestrator_ref):
            self.output_dir = Path(output_dir)
            self.orchestrator = orchestrator_ref

        def export(self, mesh, file_format, filename):
            nonlocal was_unlocked_during_export
            # Verify lock is not held right now
            was_unlocked_during_export = not self.orchestrator._inference_lock.locked()
            output_file = self.output_dir / f"{filename}.glb"
            output_file.parent.mkdir(parents=True, exist_ok=True)
            glb_bytes = mesh.export(file_type="glb")
            output_file.write_bytes(glb_bytes)
            return output_file

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=lambda prompt: trimesh.creation.box(),
    )
    # Wire the lock-checking exporter
    orchestrator.exporter = LockCheckingExporter(tmp_path / "assets", orchestrator)

    job = generation_job_service.create_job(prompt="A test box", output_format=OutputFormat.GLB)
    orchestrator.run_pipeline(
        job_id=job.job_id,
        prompt=job.prompt,
        output_format=job.output_format,
        adapter_name="neural",
    )

    assert was_unlocked_during_export is True


def test_dynamic_output_dir_and_injected_exporter_retrieval(tmp_path):
    """Verify changing output_dir exports GLBs there, asset endpoint retrieves them, and injected exporter is respected."""
    custom_dir = tmp_path / "custom_exports"
    custom_dir.mkdir(parents=True, exist_ok=True)

    # 1. Dynamic output_dir reflection
    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=custom_dir,
    )
    assert orchestrator.exporter.output_dir == custom_dir

    second_dir = tmp_path / "second_exports"
    orchestrator.output_dir = second_dir
    assert orchestrator.exporter.output_dir == second_dir

    # 2. Exporting with dynamic output_dir writes to the new directory and is retrievable
    job = generation_job_service.create_job(
        prompt="A dynamic directory sphere",
        output_format=OutputFormat.GLB,
    )
    exported_path = orchestrator.run_pipeline(
        job_id=job.job_id,
        prompt=job.prompt,
        output_format=job.output_format,
        adapter_name="synthetic",
    )
    assert exported_path.parent == second_dir
    assert (second_dir / f"{job.job_id}.glb").is_file()

    with patch.object(pipeline_orchestrator, "output_dir", second_dir):
        resp = client.get(f"/api/v1/generations/{job.job_id}/asset")
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "model/gltf-binary"
        assert len(resp.content) > 0

    # 3. Explicitly injected custom exporter is preserved and respected
    class CustomInjectedExporter:
        def __init__(self):
            self.export_called = False

        def export(self, mesh, file_format, filename):
            self.export_called = True
            out_file = second_dir / f"{filename}.glb"
            glb_bytes = mesh.export(file_type="glb")
            out_file.write_bytes(glb_bytes)
            return out_file

    injected = CustomInjectedExporter()
    orchestrator.exporter = injected
    assert orchestrator.exporter is injected

    job2 = generation_job_service.create_job(
        prompt="Another sphere",
        output_format=OutputFormat.GLB,
    )
    orchestrator.run_pipeline(
        job_id=job2.job_id,
        prompt=job2.prompt,
        output_format=job2.output_format,
        adapter_name="synthetic",
    )
    assert injected.export_called is True


# ==============================================================================
# 5. Real Mesh Post-Processing & GLB Integration Tests (Phase 6)
# ==============================================================================


def test_real_mesh_post_processing_and_glb_export(tmp_path):
    """Verify post-processing pipeline on complex geometry with vertex colors exporting to valid GLB."""
    from ai_generation.exporter import MeshExporter
    from mesh_processing.mesh_inspector import inspect_mesh
    from mesh_processing.uv_mapper import generate_uv
    from texture_engine.material_builder import build_pbr_material
    import numpy as np

    # Construct complex geometry with vertex colors mimicking neural Shap-E output
    base_mesh = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
    num_verts = len(base_mesh.vertices)
    num_faces = len(base_mesh.faces)
    assert num_verts > 2000
    assert num_faces > 4000

    # Attach stone-like RGB vertex colors
    colors = np.full((num_verts, 4), [60, 62, 65, 255], dtype=np.uint8)
    base_mesh.visual.vertex_colors = colors

    # 1. Quality inspection
    inspection = inspect_mesh(base_mesh)
    assert inspection["vertex_count"] == num_verts
    assert inspection["face_count"] == num_faces
    assert inspection["is_watertight"] is True
    assert math.isfinite(inspection["surface_area"])

    # 2. Planar UV generation (splits vertices per triangular face -> 3 * num_faces)
    uv_mesh = generate_uv(base_mesh)
    expected_uv_vertices = num_faces * 3
    assert hasattr(uv_mesh.visual, "uv")
    assert uv_mesh.visual.uv.shape == (expected_uv_vertices, 2)
    assert len(uv_mesh.vertices) == expected_uv_vertices
    assert len(uv_mesh.faces) == num_faces
    assert np.isfinite(uv_mesh.visual.uv).all()
    assert float(uv_mesh.visual.uv.min()) >= 0.0
    assert float(uv_mesh.visual.uv.max()) <= 1.0
    np.testing.assert_allclose(uv_mesh.bounds, base_mesh.bounds)

    # 3. PBR material synthesis
    material = build_pbr_material(
        name="PolyGen_Mat_RealMeshTest",
        base_color_factor=(210, 195, 175, 255),
        metallic_factor=0.2,
        roughness_factor=0.6,
        double_sided=False,
    )
    uv_mesh.visual.material = material
    assert uv_mesh.visual.material.name == "PolyGen_Mat_RealMeshTest"

    # 4. GLB export
    export_dir = tmp_path / "glb_test"
    export_dir.mkdir(parents=True, exist_ok=True)
    exporter = MeshExporter(output_dir=export_dir)
    glb_path = exporter.export(mesh=uv_mesh, file_format="glb", filename="neural_sculpture")

    assert glb_path.is_file()
    assert glb_path.stat().st_size > 0

    # 5. Reload and structural verification
    raw_bytes = glb_path.read_bytes()
    assert raw_bytes[:4] == b"glTF", "Must start with binary glTF magic header"

    reloaded = trimesh.load(glb_path, file_type="glb", process=False)
    if isinstance(reloaded, trimesh.Scene):
        reloaded_mesh = trimesh.util.concatenate(list(reloaded.geometry.values()))
    else:
        reloaded_mesh = reloaded

    assert len(reloaded_mesh.vertices) == expected_uv_vertices
    assert len(reloaded_mesh.faces) == num_faces
    assert np.isfinite(reloaded_mesh.vertices).all()
    np.testing.assert_allclose(reloaded_mesh.extents, base_mesh.extents, rtol=1e-3)
    np.testing.assert_allclose(reloaded_mesh.bounds, base_mesh.bounds, atol=1e-5)
    assert getattr(reloaded_mesh.visual, "uv", None) is not None
    assert reloaded_mesh.visual.uv.shape == (expected_uv_vertices, 2)
    assert reloaded_mesh.visual.material.name == "PolyGen_Mat_RealMeshTest"


def test_pipeline_orchestrator_real_mesh_neural_adapter_end_to_end(tmp_path):
    """Verify end-to-end orchestration with a neural adapter returning complex geometry."""
    import numpy as np

    # Complex mesh with vertex colors
    complex_mesh = trimesh.creation.icosphere(subdivisions=3, radius=1.0)
    colors = np.full((len(complex_mesh.vertices), 4), [120, 125, 130, 255], dtype=np.uint8)
    complex_mesh.visual.vertex_colors = colors

    class RealMeshNeuralAdapterMock:
        ADAPTER_NAME = "shap_e_inference_adapter"
        IS_SYNTHETIC = False

        def generate(self, prompt, **kwargs):
            return complex_mesh.copy()

    custom_dir = tmp_path / "orchestrator_real_assets"
    custom_dir.mkdir(parents=True, exist_ok=True)

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=custom_dir,
        neural_adapter=RealMeshNeuralAdapterMock(),
    )

    job = generation_job_service.create_job(
        prompt="A small smooth geometric stone sculpture",
        output_format=OutputFormat.GLB,
    )
    assert job.status == GenerationJobStatus.PENDING

    export_path = orchestrator.run_pipeline(
        job_id=job.job_id,
        prompt=job.prompt,
        output_format=job.output_format,
        adapter_name="neural",
    )

    assert export_path.is_file()
    assert export_path.suffix == ".glb"
    assert export_path.stat().st_size > 0

    # Job status updated
    updated_job = generation_job_service.get_job(job.job_id)
    assert updated_job.status == GenerationJobStatus.COMPLETED
    assert updated_job.model_url == f"/api/v1/generations/{job.job_id}/asset"

    # Verify asset delivery via endpoint
    with patch.object(pipeline_orchestrator, "output_dir", custom_dir):
        resp = client.get(updated_job.model_url)
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "model/gltf-binary"
        assert len(resp.content) == export_path.stat().st_size

        # Verify parsed binary
        reloaded = trimesh.load(trimesh.util.wrap_as_stream(resp.content), file_type="glb", process=False)
        if isinstance(reloaded, trimesh.Scene):
            loaded_mesh = trimesh.util.concatenate(list(reloaded.geometry.values()))
        else:
            loaded_mesh = reloaded
        assert len(loaded_mesh.vertices) == len(complex_mesh.faces) * 3
        assert len(loaded_mesh.faces) == len(complex_mesh.faces)
        np.testing.assert_allclose(loaded_mesh.bounds, complex_mesh.bounds, atol=1e-5)
        assert getattr(loaded_mesh.visual, "uv", None) is not None
        assert loaded_mesh.visual.uv.shape == (len(complex_mesh.faces) * 3, 2)
        assert getattr(loaded_mesh.visual, "material", None) is not None


def test_pipeline_orchestrator_string_output_format_handling(tmp_path):
    """Verify string 'glb' is accepted and string 'obj' is cleanly rejected without AttributeError."""
    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
    )

    # Valid string 'glb'
    job1 = generation_job_service.create_job(prompt="A test crate", output_format="glb")
    out1 = orchestrator.run_pipeline(
        job_id=job1.job_id,
        prompt=job1.prompt,
        output_format="glb",
        adapter_name="synthetic",
    )
    assert out1.is_file()
    assert out1.suffix == ".glb"

    # Unsupported string 'obj' fails cleanly with PipelineExecutionError
    job2 = generation_job_service.create_job(prompt="A test crate", output_format="obj")
    with pytest.raises(PipelineExecutionError) as exc_info:
        orchestrator.run_pipeline(
            job_id=job2.job_id,
            prompt=job2.prompt,
            output_format="obj",
            adapter_name="synthetic",
        )
    assert "not supported" in str(exc_info.value)


def test_pipeline_orchestrator_initializes_adapter_with_environment_config(monkeypatch, tmp_path):
    """Verify orchestrator's neural_adapter automatically picks up environment configurations."""
    custom_cache = tmp_path / "custom_shap_e_cache"
    monkeypatch.setenv("POLYGEN_SHAP_E_DEVICE", "cpu")
    monkeypatch.setenv("POLYGEN_SHAP_E_STEPS", "32")
    monkeypatch.setenv("POLYGEN_SHAP_E_GUIDANCE_SCALE", "10.5")
    monkeypatch.setenv("POLYGEN_SHAP_E_AUTO_UNLOAD", "true")
    monkeypatch.setenv("SHAP_E_CACHE_DIR", str(custom_cache))

    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
    )

    adapter = orchestrator.neural_adapter
    assert adapter.device == "cpu"
    assert adapter.karras_steps == 32
    assert adapter.guidance_scale == 10.5
    assert adapter.auto_unload is True
    assert adapter.cache_dir == custom_cache.resolve()


def test_pipeline_orchestrator_auto_unload_lifecycle(monkeypatch, tmp_path):
    """Verify neural adapter with auto_unload unloads models upon pipeline run completion."""
    from ai_generation.models.shap_e_adapter import ShapEInferenceAdapter

    adapter = ShapEInferenceAdapter(device="cpu", auto_unload=True)
    adapter._transmitter = "mock-transmitter"
    adapter._model = "mock-model"
    adapter._diffusion = "mock-diffusion"
    assert adapter.is_loaded is True

    # Mock the adapter's generate to simulate real mesh output while keeping auto-unload wrapper
    orig_generate = adapter.generate
    def mock_gen(prompt, **kwargs):
        return trimesh.creation.box()

    # We test with the actual ShapEInferenceAdapter instance, intercepting sample and decode
    orchestrator = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        neural_adapter=adapter,
    )

    # Monkeypatch sample_latents and decode_mesh so no live neural weights needed
    adapter.sample_latents = lambda **kw: ["mock-latent"]
    adapter.decode_mesh = lambda **kw: trimesh.creation.box()

    job = generation_job_service.create_job(prompt="A test chair", output_format=OutputFormat.GLB)
    out_file = orchestrator.run_pipeline(
        job_id=job.job_id,
        prompt=job.prompt,
        output_format=job.output_format,
        adapter_name="neural",
    )

    assert out_file.is_file()
    # Key assertion: auto_unload was honored; adapter is now unloaded
    assert adapter.is_loaded is False
    assert adapter._transmitter is None


# ==============================================================================
# 6. Procedural Review Demo Templates & End-to-End FastAPI Verification
# ==============================================================================


@pytest.mark.parametrize(
    "prompt,min_components,expected_rgba_rgb",
    [
        ("Create a simple wooden table", 20, (156, 102, 58)),
        ("make a table", 20, (164, 114, 68)),
        ("Create a basic chair", 20, (164, 114, 68)),
        ("wooden chair", 20, (156, 102, 58)),
        ("Create a small red car", 80, (206, 36, 36)),
        ("small car", 80, (206, 36, 36)),
    ],
)
def test_synthetic_procedural_templates_and_variations(
    prompt, min_components, expected_rgba_rgb
):
    """Verify table, chair, and car templates produce rich multi-part valid Y-up meshes and materials."""
    import numpy as np
    from mesh_processing.mesh_inspector import inspect_mesh

    scene = SyntheticGeometryAdapter.generate_scene(prompt)
    assert isinstance(scene, trimesh.Scene)
    assert len(scene.geometry) >= min_components
    assert scene.bounds[0][1] == pytest.approx(0.0, abs=1e-6)

    mesh = SyntheticGeometryAdapter.generate(prompt)
    assert isinstance(mesh, trimesh.Trimesh)
    assert len(mesh.vertices) > 0
    assert len(mesh.faces) > 0
    assert np.isfinite(mesh.vertices).all()
    assert mesh.bounds[0][1] == pytest.approx(0.0, abs=1e-6)

    report = inspect_mesh(mesh)
    assert report["connected_component_count"] >= min_components
    assert report["is_winding_consistent"] is True
    assert report["degenerate_face_count"] == 0

    mat_props = SyntheticGeometryAdapter.resolve_material_properties(prompt)
    assert tuple(mat_props["base_color_factor"][:3]) == expected_rgba_rgb


def test_synthetic_car_keyword_does_not_match_unrelated_words():
    """Verify word-boundary matching rejects 'cart' instead of matching 'car' or returning a cube."""
    from backend.app.services.prompt_interpreter import UnsupportedPromptError

    with pytest.raises(UnsupportedPromptError):
        SyntheticGeometryAdapter.generate("A low-poly medieval wooden cart")


@pytest.mark.parametrize(
    "prompt,expected_rgb,min_parts,min_materials",
    [
        ("Create a simple wooden table", [156, 102, 58], 20, 3),
        ("Create a basic chair", [164, 114, 68], 20, 3),
        ("Create a small red car", [206, 36, 36], 80, 8),
    ],
)
def test_api_end_to_end_procedural_templates_without_shap_e(
    monkeypatch, tmp_path, prompt, expected_rgb, min_parts, min_materials
):
    """Verify POST -> background pipeline -> multi-material GLB download without invoking Shap-E."""
    import json
    import struct

    monkeypatch.setenv("POLYGEN_PIPELINE_ADAPTER", "synthetic")
    custom_dir = tmp_path / "review_assets"
    custom_dir.mkdir(parents=True, exist_ok=True)

    with (
        patch.object(pipeline_orchestrator, "output_dir", custom_dir),
        patch.object(
            pipeline_orchestrator.neural_adapter,
            "generate",
            side_effect=AssertionError("Shap-E must not be invoked in procedural mode"),
        ),
    ):
        submit_resp = client.post(
            "/api/v1/generations",
            json={"prompt": prompt, "output_format": "glb"},
        )
        assert submit_resp.status_code == 202
        job_id = submit_resp.json()["job_id"]

        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        job_data = status_resp.json()
        assert job_data["status"] == "completed"
        assert job_data["model_url"] == f"/api/v1/generations/{job_id}/asset"

        asset_resp = client.get(job_data["model_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.headers["content-type"] == "model/gltf-binary"
        assert asset_resp.content[:4] == b"glTF"

        json_len = struct.unpack("<I", asset_resp.content[12:16])[0]
        gltf_json = json.loads(asset_resp.content[20:20 + json_len].decode("utf-8"))
        assert len(gltf_json.get("materials", [])) >= min_materials

        reloaded = trimesh.load(
            trimesh.util.wrap_as_stream(asset_resp.content),
            file_type="glb",
            process=False,
        )
        assert isinstance(reloaded, trimesh.Scene)
        assert len(reloaded.geometry) >= min_parts

        found_primary_color = False
        total_verts = 0
        total_faces = 0
        for geom in reloaded.geometry.values():
            total_verts += len(geom.vertices)
            total_faces += len(geom.faces)
            mat = getattr(geom.visual, "material", None)
            if mat is not None and getattr(mat, "baseColorFactor", None) is not None:
                if mat.baseColorFactor[:3].tolist() == expected_rgb:
                    found_primary_color = True
        assert total_verts > 500
        assert total_faces >= 300
        assert found_primary_color is True

