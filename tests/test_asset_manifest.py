import hashlib
import json

import pytest

from ai_generation.asset_manifest import (
    AssetManifest,
    AssetManifestBuilder,
)


def create_asset(path, content=b"sample 3D asset"):
    path.write_bytes(content)
    return path


def test_manifest_contains_asset_details(tmp_path):
    path = create_asset(tmp_path / "chair.obj")

    manifest = AssetManifestBuilder().build(path)

    assert manifest.asset_name == "chair.obj"
    assert manifest.file_format == ".obj"
    assert manifest.size_bytes == path.stat().st_size
    assert manifest.schema_version == 1


def test_manifest_hash_matches_sha256(tmp_path):
    content = b"polygen asset"
    path = create_asset(tmp_path / "chair.obj", content)

    manifest = AssetManifestBuilder().build(path)

    expected = hashlib.sha256(content).hexdigest()

    assert manifest.sha256 == expected


def test_manifest_supports_glb(tmp_path):
    path = create_asset(tmp_path / "model.glb")

    manifest = AssetManifestBuilder().build(path)

    assert manifest.file_format == ".glb"


def test_manifest_rejects_missing_asset(tmp_path):
    with pytest.raises(FileNotFoundError):
        AssetManifestBuilder().build(tmp_path / "missing.obj")


def test_manifest_rejects_unsupported_format(tmp_path):
    path = create_asset(tmp_path / "model.stl")

    with pytest.raises(ValueError, match="OBJ and GLB"):
        AssetManifestBuilder().build(path)


def test_manifest_rejects_empty_asset(tmp_path):
    path = create_asset(tmp_path / "empty.obj", b"")

    with pytest.raises(ValueError, match="empty"):
        AssetManifestBuilder().build(path)


def test_manifest_save_creates_parent_directory(tmp_path):
    path = create_asset(tmp_path / "chair.obj")
    builder = AssetManifestBuilder()
    manifest = builder.build(path)

    output = tmp_path / "manifests" / "chair.json"
    saved = builder.save(manifest, output)

    assert saved.exists()
    assert json.loads(saved.read_text(encoding="utf-8"))["asset_name"] == "chair.obj"


def test_manifest_is_json_serializable(tmp_path):
    path = create_asset(tmp_path / "chair.obj")

    manifest = AssetManifestBuilder().build(path)
    data = json.loads(json.dumps(manifest.to_dict()))

    assert data["sha256"]
    assert data["created_at_utc"]
    assert data["schema_version"] == 1


def test_manifest_save_rejects_wrong_type(tmp_path):
    with pytest.raises(TypeError):
        AssetManifestBuilder().save(
            {"asset_name": "chair.obj"},
            tmp_path / "manifest.json",
        )


def test_manifest_hash_changes_when_file_changes(tmp_path):
    path = create_asset(tmp_path / "chair.obj", b"first version")
    builder = AssetManifestBuilder()

    first = builder.build(path)

    path.write_bytes(b"second version")

    second = builder.build(path)

    assert first.sha256 != second.sha256