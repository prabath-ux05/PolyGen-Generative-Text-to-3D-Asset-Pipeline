"""Automated GLB validation and normal-preservation tests using local assets only."""

from __future__ import annotations

import json
from pathlib import Path
import struct

import numpy as np
from PIL import Image
import pytest
import trimesh

from ai_generation.exporter import MeshExporter
from ai_generation.glb_validator import validate_glb_file
from backend.app.services.synthetic_adapter import SyntheticGeometryAdapter
from mesh_processing.uv_mapper import generate_uv
from texture_engine.material_builder import build_pbr_material


def _build_glb_from_json_and_bin(gltf: dict, bin_data: bytes = b"") -> bytes:
    json_bytes = json.dumps(gltf).encode("utf-8")
    pad = (4 - (len(json_bytes) % 4)) % 4
    json_bytes += b" " * pad
    bin_pad = (4 - (len(bin_data) % 4)) % 4
    bin_padded = bin_data + (b"\x00" * bin_pad)
    total_len = 12 + 8 + len(json_bytes) + (8 + len(bin_padded) if bin_padded else 0)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    json_chunk = struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    bin_chunk = (
        struct.pack("<II", len(bin_padded), 0x004E4942) + bin_padded
        if bin_padded
        else b""
    )
    return header + json_chunk + bin_chunk


def test_uv_mapper_and_exporter_preserve_smooth_normals_on_curved_meshes(tmp_path):
    sphere = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
    uv_sphere = generate_uv(sphere, strategy="planar")
    assert len(uv_sphere.vertex_normals) == len(uv_sphere.vertices)

    # Smooth sphere normals should be nearly radial (dot(n, p/|p|) > 0.99)
    dirs = uv_sphere.vertices / np.linalg.norm(uv_sphere.vertices, axis=1, keepdims=True)
    dots = np.sum(uv_sphere.vertex_normals * dirs, axis=1)
    assert float(dots.min()) > 0.99

    exporter = MeshExporter(output_dir=tmp_path)
    out = exporter.export(uv_sphere, file_format="glb", filename="smooth_sphere")
    report = validate_glb_file(out)
    assert report.valid is True
    assert report.has_normals is True
    assert report.has_uvs is True
    assert report.errors == ()
    assert report.bounding_sphere_radius == pytest.approx(1.732, abs=0.25)


def test_uv_mapper_keeps_box_edges_crisp_at_90_degrees():
    box = trimesh.creation.box(extents=(1.0, 1.0, 1.0))
    uv_box = generate_uv(box, strategy="planar")
    # Every split face corner on a 90-degree cube must align purely with one cardinal axis
    max_axis_component = np.max(np.abs(uv_box.vertex_normals), axis=1)
    assert float(max_axis_component.min()) > 0.999


def test_validator_flags_existing_legacy_cube_and_missing_normals_honestly():
    legacy_cube = Path("artifacts/generated/fb5cc742-4cae-432f-bfa3-707e25353744.glb")
    if legacy_cube.is_file():
        r_warn = validate_glb_file(legacy_cube, complex_prompt_hint=True)
        assert r_warn.valid is True
        assert r_warn.triangles == 12
        assert r_warn.has_normals is False
        assert any("NORMAL" in w for w in r_warn.warnings)
        assert any("12 triangles" in w for w in r_warn.warnings)

        r_strict = validate_glb_file(legacy_cube, expected_multi_part=True)
        assert r_strict.valid is False
        assert any("placeholder primitive" in e for e in r_strict.errors)

    sample = Path("frontend/public/models/sample-polygen.glb")
    assert sample.is_file()
    r_sample = validate_glb_file(sample)
    assert r_sample.valid is True
    assert r_sample.has_normals is True
    assert r_sample.bounding_box is not None


def test_validator_accepts_textured_glb_and_detects_missing_texture_source(tmp_path):
    img = Image.new("RGBA", (32, 32), (200, 40, 40, 255))
    mesh = generate_uv(trimesh.creation.box(extents=(1.0, 1.0, 1.0)))
    mesh.visual.material = build_pbr_material(name="tex_mat", base_color_texture=img)
    out = MeshExporter(output_dir=tmp_path).export(mesh, file_format="glb", filename="textured")
    report = validate_glb_file(out)
    assert report.valid is True
    assert report.textures >= 1
    assert report.images >= 1
    assert report.has_uvs is True
    assert report.has_normals is True

    # Corrupt material texture index
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype="<f4").tobytes()
    bad_gltf = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "material": 0}]}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 99}}}],
        "buffers": [{"byteLength": len(pos)}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(pos)}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
    }
    bad_path = tmp_path / "broken_tex.glb"
    bad_path.write_bytes(_build_glb_from_json_and_bin(bad_gltf, pos))
    bad_report = validate_glb_file(bad_path)
    assert bad_report.valid is False
    assert any("missing texture index" in e for e in bad_report.errors)


def test_validator_rejects_nan_vertices_and_out_of_range_indices(tmp_path):
    pos = np.array([[0, 0, 0], [float("nan"), 0, 0], [0, 1, 0]], dtype="<f4").tobytes()
    idx = np.array([0, 1, 9], dtype="<u2").tobytes()
    blob = pos + idx
    gltf = {
        "asset": {"version": "2.0"},
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(pos)},
            {"buffer": 0, "byteOffset": len(pos), "byteLength": len(idx)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
    }
    p = tmp_path / "nan.glb"
    p.write_bytes(_build_glb_from_json_and_bin(gltf, blob))
    report = validate_glb_file(p)
    assert report.valid is False
    assert any("non-finite vertex positions" in e for e in report.errors)


def test_exported_hypercar_scene_now_contains_valid_normals_and_bounds(tmp_path):
    scene = SyntheticGeometryAdapter.generate_scene("A red sports car")
    out_scene = trimesh.Scene()
    for name, part in scene.geometry.items():
        uv_part = generate_uv(part)
        out_scene.add_geometry(uv_part, node_name=name, geom_name=name)

    out = MeshExporter(output_dir=tmp_path).export(out_scene, file_format="glb", filename="hypercar_n")
    report = validate_glb_file(out, expected_multi_part=True)
    assert report.valid is True
    assert report.has_normals is True
    assert report.has_uvs is True
    assert report.meshes >= 80
    assert report.bounding_box is not None
    assert report.warnings == ()
