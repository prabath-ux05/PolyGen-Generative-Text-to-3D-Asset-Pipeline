from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import trimesh


@dataclass(frozen=True)
class ExportIntegrityReport:
    valid: bool
    file_path: str
    file_format: str
    file_size_bytes: int
    vertex_count: int
    face_count: int
    is_watertight: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self):
        data = asdict(self)
        data["errors"] = list(self.errors)
        data["warnings"] = list(self.warnings)
        return data


class ExportIntegrityError(RuntimeError):
    """Raised when an exported 3D asset fails integrity checking."""

    def __init__(self, report):
        self.report = report
        details = "; ".join(report.errors) or "Unknown integrity failure"
        super().__init__(f"Exported asset failed integrity checking: {details}")


class ExportIntegrityChecker:
    """
    Checks exported OBJ and GLB files by loading them again
    and inspecting the resulting mesh.
    """

    SUPPORTED_FORMATS = {".obj", ".glb"}

    def _invalid_report(
        self,
        path,
        file_format="",
        file_size=0,
        errors=(),
    ):
        return ExportIntegrityReport(
            valid=False,
            file_path=str(path),
            file_format=file_format,
            file_size_bytes=file_size,
            vertex_count=0,
            face_count=0,
            is_watertight=False,
            errors=tuple(errors),
            warnings=(),
        )

    def check(self, file_path):
        path = Path(file_path)
        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_FORMATS:
            return self._invalid_report(
                path,
                file_format=extension,
                errors=("Unsupported export format. Use OBJ or GLB.",),
            )

        if not path.exists() or not path.is_file():
            return self._invalid_report(
                path,
                file_format=extension,
                errors=("Exported file does not exist.",),
            )

        file_size = path.stat().st_size

        if file_size <= 0:
            return self._invalid_report(
                path,
                file_format=extension,
                file_size=file_size,
                errors=("Exported file is empty.",),
            )

        try:
            mesh = trimesh.load(
                path,
                force="mesh",
                process=False,
            )
        except Exception as exc:
            return self._invalid_report(
                path,
                file_format=extension,
                file_size=file_size,
                errors=(f"Unable to reload exported mesh: {exc}",),
            )

        if not isinstance(mesh, trimesh.Trimesh):
            return self._invalid_report(
                path,
                file_format=extension,
                file_size=file_size,
                errors=("Reloaded file did not contain a valid mesh.",),
            )

        errors = []
        warnings = []

        vertex_count = len(mesh.vertices)
        face_count = len(mesh.faces)

        if vertex_count == 0:
            errors.append("Exported mesh contains no vertices.")

        if face_count == 0:
            errors.append("Exported mesh contains no faces.")

        if vertex_count > 0:
            if not np.isfinite(mesh.vertices).all():
                errors.append("Exported mesh contains non-finite vertices.")

        if face_count > 0:
            if mesh.faces.ndim != 2 or mesh.faces.shape[1] != 3:
                errors.append("Exported mesh has an invalid face structure.")

        is_watertight = bool(mesh.is_watertight)

        if not is_watertight:
            warnings.append("Exported mesh is not watertight.")

        return ExportIntegrityReport(
            valid=len(errors) == 0,
            file_path=str(path),
            file_format=extension,
            file_size_bytes=file_size,
            vertex_count=vertex_count,
            face_count=face_count,
            is_watertight=is_watertight,
            errors=tuple(errors),
            warnings=tuple(warnings),
        )
