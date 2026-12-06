import trimesh
from PIL import Image

from texture_engine.pipeline import process_mesh


def create_test_texture(path):
    image = Image.new("RGB", (512, 512), color="brown")
    image.save(path)
    return path


def test_process_mesh_accepts_in_memory_mesh(tmp_path):
    mesh = trimesh.creation.box()
    texture_path = create_test_texture(tmp_path / "texture.png")
    output_path = tmp_path / "textured_mesh.glb"

    result = process_mesh(
        mesh=mesh,
        texture_path=texture_path,
        output_path=output_path,
    )

    assert result["success"] is True
    assert output_path.exists()
    assert result["export"]["verified"] is True


def test_process_mesh_does_not_modify_original_mesh(tmp_path):
    mesh = trimesh.creation.box()
    original_vertices = mesh.vertices.copy()

    texture_path = create_test_texture(tmp_path / "texture.png")
    output_path = tmp_path / "textured_mesh.glb"

    process_mesh(
        mesh=mesh,
        texture_path=texture_path,
        output_path=output_path,
    )

    assert (mesh.vertices == original_vertices).all()


def test_process_mesh_generates_uv_coordinates(tmp_path):
    mesh = trimesh.creation.box()
    texture_path = create_test_texture(tmp_path / "texture.png")
    output_path = tmp_path / "textured_mesh.glb"

    result = process_mesh(
        mesh=mesh,
        texture_path=texture_path,
        output_path=output_path,
    )

    assert result["texture_application"]["uv_generated"] is True
    assert result["final_uv_validation"]["is_valid"] is True