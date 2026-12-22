import json

import pytest
import trimesh

from ai_generation.generator import (
    TextTo3DGenerator,
    GenerationError,
)
from ai_generation.model_manager import ModelManager, ModelStatus
from ai_generation.exporter import MeshExporter


class FakeModelLoader:
    """Provide model components without downloading real weights."""

    def __init__(self):
        self.loaded = False

    def load_components(self):
        self.loaded = True
        return {"model": "fake-shap-e", "device": "cpu"}


@pytest.fixture
def setup_generator(tmp_path):
    loader = FakeModelLoader()
    manager = ModelManager(device="cpu")
    exporter = MeshExporter(tmp_path / "generated")

    def fake_generation(prompt, components):
        assert isinstance(prompt, str)
        assert components["model"] == "fake-shap-e"
        return trimesh.creation.box()

    generator = TextTo3DGenerator(
        model_manager=manager,
        model_loader=loader,
        exporter=exporter,
        metadata_directory=tmp_path / "metadata",
        generation_fn=fake_generation,
    )

    return generator, manager, loader, tmp_path


def test_successful_generation(setup_generator):
    generator, manager, loader, _ = setup_generator

    result = generator.generate("A wooden chair")

    assert result.output_path.exists()
    assert result.output_path.suffix == ".obj"
    assert loader.loaded
    assert manager.get_status("shap-e") == ModelStatus.READY


def test_prompt_is_processed_before_generation(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate("  A   wooden   chair  ")

    assert result.processed_prompt.cleaned_prompt == "A wooden chair"


def test_glb_generation(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate(
        "A modern table",
        file_format="glb",
    )

    assert result.output_path.suffix == ".glb"
    assert result.output_path.exists()


def test_custom_filename(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate(
        "A wooden chair",
        filename="custom_chair",
    )

    assert result.output_path.name == "custom_chair.obj"


def test_generation_metadata_is_saved(setup_generator):
    generator, _, _, tmp_path = setup_generator

    result = generator.generate("A wooden chair")

    metadata_file = (
        tmp_path / "metadata" / f"{result.metadata.run_id}.json"
    )

    assert metadata_file.exists()

    saved_data = json.loads(
        metadata_file.read_text(encoding="utf-8")
    )

    assert saved_data["prompt"] == "A wooden chair"
    assert saved_data["status"] == "success"


def test_generation_result_contains_performance(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate("A wooden chair")

    assert result.performance.elapsed_seconds >= 0
    assert result.performance.success is True
    assert result.performance.peak_memory_mb >= 0


def test_result_can_be_converted_to_dictionary(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate("A wooden chair")
    data = result.to_dict()

    assert "output_path" in data
    assert "metadata" in data
    assert "performance" in data


def test_invalid_prompt_fails(setup_generator):
    generator, _, _, _ = setup_generator

    with pytest.raises(GenerationError):
        generator.generate("")


def test_invalid_mesh_fails(setup_generator):
    generator, manager, _, _ = setup_generator

    generator.generation_fn = lambda prompt, components: "invalid mesh"

    with pytest.raises(GenerationError):
        generator.generate("A wooden chair")

    assert manager.get_status("shap-e") == ModelStatus.FAILED


def test_generation_function_error_is_handled(setup_generator):
    generator, manager, _, _ = setup_generator

    def failing_generation(prompt, components):
        raise RuntimeError("Model inference failed")

    with pytest.raises(GenerationError):
        generator.generate(
            "A wooden chair",
            generation_fn=failing_generation,
        )

    assert manager.get_status("shap-e") == ModelStatus.FAILED


def test_missing_generation_function_fails(tmp_path):
    generator = TextTo3DGenerator(
        model_manager=ModelManager(device="cpu"),
        model_loader=FakeModelLoader(),
        exporter=MeshExporter(tmp_path / "generated"),
        metadata_directory=tmp_path / "metadata",
    )

    with pytest.raises(GenerationError):
        generator.generate("A wooden chair")


def test_unsupported_format_fails(setup_generator):
    generator, manager, _, _ = setup_generator

    with pytest.raises(GenerationError):
        generator.generate(
            "A wooden chair",
            file_format="unsupported",
        )

    assert manager.get_status("shap-e") == ModelStatus.FAILED


def test_model_loader_failure_is_handled(setup_generator):
    generator, manager, loader, _ = setup_generator

    def failing_loader():
        raise RuntimeError("Model loading failed")

    loader.load_components = failing_loader

    with pytest.raises(GenerationError):
        generator.generate("A wooden chair")

    assert manager.get_status("shap-e") == ModelStatus.FAILED


def test_generation_creates_unique_files(setup_generator):
    generator, _, _, _ = setup_generator

    first = generator.generate(
        "A wooden chair",
        filename="chair",
    )

    second = generator.generate(
        "A wooden chair",
        filename="chair",
    )

    assert first.output_path != second.output_path
    assert first.output_path.exists()
    assert second.output_path.exists()


def test_generation_function_receives_clean_prompt(setup_generator):
    generator, _, _, _ = setup_generator
    received = {}

    def capture_generation(prompt, components):
        received["prompt"] = prompt
        return trimesh.creation.box()

    generator.generate(
        "  A   wooden chair ",
        generation_fn=capture_generation,
    )

    assert received["prompt"] == "A wooden chair"
def test_pipeline_rejects_invalid_mesh_before_export(setup_generator):
    generator, manager, _, _ = setup_generator

    generator.generation_fn = lambda prompt, components: trimesh.Trimesh()

    with pytest.raises(GenerationError):
        generator.generate("A wooden chair")

    assert manager.get_status("shap-e") == ModelStatus.FAILED
import pytest

from ai_generation.error_handler import ErrorCode
from ai_generation.generator import GenerationError


def test_invalid_prompt_returns_structured_error(setup_generator):
    generator, _, _, _ = setup_generator

    with pytest.raises(GenerationError) as captured:
        generator.generate("")

    assert captured.value.code == ErrorCode.INVALID_PROMPT
    assert captured.value.stage == "prompt_processing"


def test_inference_failure_returns_structured_error(setup_generator):
    generator, manager, _, _ = setup_generator

    def failing_generation(prompt, components):
        raise RuntimeError("Inference crashed")

    with pytest.raises(GenerationError) as captured:
        generator.generate(
            "A wooden chair",
            generation_fn=failing_generation,
        )

    assert captured.value.code == ErrorCode.INFERENCE_FAILED
    assert captured.value.stage == "model_inference"
    assert manager.get_status("shap-e").value == "failed"


def test_missing_generation_adapter_has_configuration_code(tmp_path):
    from ai_generation.generator import TextTo3DGenerator
    from ai_generation.model_manager import ModelManager
    from ai_generation.exporter import MeshExporter

    class FakeLoader:
        def load_components(self):
            return {}

    generator = TextTo3DGenerator(
        model_manager=ModelManager(device="cpu"),
        model_loader=FakeLoader(),
        exporter=MeshExporter(tmp_path / "generated"),
        metadata_directory=tmp_path / "metadata",
    )

    with pytest.raises(GenerationError) as captured:
        generator.generate("A wooden chair")

    assert captured.value.code == ErrorCode.CONFIGURATION_ERROR


def test_inference_adapter_generates_mesh_without_old_loader(tmp_path):
    class FakeInferenceAdapter:
        def __init__(self):
            self.received_prompt = None

        def generate_mesh(self, prompt):
            self.received_prompt = prompt
            return trimesh.creation.box()

    loader = FakeModelLoader()
    adapter = FakeInferenceAdapter()
    manager = ModelManager(device="cpu")

    generator = TextTo3DGenerator(
        model_manager=manager,
        model_loader=loader,
        exporter=MeshExporter(tmp_path / "generated"),
        metadata_directory=tmp_path / "metadata",
        inference_adapter=adapter,
    )

    result = generator.generate("  A wooden chair  ")

    assert result.output_path.exists()
    assert adapter.received_prompt == "A wooden chair"
    assert loader.loaded is False
    assert manager.get_status("shap-e") == ModelStatus.READY


def test_inference_adapter_failure_is_handled(tmp_path):
    class FailingInferenceAdapter:
        def generate_mesh(self, prompt):
            raise RuntimeError("Shap-E inference failed")

    manager = ModelManager(device="cpu")

    generator = TextTo3DGenerator(
        model_manager=manager,
        model_loader=FakeModelLoader(),
        exporter=MeshExporter(tmp_path / "generated"),
        metadata_directory=tmp_path / "metadata",
        inference_adapter=FailingInferenceAdapter(),
    )

    with pytest.raises(GenerationError) as captured:
        generator.generate("A wooden chair")

    assert captured.value.code.value == "inference_failed"
    assert manager.get_status("shap-e") == ModelStatus.FAILED


def test_explicit_generation_function_takes_priority_over_adapter(tmp_path):
    class FakeInferenceAdapter:
        def generate_mesh(self, prompt):
            raise AssertionError("Adapter should not be called")

    loader = FakeModelLoader()
    generator = TextTo3DGenerator(
        model_manager=ModelManager(device="cpu"),
        model_loader=loader,
        exporter=MeshExporter(tmp_path / "generated"),
        metadata_directory=tmp_path / "metadata",
        inference_adapter=FakeInferenceAdapter(),
    )

    result = generator.generate(
        "A wooden chair",
        generation_fn=lambda prompt, components: trimesh.creation.box(),
    )

    assert result.output_path.exists()
    assert loader.loaded is True

# ============================================================
# DAY 18 - EXPORT INTEGRITY PIPELINE INTEGRATION
# ============================================================

def test_generation_result_contains_export_integrity(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate("A wooden chair")

    assert result.export_integrity.valid is True
    assert result.export_integrity.vertex_count > 0
    assert result.export_integrity.face_count > 0
    assert result.export_integrity.file_size_bytes > 0

    data = result.to_dict()

    assert "export_integrity" in data
    assert data["export_integrity"]["valid"] is True


def test_glb_generation_contains_export_integrity(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate(
        "A modern table",
        file_format="glb",
    )

    assert result.export_integrity.valid is True
    assert result.export_integrity.file_format == ".glb"


def test_invalid_export_integrity_returns_structured_error(tmp_path):
    from ai_generation.error_handler import ErrorCode
    from ai_generation.exporter import MeshExporter

    class CorruptExporter:
        def export(self, mesh, file_format=None, filename=None):
            path = tmp_path / "corrupted.obj"
            path.write_text(
                "this is not a valid OBJ mesh",
                encoding="utf-8",
            )
            return path

    generator = TextTo3DGenerator(
        model_manager=ModelManager(device="cpu"),
        model_loader=FakeModelLoader(),
        exporter=CorruptExporter(),
        metadata_directory=tmp_path / "metadata",
        generation_fn=lambda prompt, components: trimesh.creation.box(),
    )

    with pytest.raises(GenerationError) as captured:
        generator.generate("A wooden chair")

    assert captured.value.code == ErrorCode.EXPORT_INTEGRITY_FAILED
    assert captured.value.stage == "export_integrity_check"


def test_integrity_checker_runs_after_export(setup_generator):
    generator, _, _, _ = setup_generator
    calls = []

    class TrackingChecker:
        def __init__(self):
            from ai_generation.asset_integrity import ExportIntegrityChecker
            self.checker = ExportIntegrityChecker()

        def check(self, file_path):
            calls.append(file_path)
            return self.checker.check(file_path)

    generator.export_integrity_checker = TrackingChecker()

    result = generator.generate("A wooden chair")

    assert len(calls) == 1
    assert calls[0] == result.output_path
    assert result.export_integrity.valid is True


# DAY 21 - GENERATION AUDIT INTEGRATION TESTS

def test_successful_generation_records_audit_events(setup_generator):
    generator, _, _, _ = setup_generator

    result = generator.generate("A wooden chair")

    events = generator.audit_log.read_all()

    assert len(events) == 2
    assert events[0]["event_type"] == "generation_started"
    assert events[0]["status"] == "started"
    assert events[1]["event_type"] == "generation_completed"
    assert events[1]["status"] == "success"
    assert events[0]["run_id"] == events[1]["run_id"]
    assert events[1]["output_path"] == str(result.output_path)
    assert events[0]["prompt"] == "A wooden chair"


def test_failed_generation_records_audit_event(setup_generator):
    generator, _, _, _ = setup_generator

    def failing_generation(prompt, components):
        raise RuntimeError("Audit test inference failure")

    with pytest.raises(GenerationError):
        generator.generate(
            "A wooden chair",
            generation_fn=failing_generation,
        )

    events = generator.audit_log.read_all()

    assert len(events) == 2
    assert events[0]["event_type"] == "generation_started"
    assert events[1]["event_type"] == "generation_failed"
    assert events[1]["status"] == "failed"
    assert events[0]["run_id"] == events[1]["run_id"]
    assert "Audit test inference failure" in events[1]["error_message"]
    assert events[1]["stage"] == "model_inference"


def test_invalid_prompt_records_failed_audit_event(setup_generator):
    generator, _, _, _ = setup_generator

    with pytest.raises(GenerationError):
        generator.generate("")

    events = generator.audit_log.read_all()

    assert len(events) == 2
    assert events[0]["event_type"] == "generation_started"
    assert events[1]["event_type"] == "generation_failed"
    assert events[1]["stage"] == "prompt_processing"


def test_audit_failure_does_not_break_generation(setup_generator):
    generator, _, _, _ = setup_generator

    class BrokenAuditLog:
        def append(self, event):
            raise OSError("Audit storage unavailable")

    generator.audit_log = BrokenAuditLog()

    result = generator.generate("A wooden chair")

    assert result.output_path.exists()
