"""Tests for texture generation."""

from pathlib import Path

from PIL import Image
import pytest

from ai_generation.fallback_texture import generate_fallback_texture

import trimesh

from ai_generation.texture_workflow import generate_and_texture_asset

def test_generate_fallback_texture(tmp_path):
    output_path = tmp_path / "wood.png"

    result = generate_fallback_texture(
        prompt="oak wood surface",
        output_path=output_path,
    )

    assert result["success"] is True
    assert output_path.exists()
    assert result["width"] == 512
    assert result["height"] == 512
    assert result["model"] == "procedural-fallback"

    image = Image.open(output_path)
    assert image.size == (512, 512)


def test_fallback_rejects_empty_prompt(tmp_path):
    with pytest.raises(ValueError):
        generate_fallback_texture(
            prompt="",
            output_path=tmp_path / "invalid.png",
        )


def test_fallback_custom_size(tmp_path):
    output_path = tmp_path / "custom.png"

    result = generate_fallback_texture(
        prompt="stone texture",
        output_path=output_path,
        size=(256, 256),
    )

    assert result["width"] == 256
    assert result["height"] == 256
    assert output_path.exists()


def test_fallback_generates_different_material_textures(tmp_path):
    wood_path = tmp_path / "wood.png"
    stone_path = tmp_path / "stone.png"

    generate_fallback_texture(
        prompt="oak wood surface",
        output_path=wood_path,
    )

    generate_fallback_texture(
        prompt="grey stone surface",
        output_path=stone_path,
    )

    wood_image = Image.open(wood_path).convert("RGB")
    stone_image = Image.open(stone_path).convert("RGB")

    assert list(wood_image.get_flattened_data()) != list(stone_image.get_flattened_data())


def test_fallback_texture_has_visual_variation(tmp_path):
    output_path = tmp_path / "texture.png"

    generate_fallback_texture(
        prompt="marble surface",
        output_path=output_path,
    )

    image = Image.open(output_path).convert("RGB")

    assert len(set(image.get_flattened_data())) > 1


def test_generate_and_texture_asset_with_fallback(tmp_path):
    mesh_path = tmp_path / "sample.obj"
    output_path = tmp_path / "textured.glb"
    texture_path = tmp_path / "generated.png"

    trimesh.creation.box().export(mesh_path)

    report = generate_and_texture_asset(
        mesh_path=mesh_path,
        prompt="oak wood surface",
        output_path=output_path,
        texture_path=texture_path,
        use_fallback=True,
    )

    assert report["success"] is True
    assert texture_path.exists()
    assert output_path.exists()
    assert report["texture_generation"]["material"] == "wood"
    assert report["asset_processing"]["success"] is True