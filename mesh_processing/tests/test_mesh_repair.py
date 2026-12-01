"""Tests for mesh repair utilities."""

import pytest
import trimesh

from mesh_processing.mesh_repair import repair_mesh


def test_repair_valid_mesh():
    """A valid cube should remain valid after repair."""
    mesh = trimesh.creation.box()

    result = repair_mesh(mesh)

    assert result["success"] is True
    assert result["mesh"].is_watertight
    assert result["mesh"].is_winding_consistent
    assert result["before"]["is_watertight"] is True
    assert result["after"]["is_watertight"] is True


def test_repair_inverted_mesh():
    """An inverted watertight mesh should have its orientation repaired."""
    mesh = trimesh.creation.box()
    mesh.invert()

    original_volume = mesh.volume

    result = repair_mesh(mesh)

    repaired = result["mesh"]

    assert repaired.volume > 0
    assert mesh.volume == pytest.approx(original_volume)
    assert repaired.is_watertight


def test_repair_does_not_modify_original_mesh():
    """Repair must leave the original mesh unchanged."""
    mesh = trimesh.creation.box()
    original_faces = mesh.faces.copy()
    original_vertices = mesh.vertices.copy()

    result = repair_mesh(mesh)

    assert (mesh.faces == original_faces).all()
    assert (mesh.vertices == original_vertices).all()
    assert result["mesh"] is not mesh


def test_repair_empty_mesh():
    """Empty meshes should be rejected."""
    mesh = trimesh.Trimesh()

    with pytest.raises(ValueError, match="empty"):
        repair_mesh(mesh)


def test_repair_invalid_input():
    """Non-mesh inputs should be rejected."""
    with pytest.raises(TypeError, match="Trimesh"):
        repair_mesh("not a mesh")