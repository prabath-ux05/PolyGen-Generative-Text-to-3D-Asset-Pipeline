"""Safe mesh repair utilities."""

import trimesh


def repair_mesh(mesh: trimesh.Trimesh) -> dict:
    """
    Repair mesh face winding and normals without modifying the original mesh.

    Returns a repaired mesh and a repair report.
    """

    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Expected a trimesh.Trimesh object.")

    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise ValueError("Cannot repair an empty mesh.")

    # Work on a copy to preserve the source mesh.
    repaired = mesh.copy()

    before = {
        "is_winding_consistent": bool(repaired.is_winding_consistent),
        "is_watertight": bool(repaired.is_watertight),
    }

    # Repair face winding and normal orientation.
    trimesh.repair.fix_normals(repaired)

    after = {
        "is_winding_consistent": bool(repaired.is_winding_consistent),
        "is_watertight": bool(repaired.is_watertight),
    }

    changes = []

    if before["is_winding_consistent"] != after["is_winding_consistent"]:
        changes.append("Face winding consistency corrected.")

    if before["is_watertight"] != after["is_watertight"]:
        changes.append("Watertightness status changed.")

    return {
        "mesh": repaired,
        "before": before,
        "after": after,
        "changes": changes,
        "success": True,
    }