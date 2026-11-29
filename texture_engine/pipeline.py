"""End-to-end mesh texturing and export pipeline."""

from pathlib import Path

import trimesh

from mesh_processing.mesh_loader import load_mesh
from mesh_processing.mesh_inspector import inspect_mesh
from mesh_processing.mesh_exporter import export_mesh
from mesh_processing.uv_validator import validate_uv
from texture_engine.texture_applier import apply_texture


def process_mesh(
    mesh: trimesh.Trimesh,
    texture_path: str | Path,
    output_path: str | Path,
    metallic_factor: float = 0.0,
    roughness_factor: float = 1.0,
    input_metadata: dict | None = None,
) -> dict:
    """
    Apply texture and PBR material to an in-memory mesh and export it.

    Workflow:
        1. Validate the input mesh
        2. Inspect mesh
        3. Validate original UV coordinates
        4. Apply texture and PBR material
        5. Validate final UV coordinates
        6. Export GLB
        7. Return processing report
    """

    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Input mesh must be a trimesh.Trimesh object.")

    if mesh.is_empty:
        raise ValueError("Input mesh is empty.")

    # Step 1: Inspect the original mesh.
    mesh_report = inspect_mesh(mesh)

    # Step 2: Validate original UV coordinates.
    original_uv_report = validate_uv(mesh)

    # Step 3: Apply texture and PBR material.
    textured_mesh, texture_report = apply_texture(
        mesh=mesh,
        texture_path=texture_path,
        metallic_factor=metallic_factor,
        roughness_factor=roughness_factor,
    )

    # Step 4: Validate final UV coordinates.
    final_uv_report = validate_uv(textured_mesh)

    if not final_uv_report["is_valid"]:
        raise RuntimeError(
            "Final UV validation failed: "
            + "; ".join(final_uv_report["warnings"])
        )

    # Step 5: Export and verify final model.
    export_report = export_mesh(
        mesh=textured_mesh,
        output_path=output_path,
    )

    # Step 6: Return processing report.
    return {
        "success": True,
        "input_mesh": input_metadata,
        "mesh_inspection": mesh_report,
        "original_uv_validation": original_uv_report,
        "texture_application": texture_report,
        "final_uv_validation": final_uv_report,
        "export": export_report,
        "output_file": export_report["file_path"],
        "warnings": mesh_report["warnings"],
    }


def process_asset(
    mesh_path: str | Path,
    texture_path: str | Path,
    output_path: str | Path,
    metallic_factor: float = 0.0,
    roughness_factor: float = 1.0,
) -> dict:
    """
    Load a mesh from disk, apply texture and PBR material, and export GLB.

    This preserves the original file-based workflow while reusing
    the in-memory mesh processing pipeline.
    """

    # Step 1: Load the input mesh.
    load_result = load_mesh(mesh_path)

    # Step 2: Process the loaded mesh.
    return process_mesh(
        mesh=load_result.mesh,
        texture_path=texture_path,
        output_path=output_path,
        metallic_factor=metallic_factor,
        roughness_factor=roughness_factor,
        input_metadata=load_result.metadata,
    )