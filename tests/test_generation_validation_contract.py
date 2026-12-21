import json

import pytest
import trimesh

from ai_generation.generation_validator import (
    MeshValidator,
    MeshValidationError,
)


def create_open_box():
    box = trimesh.creation.box()
    return trimesh.Trimesh(
        vertices=box.vertices.copy(),
        faces=box.faces[:-1].copy(),
        process=False,
    )


def test_valid_mesh_report_has_expected_structure():
    mesh = trimesh.creation.box()
    report = MeshValidator().validate(mesh)

    assert report.valid is True
    assert report.errors == ()
    assert isinstance(report.warnings, tuple)
    assert report.vertex_count == len(mesh.vertices)
    assert report.face_count == len(mesh.faces)
    assert report.is_watertight is True


def test_validation_report_is_json_serializable():
    mesh = trimesh.creation.box()
    report = MeshValidator().validate(mesh)

    restored = json.loads(json.dumps(report.to_dict()))

    assert restored["valid"] is True
    assert isinstance(restored["errors"], list)
    assert isinstance(restored["warnings"], list)


def test_invalid_input_returns_serializable_report():
    report = MeshValidator().validate("not a mesh")

    assert report.valid is False
    assert report.errors
    assert "Input must be a trimesh.Trimesh object" in report.errors
    assert isinstance(report.to_dict()["errors"], list)


def test_open_mesh_report_preserves_warning_information():
    mesh = create_open_box()
    report = MeshValidator().validate(mesh)

    assert report.valid is True
    assert report.is_watertight is False
    assert report.warnings


def test_open_mesh_validation_report_is_not_validated_as_watertight():
    mesh = create_open_box()
    report = MeshValidator().validate(mesh)

    assert report.is_watertight is False
    assert report.valid is True
    assert len(report.warnings) > 0
