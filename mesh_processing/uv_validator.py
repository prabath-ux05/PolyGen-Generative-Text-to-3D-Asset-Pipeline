
"""Validate UV coordinates on 3D meshes."""

import numpy as np
import trimesh


def validate_uv(mesh: trimesh.Trimesh) -> dict:
    """
    Validate UV coordinates, including dimensions, range and degenerate faces.

    Returns a JSON-compatible validation report.
    """

    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Expected a trimesh.Trimesh object.")

    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise ValueError("Cannot validate UVs on an empty mesh.")

    warnings = []
    visual = mesh.visual
    uv = getattr(visual, "uv", None)

    if uv is None:
        return {
            "has_uv": False,
            "is_valid": False,
            "uv_count": 0,
            "expected_count": len(mesh.vertices),
            "degenerate_face_count": 0,
            "quality_status": "warning",
            "warnings": ["Mesh does not contain UV coordinates."],
        }

    uv = np.asarray(uv)
    degenerate_face_count = 0

    if uv.ndim != 2 or uv.shape[1] != 2:
        warnings.append("UV coordinates must have exactly two components.")

    elif len(uv) != len(mesh.vertices):
        warnings.append(
            "UV coordinate count does not match the vertex count."
        )

    elif not np.isfinite(uv).all():
        warnings.append("UV coordinates contain non-finite values.")

    else:
        if np.any(uv < 0) or np.any(uv > 1):
            warnings.append(
                "UV coordinates extend outside the [0, 1] range."
            )

        # Calculate the UV area of every triangular face.
        face_uv = uv[mesh.faces]

        edge_1 = face_uv[:, 1] - face_uv[:, 0]
        edge_2 = face_uv[:, 2] - face_uv[:, 0]

        uv_areas = 0.5 * np.abs(
            edge_1[:, 0] * edge_2[:, 1]
            - edge_1[:, 1] * edge_2[:, 0]
        )

        degenerate_face_count = int(
            np.count_nonzero(uv_areas <= 1e-10)
        )

        if degenerate_face_count > 0:
            warnings.append(
                f"{degenerate_face_count} faces have degenerate UV coordinates."
            )

    is_valid = len(warnings) == 0

    return {
        "has_uv": True,
        "is_valid": is_valid,
        "uv_count": len(uv),
        "expected_count": len(mesh.vertices),
        "degenerate_face_count": degenerate_face_count,
        "quality_status": "good" if is_valid else "warning",
        "warnings": warnings,
    }
