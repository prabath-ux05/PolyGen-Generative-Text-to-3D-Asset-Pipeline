
from dataclasses import dataclass

import numpy as np
import trimesh


class MeshValidationError(ValueError):
    """Raised when a generated mesh is invalid."""


@dataclass(frozen=True)
class MeshValidationReport:
    valid: bool
    errors: tuple
    warnings: tuple
    vertex_count: int
    face_count: int
    is_watertight: bool

    def to_dict(self):
        return {
            "valid": self.valid,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "vertex_count": self.vertex_count,
            "face_count": self.face_count,
            "is_watertight": self.is_watertight,
        }


class MeshValidator:

    def __init__(
        self,
        min_vertices=3,
        min_faces=1,
        require_watertight=False,
    ):
        if min_vertices < 3:
            raise ValueError("min_vertices must be at least 3")

        if min_faces < 1:
            raise ValueError("min_faces must be at least 1")

        self.min_vertices = min_vertices
        self.min_faces = min_faces
        self.require_watertight = require_watertight

    def validate(self, mesh):

        errors = []
        warnings = []

        if not isinstance(mesh, trimesh.Trimesh):
            errors.append("Input must be a trimesh.Trimesh object")

            return MeshValidationReport(
                valid=False,
                errors=tuple(errors),
                warnings=tuple(warnings),
                vertex_count=0,
                face_count=0,
                is_watertight=False,
            )

        vertex_count = len(mesh.vertices)
        face_count = len(mesh.faces)
        is_watertight = bool(mesh.is_watertight)

        if vertex_count == 0 or face_count == 0:
            errors.append("Mesh is empty")

        if vertex_count < self.min_vertices:
            errors.append("Mesh has too few vertices")

        if face_count < self.min_faces:
            errors.append("Mesh has too few faces")

        vertices_valid = False
        faces_valid = False

        if vertex_count > 0:
            vertices = np.asarray(mesh.vertices)

            vertices_valid = (
                vertices.ndim == 2
                and vertices.shape[1] == 3
                and np.isfinite(vertices).all()
            )

            if not vertices_valid:
                errors.append(
                    "Mesh contains non-finite or invalid vertices"
                )

        if face_count > 0:
            faces = np.asarray(mesh.faces)

            faces_valid = (
                faces.ndim == 2
                and faces.shape[1] == 3
                and np.issubdtype(faces.dtype, np.integer)
            )

            if not faces_valid:
                errors.append("Mesh contains invalid face data")

            elif vertex_count > 0:
                if faces.min() < 0 or faces.max() >= vertex_count:
                    errors.append("Mesh contains invalid face indices")
                    faces_valid = False

        if vertices_valid:
            unique_vertices = np.unique(
                np.asarray(mesh.vertices), axis=0
            )

            if len(unique_vertices) < vertex_count:
                warnings.append("Mesh contains duplicate vertices")

        if faces_valid:
            sorted_faces = np.sort(
                np.asarray(mesh.faces), axis=1
            )

            unique_faces = np.unique(
                sorted_faces, axis=0
            )

            if len(unique_faces) < face_count:
                warnings.append("Mesh contains duplicate faces")

        if not is_watertight:
            message = "Mesh is not watertight"

            if self.require_watertight:
                errors.append(message)
            else:
                warnings.append(message)

        if vertices_valid and faces_valid and face_count > 0:
            areas = np.asarray(mesh.area_faces)

            if not np.isfinite(areas).all():
                errors.append("Mesh contains non-finite face areas")

            elif np.any(areas <= 1e-12):
                warnings.append("Mesh contains degenerate faces")

            components = mesh.split(only_watertight=False)

            if len(components) > 1:
                warnings.append(
                    "Mesh contains disconnected components"
                )

        return MeshValidationReport(
            valid=len(errors) == 0,
            errors=tuple(errors),
            warnings=tuple(warnings),
            vertex_count=vertex_count,
            face_count=face_count,
            is_watertight=is_watertight,
        )

    def validate_or_raise(self, mesh):
        report = self.validate(mesh)

        if not report.valid:
            raise MeshValidationError(
                "; ".join(report.errors)
            )

        return report
