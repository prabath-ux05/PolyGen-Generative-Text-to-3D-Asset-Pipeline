
"""Mesh optimization and polygon reduction utilities."""

import trimesh

from mesh_processing.mesh_inspector import inspect_mesh
from mesh_processing.mesh_repair import repair_mesh


def optimize_mesh(
    mesh: trimesh.Trimesh,
    target_face_count: int | None = None,
    reduction_percent: float | None = None,
    aggression: int = 7,
) -> dict:
    """
    Optimize a mesh while preserving the original geometry.

    Specify either target_face_count or reduction_percent.
    Returns the optimized mesh and before/after quality reports.
    """

    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Expected a trimesh.Trimesh object.")

    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise ValueError("Cannot optimize an empty mesh.")

    if target_face_count is not None and reduction_percent is not None:
        raise ValueError(
            "Specify target_face_count or reduction_percent, not both."
        )

    if target_face_count is None and reduction_percent is None:
        raise ValueError(
            "A target_face_count or reduction_percent is required."
        )

    if target_face_count is not None:
        if not isinstance(target_face_count, int) or isinstance(
            target_face_count, bool
        ):
            raise TypeError("target_face_count must be an integer.")

        if target_face_count < 4:
            raise ValueError("target_face_count must be at least 4.")

    if reduction_percent is not None:
        if not isinstance(reduction_percent, (int, float)):
            raise TypeError("reduction_percent must be numeric.")

        if not 0 < reduction_percent < 100:
            raise ValueError("reduction_percent must be between 0 and 100.")

    if not isinstance(aggression, int) or isinstance(aggression, bool):
        raise TypeError("aggression must be an integer.")

    if not 0 <= aggression <= 10:
        raise ValueError("aggression must be between 0 and 10.")

    original = mesh.copy()
    before = inspect_mesh(original)

    try:
        # Remove unnecessary geometry from the working copy.
        optimized = original.copy()

        optimized.update_faces(
            optimized.unique_faces()
        )
        optimized.update_faces(
            optimized.nondegenerate_faces()
        )
        optimized.remove_unreferenced_vertices()

        if len(optimized.faces) < 4:
            raise ValueError("Mesh has too few valid faces to optimize.")

        # Correct normals and winding on the working copy.
        optimized = repair_mesh(optimized)["mesh"]

        current_face_count = len(optimized.faces)

        if target_face_count is not None:
            target = target_face_count
        elif reduction_percent is not None:
            target = max(
                4,
                int(current_face_count * (1 - reduction_percent / 100))
            )
        else:
            target = current_face_count

        # Never increase polygon count or unnecessarily simplify.
        target = min(target, current_face_count)

        if target < current_face_count:
            optimized = optimized.simplify_quadric_decimation(
                face_count=target,
                aggression=aggression,
            )

        # Remove any unreferenced vertices left by simplification.
        optimized.remove_unreferenced_vertices()

        if len(optimized.vertices) == 0 or len(optimized.faces) == 0:
            raise ValueError("Optimization produced an empty mesh.")

        after = inspect_mesh(optimized)

        if after["degenerate_face_count"] > 0:
            raise ValueError("Optimized mesh contains degenerate faces.")

        if not after["is_winding_consistent"]:
            raise ValueError("Optimized mesh has inconsistent face winding.")

        return {
            "mesh": optimized,
            "before": before,
            "after": after,
            "success": True,
            "error": None,
            "changes": {
                "vertices_removed": (
                    before["vertex_count"] - after["vertex_count"]
                ),
                "faces_removed": (
                    before["face_count"] - after["face_count"]
                ),
                "face_reduction_percent": (
                    (
                        before["face_count"] - after["face_count"]
                    ) / before["face_count"] * 100
                ),
            },
        }

    except Exception as exc:
        # Return a fresh copy of the original geometry on failure.
        return {
            "mesh": original,
            "before": before,
            "after": before,
            "success": False,
            "error": str(exc),
            "changes": {
                "vertices_removed": 0,
                "faces_removed": 0,
                "face_reduction_percent": 0.0,
            },
        }
