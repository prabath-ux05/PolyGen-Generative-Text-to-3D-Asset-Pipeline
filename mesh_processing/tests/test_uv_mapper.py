"""Tests for UV coordinate generation."""

import numpy as np
import pytest
import trimesh

from mesh_processing.uv_mapper import generate_uv


def test_generate_uv_for_box():
    mesh = trimesh.creation.box()

    mapped_mesh = generate_uv(mesh)
    uv = mapped_mesh.visual.uv

    assert uv is not None
    assert uv.shape == (len(mesh.faces) * 3, 2)
    assert np.all(uv >= 0)
    assert np.all(uv <= 1)


def test_generated_uv_coordinates_are_normalized():
    mesh = trimesh.creation.box(extents=[2, 4, 6])

    mapped_mesh = generate_uv(mesh)
    uv = mapped_mesh.visual.uv

    assert uv.shape == (len(mesh.faces) * 3, 2)
    assert np.allclose(uv.min(axis=0), [0, 0])
    assert np.allclose(uv.max(axis=0), [1, 1])


def test_original_mesh_is_not_modified():
    mesh = trimesh.creation.box()

    original_visual = mesh.visual
    original_uv = getattr(mesh.visual, "uv", None)

    mapped_mesh = generate_uv(mesh)

    assert mapped_mesh is not mesh
    assert mesh.visual is original_visual
    assert getattr(mesh.visual, "uv", None) is original_uv


def test_generate_uv_for_flat_mesh():
    mesh = trimesh.creation.box(extents=[2, 2, 0])

    mapped_mesh = generate_uv(mesh)
    uv = mapped_mesh.visual.uv

    assert uv is not None
    assert np.isfinite(uv).all()
    assert np.all(uv >= 0)
    assert np.all(uv <= 1)


def test_generate_uv_with_spherical_strategy():
    mesh = trimesh.creation.icosphere(subdivisions=2)

    mapped_mesh = generate_uv(mesh, strategy="spherical")
    uv = mapped_mesh.visual.uv

    assert uv.shape == (len(mesh.vertices), 2)
    assert np.isfinite(uv).all()
    assert np.all(uv >= 0)
    assert np.all(uv <= 1)


def test_generate_uv_with_cylindrical_strategy():
    mesh = trimesh.creation.cylinder(radius=1, height=2)

    mapped_mesh = generate_uv(mesh, strategy="cylindrical")
    uv = mapped_mesh.visual.uv

    assert uv.shape == (len(mesh.vertices), 2)
    assert np.isfinite(uv).all()
    assert np.all(uv >= 0)
    assert np.all(uv <= 1)


def test_generate_uv_with_unsupported_strategy():
    mesh = trimesh.creation.box()

    with pytest.raises(ValueError, match="Unsupported UV strategy"):
        generate_uv(mesh, strategy="invalid")


def test_generate_uv_for_empty_mesh():
    mesh = trimesh.Trimesh(
        vertices=np.empty((0, 3)),
        faces=np.empty((0, 3), dtype=int),
    )

    with pytest.raises(ValueError, match="empty mesh"):
        generate_uv(mesh)


def test_generate_uv_with_invalid_input():
    with pytest.raises(TypeError, match="Trimesh"):
        generate_uv("not a mesh")


def test_generate_uv_with_non_finite_vertices():
    mesh = trimesh.creation.box()
    mesh.vertices[0] = [np.nan, 0, 0]

    with pytest.raises(ValueError, match="non-finite"):
        generate_uv(mesh)


def test_spherical_mapping_rejects_center_vertex():
    mesh = trimesh.Trimesh(
        vertices=[
            [0, 0, 0],
            [2, 0, 0],
            [0, 2, 0],
            [1, 1, 0],
        ],
        faces=[
            [0, 1, 3],
            [0, 3, 2],
            [1, 2, 3],
        ],
    )

    with pytest.raises(ValueError, match="mesh center"):
        generate_uv(mesh, strategy="spherical")


def test_cylindrical_mapping_rejects_zero_height():
    mesh = trimesh.creation.box(extents=[2, 2, 0])

    with pytest.raises(ValueError, match="non-zero height"):
        generate_uv(mesh, strategy="cylindrical")