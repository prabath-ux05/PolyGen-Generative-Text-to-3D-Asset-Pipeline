"""Coordinate the complete text-to-3D generation workflow."""

from dataclasses import dataclass
from uuid import uuid4
from pathlib import Path
from typing import Callable, Optional

from ai_generation.model_manager import ModelManager, ModelStatus
from ai_generation.models.model_loader import ShapEModelLoader
from ai_generation.prompt_processor import PromptProcessor
from ai_generation.exporter import MeshExporter
from ai_generation.asset_integrity import (
    ExportIntegrityChecker,
    ExportIntegrityError,
)
from ai_generation.generation_metadata import GenerationMetadata
from ai_generation.generation_audit import GenerationAuditLog
from ai_generation.performance_monitor import PerformanceMonitor
from ai_generation.generation_validator import MeshValidator
from ai_generation.config import GenerationConfig
from ai_generation.error_handler import (
    ErrorCode,
    ErrorHandler,
    GenerationError,
)


@dataclass(frozen=True)
class GenerationResult:
    """Contain the output and details of a generation operation."""

    output_path: Path
    metadata: GenerationMetadata
    performance: object
    processed_prompt: object
    validation: object
    export_integrity: object

    def to_dict(self):
        """Convert the generation result into a dictionary."""
        return {
            "output_path": str(self.output_path),
            "metadata": self.metadata.to_dict(),
            "performance": self.performance.to_dict(),
            "processed_prompt": self.processed_prompt.to_dict(),
            "validation": self.validation.to_dict(),
            "export_integrity": self.export_integrity.to_dict(),
        }


class TextTo3DGenerator:
    """Integrate generation, validation, export and error handling."""

    MODEL_NAME = "shap-e"

    def __init__(
        self,
        model_manager: Optional[ModelManager] = None,
        model_loader: Optional[ShapEModelLoader] = None,
        prompt_processor: Optional[PromptProcessor] = None,
        exporter: Optional[MeshExporter] = None,
        performance_monitor: Optional[PerformanceMonitor] = None,
        metadata_directory=None,
        generation_fn: Optional[Callable] = None,
        mesh_validator: Optional[MeshValidator] = None,
        error_handler: Optional[ErrorHandler] = None,
        config: Optional[GenerationConfig] = None,
        inference_adapter=None,
        export_integrity_checker=None,
        audit_log=None,
    ):
        self.config = config or GenerationConfig.from_env()
        self.model_manager = model_manager or ModelManager(
            device=self.config.device
        )

        self.model_loader = model_loader or ShapEModelLoader(
            device=self.model_manager.get_device()
        )

        self.prompt_processor = prompt_processor or PromptProcessor(
            min_length=self.config.min_prompt_length,
            max_length=self.config.max_prompt_length,
        )
        self.exporter = exporter or MeshExporter(
            output_dir=self.config.output_dir
        )
        self.performance_monitor = (
            performance_monitor or PerformanceMonitor()
        )
        self.mesh_validator = mesh_validator or MeshValidator()
        self.error_handler = error_handler or ErrorHandler()

        self.metadata_directory = Path(
            metadata_directory
            if metadata_directory is not None
            else self.config.metadata_dir
        )
        self.generation_fn = generation_fn
        self.inference_adapter = inference_adapter
        self.export_integrity_checker = (
            export_integrity_checker or ExportIntegrityChecker()
        )
        self.audit_log = audit_log or GenerationAuditLog(
            self.metadata_directory / "generation_audit.jsonl"
        )

    def _record_audit_event(
        self,
        run_id,
        event_type,
        status,
        stage,
        prompt=None,
        output_path=None,
        error_code=None,
        error_message=None,
    ):
        """Write an audit event without affecting generation."""
        try:
            event = GenerationAuditLog.create_event(
                run_id=run_id,
                event_type=event_type,
                status=status,
                stage=stage,
                prompt=prompt,
                output_path=output_path,
                error_code=error_code,
                error_message=error_message,
            )
            self.audit_log.append(event)
        except Exception:
            # Audit storage must never hide a generation result or error.
            pass

    def generate(
        self,
        prompt,
        file_format=None,
        filename=None,
        generation_fn=None,
    ):
        """Generate a mesh and convert failures into structured errors."""
        if file_format is None:
            file_format = self.config.default_format

        selected = False
        stage = "prompt_processing"

        self.performance_monitor.start()
        run_id = str(uuid4())
        audit_prompt = str(prompt) if prompt is not None else None
        self._record_audit_event(
            run_id=run_id,
            event_type="generation_started",
            status="started",
            stage=stage,
            prompt=audit_prompt,
        )

        try:
            processed = self.prompt_processor.process_prompt(prompt)

            stage = "model_selection"
            self.model_manager.select_model(self.MODEL_NAME)
            selected = True

            self.model_manager.update_status(
                self.MODEL_NAME,
                ModelStatus.LOADING,
            )

            generator_function = generation_fn or self.generation_fn

            if generator_function is None and self.inference_adapter is not None:
                stage = "model_inference"
                mesh = self.inference_adapter.generate_mesh(
                    processed.cleaned_prompt
                )
            else:
                stage = "model_loading"
                components = self.model_loader.load_components()

                stage = "model_inference"

                if generator_function is None:
                    raise GenerationError(
                        "No generation function configured. "
                        "Provide a Shap-E inference adapter.",
                        code=ErrorCode.CONFIGURATION_ERROR,
                        stage="configuration",
                    )

                mesh = generator_function(
                    processed.cleaned_prompt,
                    components,
                )

            stage = "mesh_validation"
            validation = self.mesh_validator.validate_or_raise(mesh)

            stage = "mesh_export"
            output_path = self.exporter.export(
                mesh,
                file_format=file_format,
                filename=filename,
            )

            stage = "export_integrity_check"
            export_integrity = self.export_integrity_checker.check(
                output_path
            )

            if not export_integrity.valid:
                raise ExportIntegrityError(export_integrity)

            stage = "model_status_update"
            self.model_manager.update_status(
                self.MODEL_NAME,
                ModelStatus.READY,
            )

            stage = "performance_monitoring"
            metrics = self.performance_monitor.stop()

            stage = "metadata_creation"
            metadata = GenerationMetadata(
                prompt=processed.cleaned_prompt,
                model_name=self.MODEL_NAME,
                output_path=str(output_path),
                file_format=file_format.lower(),
                generation_time_seconds=metrics.elapsed_seconds,
                status="success",
                extra={
                    "device": self.model_manager.get_device(),
                    "word_count": processed.word_count,
                    "character_count": processed.character_count,
                    "performance": metrics.to_dict(),
                    "validation": validation.to_dict(),
                    "export_integrity": export_integrity.to_dict(),
                },
            )

            stage = "metadata_saving"
            metadata.save(self.metadata_directory)
            self._record_audit_event(
                run_id=run_id,
                event_type="generation_completed",
                status="success",
                stage="completed",
                prompt=processed.cleaned_prompt,
                output_path=output_path,
            )

            return GenerationResult(
                output_path=output_path,
                metadata=metadata,
                performance=metrics,
                processed_prompt=processed,
                validation=validation,
                export_integrity=export_integrity,
            )

        except Exception as exc:
            if self.performance_monitor.is_running:
                try:
                    self.performance_monitor.stop(error=exc)
                except Exception:
                    pass

            if selected:
                try:
                    self.model_manager.update_status(
                        self.MODEL_NAME,
                        ModelStatus.FAILED,
                    )
                except Exception:
                    pass

            error = self.error_handler.handle(
                exc,
                stage=stage,
                context={"model": self.MODEL_NAME},
            )

            error_code = getattr(error, "code", None)
            error_code = getattr(error_code, "value", error_code)
            self._record_audit_event(
                run_id=run_id,
                event_type="generation_failed",
                status="failed",
                stage=getattr(error, "stage", None) or stage,
                prompt=audit_prompt,
                error_code=(
                    str(error_code) if error_code is not None else None
                ),
                error_message=str(error),
            )

            if error is exc:
                raise

            raise error from exc
