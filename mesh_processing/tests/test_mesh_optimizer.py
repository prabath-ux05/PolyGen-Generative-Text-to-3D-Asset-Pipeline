
"""Tests for mesh optimization and polygon reduction."""

import numpy as np
import pytest
import trimesh

from mesh_processing.mesh_optimizer import optimize_mesh


def test_optimize_mesh_reduces_faces():
    """Mesh optimization should reduce face count."""
    mesh = trimesh.creation.icosphere(subdivisions=3)

    result = optimize_mesh(mesh, reduction_percent=50)

    assert result["success"] is True
    assert result["error"] is None
    assert result["after"]["face_count"] < result["before"]["face_count"]
    assert result["mesh"].is_watertight


def test_optimize_mesh_target_face_count():
    """Optimizer should support a configurable target face count."""
    mesh = trimesh.creation.icosphere(subdivisions=3)

    result = optimize_mesh(mesh, target_face_count=500)

    assert result["success"] is True
    assert result["after"]["face_count"] <= 1280
    assert result["after"]["face_count"] < result["before"]["face_count"]


def test_optimize_mesh_does_not_increase_faces():
    """Optimizer should skip unnecessary geometry reduction."""
    mesh = trimesh.creation.box()

    result = optimize_mesh(mesh, target_face_count=100)

    assert result["success"] is True
    assert result["after"]["face_count"] == result["before"]["face_count"]


def test_optimize_mesh_preserves_original():
    """Optimization must not modify the source mesh."""
    mesh = trimesh.creation.icosphere(subdivisions=3)

    original_vertices = mesh.vertices.copy()
    original_faces = mesh.faces.copy()

    result = optimize_mesh(mesh, reduction_percent=50)

    assert result["success"] is True
    assert np.array_equal(mesh.vertices, original_vertices)
    assert np.array_equal(mesh.faces, original_faces)
    assert result["mesh"] is not mesh


def test_optimize_mesh_reports_statistics():
    """Before and after reports should contain geometry statistics."""
    mesh = trimesh.creation.icosphere(subdivisions=2)

    result = optimize_mesh(mesh, reduction_percent=30)

    assert "vertex_count" in result["before"]
    assert "face_count" in result["before"]
    assert "vertex_count" in result["after"]
    assert "face_count" in result["after"]
    assert "faces_removed" in result["changes"]
    assert "vertices_removed" in result["changes"]
    assert "face_reduction_percent" in result["changes"]


def test_optimize_mesh_invalid_input():
    """Non-Trimesh inputs should be rejected."""
    with pytest.raises(TypeError, match="Trimesh"):
        optimize_mesh("not a mesh", reduction_percent=50)


def test_optimize_mesh_empty_mesh():
    """Empty meshes should be rejected."""
    with pytest.raises(ValueError, match="empty"):
        optimize_mesh(trimesh.Trimesh(), reduction_percent=50)


def test_optimize_mesh_requires_target():
    """A reduction target must be provided."""
    with pytest.raises(ValueError, match="required"):
        optimize_mesh(trimesh.creation.box())


def test_optimize_mesh_rejects_conflicting_targets():
    """Both target options cannot be specified together."""
    with pytest.raises(ValueError, match="not both"):
        optimize_mesh(
            trimesh.creation.box(),
            target_face_count=6,
            reduction_percent=50,
        )


def test_optimize_mesh_rejects_invalid_reduction():
    """Reduction percentage must be between 0 and 100."""
    with pytest.raises(ValueError, match="between 0 and 100"):
        optimize_mesh(
            trimesh.creation.box(),
            reduction_percent=100,
        )


def test_optimize_mesh_failure_preserves_original(monkeypatch):
    """A simplification failure should return the original geometry."""
    mesh = trimesh.creation.icosphere(subdivisions=2)

    original_vertices = mesh.vertices.copy()
    original_faces = mesh.faces.copy()

    def failing_simplification(self, **kwargs):
        raise RuntimeError("Simulated simplification failure")

    monkeypatch.setattr(
        trimesh.Trimesh,
        "simplify_quadric_decimation",
        failing_simplification,
    )

    result = optimize_mesh(mesh, reduction_percent=50)

    assert result["success"] is False
    assert "Simulated simplification failure" in result["error"]
    assert np.array_equal(result["mesh"].vertices, original_vertices)
    assert np.array_equal(result["mesh"].faces, original_faces)
    assert result["changes"]["faces_removed"] == 0
