"""Comprehensive structural and quality validator for exported glTF 2.0 binary (GLB) assets."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
import struct
from typing import Any

import numpy as np

_GLTF_JSON_CHUNK_TYPE = 0x4E4F534A  # "JSON"
_GLTF_BIN_CHUNK_TYPE = 0x004E4942   # "BIN\0"

_COMPONENT_DTYPE: dict[int, np.dtype] = {
    5120: np.dtype("<i1"),  # BYTE
    5121: np.dtype("<u1"),  # UNSIGNED_BYTE
    5122: np.dtype("<i2"),  # SHORT
    5123: np.dtype("<u2"),  # UNSIGNED_SHORT
    5125: np.dtype("<u4"),  # UNSIGNED_INT
    5126: np.dtype("<f4"),  # FLOAT
}

_TYPE_COMPONENTS: dict[str, int] = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}

_TEXTURE_KEYS = (
    ("pbrMetallicRoughness", "baseColorTexture"),
    ("pbrMetallicRoughness", "metallicRoughnessTexture"),
    (None, "normalTexture"),
    (None, "occlusionTexture"),
    (None, "emissiveTexture"),
)


@dataclass(frozen=True)
class GLBValidationReport:
    """Structured result of independent GLB binary inspection."""

    valid: bool
    file_path: str
    bytes: int
    scenes: int
    nodes: int
    meshes: int
    primitives: int
    materials: int
    textures: int
    images: int
    vertices: int
    triangles: int
    has_normals: bool
    has_uvs: bool
    bounding_box: list[list[float]] | None
    bounding_sphere_radius: float | None
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["errors"] = list(self.errors)
        data["warnings"] = list(self.warnings)
        return data


def _invalid_report(path: Path, size: int, error: str) -> GLBValidationReport:
    return GLBValidationReport(
        valid=False,
        file_path=str(path),
        bytes=size,
        scenes=0,
        nodes=0,
        meshes=0,
        primitives=0,
        materials=0,
        textures=0,
        images=0,
        vertices=0,
        triangles=0,
        has_normals=False,
        has_uvs=False,
        bounding_box=None,
        bounding_sphere_radius=None,
        errors=(error,),
        warnings=(),
    )


def _read_accessor(
    accessor_idx: int,
    accessors: list[dict[str, Any]],
    buffer_views: list[dict[str, Any]],
    bin_data: bytes,
) -> tuple[np.ndarray | None, str | None]:
    if not isinstance(accessor_idx, int) or not 0 <= accessor_idx < len(accessors):
        return None, f"Accessor index {accessor_idx} out of range."

    acc = accessors[accessor_idx]
    comp_type = acc.get("componentType")
    acc_type = acc.get("type")
    count = acc.get("count")

    if comp_type not in _COMPONENT_DTYPE or acc_type not in _TYPE_COMPONENTS:
        return None, f"Accessor {accessor_idx} has unsupported component/data type."
    if not isinstance(count, int) or count < 0:
        return None, f"Accessor {accessor_idx} has invalid count."

    bv_idx = acc.get("bufferView")
    if bv_idx is None:
        return None, f"Accessor {accessor_idx} is missing bufferView."
    if not isinstance(bv_idx, int) or not 0 <= bv_idx < len(buffer_views):
        return None, f"Accessor {accessor_idx} references invalid bufferView {bv_idx}."

    bv = buffer_views[bv_idx]
    bv_offset = int(bv.get("byteOffset", 0))
    bv_length = int(bv.get("byteLength", 0))
    acc_offset = int(acc.get("byteOffset", 0))
    stride = bv.get("byteStride")

    dtype = _COMPONENT_DTYPE[comp_type]
    num_comps = _TYPE_COMPONENTS[acc_type]
    elem_size = dtype.itemsize * num_comps

    if bv_offset < 0 or bv_length < 0 or acc_offset < 0:
        return None, f"Accessor {accessor_idx} has negative buffer offset/length."
    if bv_offset + bv_length > len(bin_data):
        return None, f"BufferView {bv_idx} exceeds GLB binary chunk size."

    start = bv_offset + acc_offset
    if count == 0:
        return np.empty((0, num_comps) if num_comps > 1 else (0,), dtype=dtype), None

    if stride is not None and int(stride) != elem_size:
        step = int(stride)
        if step < elem_size:
            return None, f"BufferView {bv_idx} has invalid byteStride {step}."
        end = start + (count - 1) * step + elem_size
        if end > len(bin_data):
            return None, f"Accessor {accessor_idx} extends past end of GLB binary chunk."
        rows = [
            np.frombuffer(bin_data, dtype=dtype, count=num_comps, offset=start + i * step)
            for i in range(count)
        ]
        arr = np.vstack(rows) if num_comps > 1 else np.concatenate(rows)
        return arr, None

    end = start + count * elem_size
    if end > bv_offset + bv_length or end > len(bin_data):
        return None, f"Accessor {accessor_idx} extends past bufferView bounds."

    arr = np.frombuffer(bin_data, dtype=dtype, count=count * num_comps, offset=start)
    if num_comps > 1:
        arr = arr.reshape((count, num_comps))
    return arr, None


def validate_glb_file(
    file_path: str | Path,
    *,
    expected_multi_part: bool = False,
    complex_prompt_hint: bool = False,
) -> GLBValidationReport:
    """Validate a GLB file's binary structure, buffers, normals, UVs, materials, textures, and bounds."""
    path = Path(file_path)
    if not path.is_file():
        return _invalid_report(path, 0, "Exported GLB file is missing on disk.")

    data = path.read_bytes()
    size = len(data)
    if size < 20:
        return _invalid_report(path, size, "Exported GLB file is empty or truncated.")

    magic, version, total_length = struct.unpack("<4sII", data[:12])
    if magic != b"glTF" or version != 2:
        return _invalid_report(path, size, "Exported GLB file has an invalid glTF 2.0 header.")
    if total_length != size:
        return _invalid_report(path, size, "Exported GLB file length does not match header.")

    chunk_length, chunk_type = struct.unpack("<II", data[12:20])
    if chunk_type != _GLTF_JSON_CHUNK_TYPE or 20 + chunk_length > size:
        return _invalid_report(path, size, "Exported GLB file is missing a valid JSON chunk.")

    try:
        gltf = json.loads(data[20 : 20 + chunk_length].decode("utf-8"))
    except Exception:
        return _invalid_report(path, size, "Exported GLB file contains malformed JSON metadata.")

    if not isinstance(gltf, dict):
        return _invalid_report(path, size, "Exported GLB JSON root must be an object.")

    # Optional BIN chunk
    bin_data = b""
    bin_offset = 20 + chunk_length
    if bin_offset < size:
        if bin_offset + 8 > size:
            return _invalid_report(path, size, "Exported GLB binary chunk header is truncated.")
        bin_len, bin_type = struct.unpack("<II", data[bin_offset : bin_offset + 8])
        if bin_type != _GLTF_BIN_CHUNK_TYPE or bin_offset + 8 + bin_len > size:
            return _invalid_report(path, size, "Exported GLB binary chunk is invalid or truncated.")
        bin_data = data[bin_offset + 8 : bin_offset + 8 + bin_len]

    scenes = gltf.get("scenes") or []
    nodes = gltf.get("nodes") or []
    meshes = gltf.get("meshes") or []
    materials = gltf.get("materials") or []
    textures = gltf.get("textures") or []
    images = gltf.get("images") or []
    accessors = gltf.get("accessors") or []
    buffer_views = gltf.get("bufferViews") or []

    if not scenes or not nodes or not meshes:
        return _invalid_report(path, size, "Exported GLB file contains no renderable scenes or meshes.")

    errors: list[str] = []
    warnings: list[str] = []

    # Material & texture integrity checks
    textured_materials: set[int] = set()
    for m_idx, mat in enumerate(materials):
        pbr = mat.get("pbrMetallicRoughness") or {}
        bcf = pbr.get("baseColorFactor")
        if bcf is not None:
            if (
                not isinstance(bcf, list)
                or len(bcf) != 4
                or any(not isinstance(c, (int, float)) or not math.isfinite(c) or not 0.0 <= c <= 1.0 for c in bcf)
            ):
                errors.append(f"Material {m_idx} has invalid baseColorFactor.")
        for factor_key in ("metallicFactor", "roughnessFactor"):
            fv = pbr.get(factor_key)
            if fv is not None:
                if not isinstance(fv, (int, float)) or not math.isfinite(fv) or not 0.0 <= fv <= 1.0:
                    errors.append(f"Material {m_idx} has invalid {factor_key}.")

        for parent_key, tex_key in _TEXTURE_KEYS:
            container = pbr if parent_key == "pbrMetallicRoughness" else mat
            tex_ref = container.get(tex_key)
            if not isinstance(tex_ref, dict):
                continue
            textured_materials.add(m_idx)
            tex_idx = tex_ref.get("index")
            if not isinstance(tex_idx, int) or not 0 <= tex_idx < len(textures):
                errors.append(f"Material {m_idx} references missing texture index {tex_idx}.")
                continue
            src_idx = textures[tex_idx].get("source")
            if not isinstance(src_idx, int) or not 0 <= src_idx < len(images):
                errors.append(f"Texture {tex_idx} references missing image index {src_idx}.")
                continue
            img = images[src_idx]
            if "bufferView" in img:
                bv_i = img["bufferView"]
                if not isinstance(bv_i, int) or not 0 <= bv_i < len(buffer_views):
                    errors.append(f"Image {src_idx} references invalid bufferView {bv_i}.")
                else:
                    bv = buffer_views[bv_i]
                    if int(bv.get("byteLength", 0)) <= 0:
                        errors.append(f"Image {src_idx} bufferView {bv_i} is empty.")
            elif "uri" in img:
                uri = str(img["uri"])
                if not uri.startswith("data:"):
                    warnings.append(f"Image {src_idx} uses external URI reference '{uri}'.")
            else:
                errors.append(f"Image {src_idx} has neither bufferView nor URI.")

    # Geometry / buffers / normals / UVs / bounds checks
    primitive_count = 0
    total_vertices = 0
    total_triangles = 0
    normal_prims = 0
    uv_prims = 0
    missing_uv_for_texture = 0
    all_mins: list[np.ndarray] = []
    all_maxs: list[np.ndarray] = []

    for mesh_idx, mesh_def in enumerate(meshes):
        for prim_idx, prim in enumerate(mesh_def.get("primitives") or []):
            primitive_count += 1
            attrs = prim.get("attributes") or {}

            mat_idx = prim.get("material")
            if mat_idx is not None:
                if not isinstance(mat_idx, int) or not 0 <= mat_idx < len(materials):
                    errors.append(
                        f"Mesh {mesh_idx} primitive {prim_idx} references invalid material {mat_idx}."
                    )

            # Vertex positions
            pos_idx = attrs.get("POSITION")
            if pos_idx is None:
                errors.append(f"Mesh {mesh_idx} primitive {prim_idx} is missing POSITION attribute.")
                continue
            pos, pos_err = _read_accessor(pos_idx, accessors, buffer_views, bin_data)
            if pos_err or pos is None:
                errors.append(f"Mesh {mesh_idx} primitive {prim_idx} POSITION error: {pos_err}")
                continue
            if len(pos) == 0 or pos.ndim != 2 or pos.shape[1] != 3:
                errors.append(f"Mesh {mesh_idx} primitive {prim_idx} has empty or malformed POSITION data.")
                continue
            if not np.isfinite(pos).all():
                errors.append(f"Mesh {mesh_idx} primitive {prim_idx} contains non-finite vertex positions.")
                continue

            total_vertices += len(pos)
            all_mins.append(pos.min(axis=0).astype(np.float64))
            all_maxs.append(pos.max(axis=0).astype(np.float64))

            # Indices
            indices_idx = prim.get("indices")
            if indices_idx is not None:
                indices, idx_err = _read_accessor(indices_idx, accessors, buffer_views, bin_data)
                if idx_err or indices is None:
                    errors.append(f"Mesh {mesh_idx} primitive {prim_idx} index error: {idx_err}")
                elif len(indices) == 0:
                    errors.append(f"Mesh {mesh_idx} primitive {prim_idx} has an empty index buffer.")
                else:
                    if int(indices.min()) < 0 or int(indices.max()) >= len(pos):
                        errors.append(
                            f"Mesh {mesh_idx} primitive {prim_idx} has out-of-range vertex indices."
                        )
                    total_triangles += len(indices) // 3
            else:
                total_triangles += len(pos) // 3

            # Normals
            norm_idx = attrs.get("NORMAL")
            if norm_idx is not None:
                normals, norm_err = _read_accessor(norm_idx, accessors, buffer_views, bin_data)
                if norm_err or normals is None:
                    errors.append(f"Mesh {mesh_idx} primitive {prim_idx} NORMAL error: {norm_err}")
                elif len(normals) != len(pos):
                    errors.append(f"Mesh {mesh_idx} primitive {prim_idx} NORMAL count mismatches POSITION.")
                elif not np.isfinite(normals).all():
                    errors.append(f"Mesh {mesh_idx} primitive {prim_idx} contains non-finite normals.")
                else:
                    normal_prims += 1

            # UVs
            uv_idx = attrs.get("TEXCOORD_0")
            if uv_idx is not None:
                uvs, uv_err = _read_accessor(uv_idx, accessors, buffer_views, bin_data)
                if uv_err or uvs is None:
                    warnings.append(f"Mesh {mesh_idx} primitive {prim_idx} TEXCOORD_0 error: {uv_err}")
                elif not np.isfinite(uvs).all():
                    errors.append(f"Mesh {mesh_idx} primitive {prim_idx} contains non-finite UV coordinates.")
                else:
                    uv_prims += 1
            elif mat_idx in textured_materials:
                missing_uv_for_texture += 1

    if primitive_count == 0 or total_triangles == 0:
        errors.append("Exported GLB file contains empty mesh geometry.")

    has_normals = primitive_count > 0 and normal_prims == primitive_count
    has_uvs = primitive_count > 0 and uv_prims > 0

    if primitive_count > 0 and normal_prims < primitive_count:
        warnings.append(
            f"GLB is missing vertex NORMAL attributes on {primitive_count - normal_prims}/{primitive_count} primitive(s); "
            "viewer will compute crease-aware normals."
        )
    if missing_uv_for_texture > 0:
        errors.append(
            f"{missing_uv_for_texture} textured primitive(s) are missing TEXCOORD_0 UV coordinates."
        )

    bounding_box: list[list[float]] | None = None
    bounding_sphere_radius: float | None = None
    if all_mins and all_maxs:
        bmin = np.min(np.vstack(all_mins), axis=0)
        bmax = np.max(np.vstack(all_maxs), axis=0)
        extents = bmax - bmin
        if not np.isfinite(bmin).all() or not np.isfinite(bmax).all():
            errors.append("GLB bounding box contains non-finite coordinates.")
        else:
            radius = float(np.linalg.norm(extents) * 0.5)
            if not math.isfinite(radius) or radius <= 0.0:
                errors.append("GLB bounding sphere radius is zero or non-finite.")
            else:
                bounding_box = [bmin.tolist(), bmax.tolist()]
                bounding_sphere_radius = radius
                if np.any(extents <= 1e-6):
                    warnings.append("GLB geometry is flat along one or more axes.")

    # Primitive cube detection
    is_cube_like = len(meshes) <= 1 and total_triangles <= 12
    if is_cube_like and expected_multi_part:
        errors.append(
            "Generated GLB appears to be a single 12-triangle placeholder primitive "
            "instead of a multi-component 3D model."
        )
    elif is_cube_like and complex_prompt_hint:
        warnings.append(
            "GLB contains only a single primitive (<= 12 triangles) for a complex prompt."
        )

    return GLBValidationReport(
        valid=len(errors) == 0,
        file_path=str(path),
        bytes=size,
        scenes=len(scenes),
        nodes=len(nodes),
        meshes=len(meshes),
        primitives=primitive_count,
        materials=len(materials),
        textures=len(textures),
        images=len(images),
        vertices=total_vertices,
        triangles=total_triangles,
        has_normals=has_normals,
        has_uvs=has_uvs,
        bounding_box=bounding_box,
        bounding_sphere_radius=bounding_sphere_radius,
        errors=tuple(errors),
        warnings=tuple(warnings),
    )
