import json

import trimesh

from ai_generation.asset_integrity import ExportIntegrityChecker


def test_valid_obj_export_passes_integrity_check(tmp_path):
    mesh = trimesh.creation.box()
    path = tmp_path / "box.obj"
    mesh.export(path)

    report = ExportIntegrityChecker().check(path)

    assert report.valid is True
    assert report.vertex_count > 0
    assert report.face_count > 0
    assert report.file_size_bytes > 0
    assert report.file_format == ".obj"


def test_valid_glb_export_passes_integrity_check(tmp_path):
    mesh = trimesh.creation.box()
    path = tmp_path / "box.glb"
    mesh.export(path)

    report = ExportIntegrityChecker().check(path)

    assert report.valid is True
    assert report.vertex_count > 0
    assert report.face_count > 0
    assert report.file_size_bytes > 0
    assert report.file_format == ".glb"


def test_missing_export_file_is_rejected(tmp_path):
    path = tmp_path / "missing.obj"

    report = ExportIntegrityChecker().check(path)

    assert report.valid is False
    assert "Exported file does not exist." in report.errors


def test_unsupported_export_format_is_rejected(tmp_path):
    path = tmp_path / "model.stl"

    report = ExportIntegrityChecker().check(path)

    assert report.valid is False
    assert "Unsupported export format. Use OBJ or GLB." in report.errors


def test_empty_export_file_is_rejected(tmp_path):
    path = tmp_path / "empty.obj"
    path.write_bytes(b"")

    report = ExportIntegrityChecker().check(path)

    assert report.valid is False
    assert "Exported file is empty." in report.errors


def test_corrupted_export_file_is_rejected(tmp_path):
    path = tmp_path / "corrupted.obj"
    path.write_text("this is not a valid OBJ mesh", encoding="utf-8")

    report = ExportIntegrityChecker().check(path)

    assert report.valid is False
    assert report.errors


def test_integrity_report_is_json_serializable(tmp_path):
    mesh = trimesh.creation.box()
    path = tmp_path / "box.obj"
    mesh.export(path)

    report = ExportIntegrityChecker().check(path)

    data = json.loads(json.dumps(report.to_dict()))

    assert data["valid"] is True
    assert isinstance(data["errors"], list)
    assert isinstance(data["warnings"], list)
    assert data["vertex_count"] > 0
    assert data["face_count"] > 0


def test_checker_does_not_modify_original_mesh(tmp_path):
    mesh = trimesh.creation.box()
    original_vertices = mesh.vertices.copy()
    original_faces = mesh.faces.copy()

    path = tmp_path / "box.obj"
    mesh.export(path)

    ExportIntegrityChecker().check(path)

    assert (mesh.vertices == original_vertices).all()
    assert (mesh.faces == original_faces).all()
