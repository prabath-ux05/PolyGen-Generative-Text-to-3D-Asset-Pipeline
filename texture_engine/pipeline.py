
"""End-to-end mesh processing, texturing and export pipeline."""

from pathlib import Path

import numpy as np
import trimesh

from mesh_processing.mesh_loader import load_mesh
from mesh_processing.mesh_inspector import inspect_mesh
from mesh_processing.mesh_exporter import export_mesh
from mesh_processing.mesh_repair import repair_mesh
from mesh_processing.mesh_optimizer import optimize_mesh
from mesh_processing.uv_validator import validate_uv
from texture_engine.texture_applier import apply_texture


def process_mesh(
    mesh: trimesh.Trimesh,
    texture_path: str | Path,
    output_path: str | Path,
    metallic_factor: float = 0.0,
    roughness_factor: float = 1.0,
    input_metadata: dict | None = None,
    target_face_count: int | None = None,
    reduction_percent: float | None = None,
) -> dict:
    """
    Inspect, repair, optionally optimize, texture and export a mesh.

    The original mesh is never modified.
    """

    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Input mesh must be a trimesh.Trimesh object.")

    if mesh.is_empty or len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise ValueError("Input mesh is empty.")

    if not np.isfinite(mesh.vertices).all():
        raise ValueError("Input mesh contains non-finite vertex coordinates.")

    if target_face_count is not None and reduction_percent is not None:
        raise ValueError(
            "Specify target_face_count or reduction_percent, not both."
        )

    # Step 1: Inspect the original mesh.
    mesh_report = inspect_mesh(mesh)

    # Step 2: Repair a copy of the mesh.
    repair_report = repair_mesh(mesh)
    working_mesh = repair_report["mesh"]

    # Step 3: Optionally optimize the repaired mesh.
    optimization_report = None

    if target_face_count is not None or reduction_percent is not None:
        optimization_report = optimize_mesh(
            working_mesh,
            target_face_count=target_face_count,
            reduction_percent=reduction_percent,
        )

        if optimization_report["success"]:
            working_mesh = optimization_report["mesh"]

    # Step 4: Validate original UV coordinates.
    original_uv_report = validate_uv(working_mesh)

    # Step 5: Apply texture and PBR material.
    textured_mesh, texture_report = apply_texture(
        mesh=working_mesh,
        texture_path=texture_path,
        metallic_factor=metallic_factor,
        roughness_factor=roughness_factor,
    )

    if not texture_report["success"]:
        raise RuntimeError("Texture application failed.")

    # Step 6: Validate final UV coordinates.
    final_uv_report = validate_uv(textured_mesh)

    if not final_uv_report["is_valid"]:
        raise RuntimeError(
            "Final UV validation failed: "
            + "; ".join(final_uv_report["warnings"])
        )

    # Step 7: Export and verify the final model.
    export_report = export_mesh(
        mesh=textured_mesh,
        output_path=output_path,
    )

    if not export_report["success"] or not export_report["verified"]:
        raise RuntimeError("GLB export verification failed.")

    # Step 8: Collect processing warnings.
    warnings = list(mesh_report.get("warnings", []))

    if not repair_report["success"]:
        warnings.append("Mesh repair did not complete successfully.")

    if optimization_report is not None and not optimization_report["success"]:
        warnings.append(
            "Mesh optimization failed; the repaired mesh was retained: "
            + str(optimization_report["error"])
        )

    return {
        "success": True,
        "input_mesh": input_metadata,
        "mesh_inspection": mesh_report,
        "mesh_repair": {
            "success": repair_report["success"],
            "before": repair_report["before"],
            "after": repair_report["after"],
            "changes": repair_report["changes"],
        },
        "mesh_optimization": (
            {
                "success": optimization_report["success"],
                "before": optimization_report["before"],
                "after": optimization_report["after"],
                "changes": optimization_report["changes"],
                "error": optimization_report["error"],
            }
            if optimization_report is not None
            else None
        ),
        "original_uv_validation": original_uv_report,
        "texture_application": texture_report,
        "final_uv_validation": final_uv_report,
        "export": export_report,
        "output_file": export_report["file_path"],
        "warnings": warnings,
    }


def process_asset(
    mesh_path: str | Path,
    texture_path: str | Path,
    output_path: str | Path,
    metallic_factor: float = 0.0,
    roughness_factor: float = 1.0,
    target_face_count: int | None = None,
    reduction_percent: float | None = None,
) -> dict:
    """
    Load a mesh from disk and run the complete processing pipeline.
    """

    load_result = load_mesh(mesh_path)

    return process_mesh(
        mesh=load_result.mesh,
        texture_path=texture_path,
        output_path=output_path,
        metallic_factor=metallic_factor,
        roughness_factor=roughness_factor,
        input_metadata=load_result.metadata,
        target_face_count=target_face_count,
        reduction_percent=reduction_percent,
    )
