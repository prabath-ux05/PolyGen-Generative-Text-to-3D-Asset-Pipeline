"""Tests for GLB mesh exporting."""

import pytest
import trimesh

from mesh_processing.mesh_exporter import export_mesh


def test_export_mesh_creates_valid_glb(tmp_path):
    mesh = trimesh.creation.box()
    output_path = tmp_path / "box.glb"

    report = export_mesh(mesh, output_path)

    assert report["success"] is True
    assert report["verified"] is True
    assert report["file_format"] == "glb"
    assert report["file_name"] == "box.glb"
    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_exported_glb_can_be_reloaded(tmp_path):
    mesh = trimesh.creation.box()
    output_path = tmp_path / "reload_test.glb"

    export_mesh(mesh, output_path)

    loaded = trimesh.load(output_path, force="scene")

    assert isinstance(loaded, trimesh.Scene)
    assert len(loaded.geometry) > 0


def test_export_preserves_geometry(tmp_path):
    mesh = trimesh.creation.box()
    output_path = tmp_path / "geometry_test.glb"

    export_mesh(mesh, output_path)

    loaded = trimesh.load(output_path, force="scene")
    exported_mesh = loaded.to_geometry()

    assert len(exported_mesh.vertices) == len(mesh.vertices)
    assert len(exported_mesh.faces) == len(mesh.faces)


def test_export_creates_missing_output_directory(tmp_path):
    mesh = trimesh.creation.box()
    output_path = tmp_path / "nested" / "exports" / "model.glb"

    report = export_mesh(mesh, output_path)

    assert report["success"] is True
    assert output_path.exists()


def test_export_rejects_invalid_extension(tmp_path):
    mesh = trimesh.creation.box()
    output_path = tmp_path / "model.obj"

    with pytest.raises(ValueError, match="Only .glb export is supported"):
        export_mesh(mesh, output_path)


def test_export_rejects_empty_mesh(tmp_path):
    mesh = trimesh.Trimesh()
    output_path = tmp_path / "empty.glb"

    with pytest.raises(ValueError, match="Cannot export an empty mesh"):
        export_mesh(mesh, output_path)


def test_export_rejects_invalid_input_type(tmp_path):
    output_path = tmp_path / "invalid.glb"

    with pytest.raises(TypeError, match="Expected a trimesh.Trimesh object"):
        export_mesh("not_a_mesh", output_path)


def test_export_preserves_uv_coordinates(tmp_path):
    import numpy as np
    from PIL import Image

    mesh = trimesh.creation.box()

    uv = np.array([
        [0.0, 0.0],
        [1.0, 0.0],
        [1.0, 1.0],
        [0.0, 1.0],
        [0.25, 0.25],
        [0.75, 0.75],
        [0.5, 0.0],
        [0.5, 1.0],
    ])

    texture = Image.new("RGBA", (64, 64), "red")
    mesh.visual = trimesh.visual.TextureVisuals(
        uv=uv,
        material=trimesh.visual.material.PBRMaterial(
            baseColorTexture=texture
        ),
    )

    output_path = tmp_path / "textured.glb"
    export_mesh(mesh, output_path)

    loaded = trimesh.load(output_path, force="scene")
    exported_mesh = loaded.to_geometry()

    assert exported_mesh.visual.uv is not None
    assert len(exported_mesh.visual.uv) == len(exported_mesh.vertices)


def test_export_preserves_pbr_material(tmp_path):
    from PIL import Image

    mesh = trimesh.creation.box()
    texture = Image.new("RGBA", (64, 64), "blue")

    material = trimesh.visual.material.PBRMaterial(
        name="Test_PBR",
        baseColorTexture=texture,
        metallicFactor=0.5,
        roughnessFactor=0.3,
    )

    mesh.visual = trimesh.visual.TextureVisuals(
        uv=mesh.vertices[:, :2],
        material=material,
    )

    output_path = tmp_path / "pbr.glb"
    export_mesh(mesh, output_path)

    loaded = trimesh.load(output_path, force="scene")
    exported_mesh = loaded.to_geometry()
    exported_material = exported_mesh.visual.material

    assert exported_material.baseColorTexture is not None
    assert exported_material.metallicFactor == pytest.approx(0.5)
    assert exported_material.roughnessFactor == pytest.approx(0.3)
    assert exported_material.baseColorTexture.size == (64, 64)
    assert exported_material.baseColorTexture.getpixel((0, 0)) is not None