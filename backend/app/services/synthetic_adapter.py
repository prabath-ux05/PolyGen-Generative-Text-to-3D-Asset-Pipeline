"""Synthetic geometry adapter for deterministic multi-part procedural 3D generation.

This adapter provides structured, rule-based procedural 3D modeling without invoking
neural networks or downloading model weights. It is explicitly isolated and marked as
synthetic so it is never mistaken for real Shap-E AI inference.

Coordinate convention:
- Right-handed Y-up (+Y is up).
- Every generated model rests cleanly on the ground plane (bounds min Y == 0.0).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import trimesh

from backend.app.services.prompt_interpreter import (
    ParsedPrompt,
    UnsupportedPromptError,
    interpret_prompt,
)

__all__ = [
    "MaterialSpec",
    "SyntheticGeometryAdapter",
    "UnsupportedPromptError",
    "interpret_prompt",
]


@dataclass(frozen=True)
class MaterialSpec:
    """PBR material definition assigned to a procedural sub-mesh."""

    name: str
    rgba: tuple[int, int, int, int]
    metallic: float = 0.1
    roughness: float = 0.55
    double_sided: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "base_color_factor": self.rgba,
            "metallic_factor": self.metallic,
            "roughness_factor": self.roughness,
            "double_sided": self.double_sided,
        }


# ---------------------------------------------------------------------------
# Color & Material Resolution Helpers
# ---------------------------------------------------------------------------

_COLOR_RGBA: dict[str, tuple[int, int, int, int]] = {
    "red": (206, 36, 36, 255),
    "blue": (38, 96, 204, 255),
    "cyan": (34, 184, 214, 255),
    "green": (40, 148, 76, 255),
    "yellow": (232, 186, 38, 255),
    "gold": (214, 170, 56, 255),
    "orange": (228, 108, 32, 255),
    "purple": (132, 68, 198, 255),
    "pink": (224, 96, 152, 255),
    "white": (236, 238, 242, 255),
    "black": (34, 38, 44, 255),
    "silver": (184, 192, 204, 255),
    "gray": (118, 124, 134, 255),
    "brown": (146, 94, 52, 255),
}


def _shade(rgba: tuple[int, int, int, int], factor: float) -> tuple[int, int, int, int]:
    """Scale RGB brightness by factor while preserving alpha."""
    r = max(0, min(255, int(round(rgba[0] * factor))))
    g = max(0, min(255, int(round(rgba[1] * factor))))
    b = max(0, min(255, int(round(rgba[2] * factor))))
    return (r, g, b, rgba[3])


def _resolve_color(
    parsed: ParsedPrompt,
    default: tuple[int, int, int, int],
) -> tuple[int, int, int, int]:
    if parsed.primary_color and parsed.primary_color in _COLOR_RGBA:
        return _COLOR_RGBA[parsed.primary_color]
    if "oak" in parsed.materials:
        return (176, 130, 82, 255)
    if "walnut" in parsed.materials:
        return (104, 68, 44, 255)
    if "wood" in parsed.materials:
        return (156, 102, 58, 255)
    if "stone" in parsed.materials:
        return (154, 156, 152, 255)
    if "brick" in parsed.materials:
        return (158, 86, 68, 255)
    if "carbon_fiber" in parsed.materials:
        return (42, 46, 54, 255)
    if "gold" in parsed.materials:
        return (214, 170, 56, 255)
    if "chrome" in parsed.materials:
        return (212, 218, 228, 255)
    if "steel" in parsed.materials or "metal" in parsed.materials:
        return (164, 172, 184, 255)
    return default


def _build_scene_material(spec: MaterialSpec) -> trimesh.visual.material.PBRMaterial:
    return trimesh.visual.material.PBRMaterial(
        name=spec.name,
        baseColorFactor=list(spec.rgba),
        metallicFactor=float(spec.metallic),
        roughnessFactor=float(spec.roughness),
        doubleSided=bool(spec.double_sided),
    )


def _add_part(
    scene: trimesh.Scene,
    name: str,
    mesh: trimesh.Trimesh,
    spec: MaterialSpec,
) -> None:
    """Attach a named mesh component and its PBR material metadata to a Scene."""
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise ValueError(f"Procedural part '{name}' produced invalid geometry.")
    part = mesh.copy()
    part.visual = trimesh.visual.TextureVisuals(
        uv=np.zeros((len(part.vertices), 2), dtype=np.float64),
        material=_build_scene_material(spec),
    )
    part.metadata["material_spec"] = spec.to_dict()
    part.metadata["part_name"] = name
    scene.add_geometry(part, node_name=name, geom_name=name)


def _ground_scene(scene: trimesh.Scene) -> trimesh.Scene:
    """Translate all geometries in a Scene uniformly along Y so min Y == 0.0."""
    bounds = scene.bounds
    if bounds is not None and np.isfinite(bounds).all():
        min_y = float(bounds[0][1])
        if abs(min_y) > 1e-7:
            for geom in scene.geometry.values():
                geom.apply_translation((0.0, -min_y, 0.0))
    return scene


def _finalize_trimesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    mesh.fix_normals()
    return mesh


# ---------------------------------------------------------------------------
# Pure NumPy / Trimesh Geometry Primitives (Y-up safe)
# ---------------------------------------------------------------------------


def _apply_rotation(
    mesh: trimesh.Trimesh,
    rot_xyz: tuple[float, float, float] | None,
) -> None:
    if rot_xyz is not None:
        rx, ry, rz = rot_xyz
        if abs(rx) > 1e-9:
            mesh.apply_transform(trimesh.transformations.rotation_matrix(rx, [1.0, 0.0, 0.0]))
        if abs(ry) > 1e-9:
            mesh.apply_transform(trimesh.transformations.rotation_matrix(ry, [0.0, 1.0, 0.0]))
        if abs(rz) > 1e-9:
            mesh.apply_transform(trimesh.transformations.rotation_matrix(rz, [0.0, 0.0, 1.0]))


def _make_box(
    extents: tuple[float, float, float],
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    rot_xyz: tuple[float, float, float] | None = None,
) -> trimesh.Trimesh:
    part = trimesh.creation.box(extents=extents)
    _apply_rotation(part, rot_xyz)
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return _finalize_trimesh(part)


def _make_cylinder(
    radius: float,
    height: float,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    axis: str = "y",
    sections: int = 24,
    rot_xyz: tuple[float, float, float] | None = None,
) -> trimesh.Trimesh:
    part = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    if axis == "y":
        part.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [1.0, 0.0, 0.0]))
    elif axis == "x":
        part.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 1.0, 0.0]))
    _apply_rotation(part, rot_xyz)
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return _finalize_trimesh(part)


def _make_sphere(
    radius: float,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
    subdivisions: int = 2,
) -> trimesh.Trimesh:
    part = trimesh.creation.icosphere(subdivisions=subdivisions, radius=radius)
    if scale != (1.0, 1.0, 1.0):
        part.apply_scale(scale)
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return _finalize_trimesh(part)


def _make_frustum(
    r_bottom: float,
    r_top: float,
    height: float,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    axis: str = "y",
    sections: int = 24,
    rot_xyz: tuple[float, float, float] | None = None,
) -> trimesh.Trimesh:
    """Create a watertight tapered cylinder/frustum or cone centered at `center`."""
    half = height / 2.0
    angles = np.linspace(0.0, 2.0 * np.pi, sections, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    if r_top <= 1e-6:
        # True pointed cone along +Y (base at -half, apex at +half)
        bottom_ring = np.column_stack((r_bottom * cos_a, np.full(sections, -half), r_bottom * sin_a))
        apex = np.array([[0.0, half, 0.0]])
        b_center = np.array([[0.0, -half, 0.0]])
        verts = np.vstack((bottom_ring, apex, b_center))
        apex_idx = sections
        bc_idx = sections + 1
        faces = []
        for i in range(sections):
            nxt = (i + 1) % sections
            faces.append([i, apex_idx, nxt])
            faces.append([bc_idx, i, nxt])
    elif r_bottom <= 1e-6:
        top_ring = np.column_stack((r_top * cos_a, np.full(sections, half), r_top * sin_a))
        apex = np.array([[0.0, -half, 0.0]])
        tc = np.array([[0.0, half, 0.0]])
        verts = np.vstack((top_ring, apex, tc))
        apex_idx = sections
        tc_idx = sections + 1
        faces = []
        for i in range(sections):
            nxt = (i + 1) % sections
            faces.append([i, nxt, apex_idx])
            faces.append([tc_idx, nxt, i])
    else:
        bottom_ring = np.column_stack((r_bottom * cos_a, np.full(sections, -half), r_bottom * sin_a))
        top_ring = np.column_stack((r_top * cos_a, np.full(sections, half), r_top * sin_a))
        bc = np.array([[0.0, -half, 0.0]])
        tc = np.array([[0.0, half, 0.0]])
        verts = np.vstack((bottom_ring, top_ring, bc, tc))
        bc_idx = 2 * sections
        tc_idx = 2 * sections + 1
        faces = []
        for i in range(sections):
            nxt = (i + 1) % sections
            faces.append([i, sections + i, nxt])
            faces.append([nxt, sections + i, sections + nxt])
            faces.append([bc_idx, i, nxt])
            faces.append([tc_idx, sections + nxt, sections + i])

    part = trimesh.Trimesh(vertices=verts, faces=np.asarray(faces, dtype=np.int64), process=True)
    if axis == "x":
        part.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2.0, [0.0, 0.0, 1.0]))
    elif axis == "z":
        part.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [1.0, 0.0, 0.0]))
    _apply_rotation(part, rot_xyz)
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return _finalize_trimesh(part)


def _make_extruded_xy_polygon(
    points_xy: list[tuple[float, float]],
    z_width: float,
    z_center: float = 0.0,
) -> trimesh.Trimesh:
    """Extrude a convex/star-shaped 2D polygon in the XY plane symmetrically along Z."""
    n = len(points_xy)
    if n < 3:
        raise ValueError("Polygon requires at least 3 points.")
    pts = np.asarray(points_xy, dtype=np.float64)
    hz = z_width / 2.0
    front = np.column_stack((pts, np.full(n, z_center + hz)))
    back = np.column_stack((pts, np.full(n, z_center - hz)))
    centroid = pts.mean(axis=0)
    f_center = np.array([[centroid[0], centroid[1], z_center + hz]])
    b_center = np.array([[centroid[0], centroid[1], z_center - hz]])
    verts = np.vstack((front, back, f_center, b_center))
    fc_idx = 2 * n
    bc_idx = 2 * n + 1
    faces = []
    for i in range(n):
        nxt = (i + 1) % n
        faces.append([fc_idx, i, nxt])
        faces.append([bc_idx, n + nxt, n + i])
        faces.append([i, n + i, nxt])
        faces.append([nxt, n + i, n + nxt])
    part = trimesh.Trimesh(vertices=verts, faces=np.asarray(faces, dtype=np.int64), process=True)
    return _finalize_trimesh(part)


def _make_extruded_xz_polygon(
    points_xz: list[tuple[float, float]],
    y_min: float,
    y_max: float,
) -> trimesh.Trimesh:
    """Extrude a convex/star-shaped 2D polygon in the XZ plane vertically between y_min and y_max."""
    n = len(points_xz)
    if n < 3:
        raise ValueError("Polygon requires at least 3 points.")
    pts = np.asarray(points_xz, dtype=np.float64)
    bottom = np.column_stack((pts[:, 0], np.full(n, y_min), pts[:, 1]))
    top = np.column_stack((pts[:, 0], np.full(n, y_max), pts[:, 1]))
    cx, cz = pts.mean(axis=0)
    b_center = np.array([[cx, y_min, cz]])
    t_center = np.array([[cx, y_max, cz]])
    verts = np.vstack((bottom, top, b_center, t_center))
    bc_idx = 2 * n
    tc_idx = 2 * n + 1
    faces = []
    for i in range(n):
        nxt = (i + 1) % n
        faces.append([bc_idx, nxt, i])
        faces.append([tc_idx, n + i, n + nxt])
        faces.append([i, nxt, n + i])
        faces.append([nxt, n + nxt, n + i])
    part = trimesh.Trimesh(vertices=verts, faces=np.asarray(faces, dtype=np.int64), process=True)
    return _finalize_trimesh(part)


def _make_tapered_box(
    bottom_xz: tuple[float, float],
    top_xz: tuple[float, float],
    height: float,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> trimesh.Trimesh:
    """Build a watertight rectangular frustum (great for tapered legs, plinths, roofs, armrests)."""
    bx, bz = bottom_xz[0] / 2.0, bottom_xz[1] / 2.0
    tx, tz = top_xz[0] / 2.0, top_xz[1] / 2.0
    hy = height / 2.0
    verts = np.array(
        [
            [-bx, -hy, -bz],
            [bx, -hy, -bz],
            [bx, -hy, bz],
            [-bx, -hy, bz],
            [-tx, hy, -tz],
            [tx, hy, -tz],
            [tx, hy, tz],
            [-tx, hy, tz],
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 1, 2], [0, 2, 3],
            [4, 6, 5], [4, 7, 6],
            [0, 4, 5], [0, 5, 1],
            [1, 5, 6], [1, 6, 2],
            [2, 6, 7], [2, 7, 3],
            [3, 7, 4], [3, 4, 0],
        ],
        dtype=np.int64,
    )
    part = trimesh.Trimesh(vertices=verts, faces=faces, process=True)
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return _finalize_trimesh(part)


# ---------------------------------------------------------------------------
# Complete Multi-Part, Multi-Material Procedural Builders
# ---------------------------------------------------------------------------


def _build_table_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Complete procedural table (dining, coffee, desk, or round pedestal variant)."""
    scene = trimesh.Scene()
    primary_rgba = _resolve_color(parsed, (164, 114, 68, 255))
    is_metal_top = (
        ("metal" in parsed.materials or "steel" in parsed.materials)
        and "wood" not in parsed.materials
        and "oak" not in parsed.materials
        and "walnut" not in parsed.materials
    )
    is_glass_top = "glass" in parsed.materials

    top_mat = MaterialSpec(
        "table_top",
        (196, 222, 232, 255) if is_glass_top else primary_rgba,
        metallic=0.72 if is_metal_top else (0.12 if is_glass_top else 0.05),
        roughness=0.22 if is_metal_top else (0.10 if is_glass_top else 0.62),
    )
    frame_mat = MaterialSpec(
        "table_frame",
        _shade(primary_rgba, 0.80) if not is_glass_top else (68, 72, 80, 255),
        metallic=0.68 if (is_metal_top or is_glass_top) else 0.06,
        roughness=0.28 if (is_metal_top or is_glass_top) else 0.68,
    )
    accent_mat = MaterialSpec("table_brass_hardware", (192, 158, 86, 255), metallic=0.86, roughness=0.28)
    foot_mat = MaterialSpec("table_foot_cap", (52, 54, 60, 255), metallic=0.55, roughness=0.42)

    is_round = parsed.subtype == "round_table" or "rounded" in parsed.geometric_features
    is_coffee = parsed.subtype == "coffee_table"
    is_desk = parsed.subtype == "desk"
    is_tapered = (
        "tapered" in parsed.geometric_features
        or "tapered_legs" in parsed.components
        or parsed.style == "minimalist"
        or parsed.subtype == "dining_table"
    )

    if is_round:
        radius = 0.88 if not is_coffee else 0.72
        top_y = 0.74 if not is_coffee else 0.44
        _add_part(scene, "tabletop_slab", _make_cylinder(radius, 0.06, (0.0, top_y, 0.0), axis="y", sections=40), top_mat)
        _add_part(scene, "tabletop_bevel_lip", _make_frustum(radius * 0.94, radius, 0.03, (0.0, top_y - 0.045, 0.0), axis="y", sections=40), frame_mat)
        _add_part(scene, "pedestal_mount_plate", _make_cylinder(0.28, 0.04, (0.0, top_y - 0.08, 0.0), axis="y", sections=24), accent_mat)
        col_h = top_y - 0.16
        _add_part(scene, "pedestal_column", _make_frustum(0.11, 0.09, col_h, (0.0, 0.10 + col_h / 2.0, 0.0), axis="y", sections=28), frame_mat)
        _add_part(scene, "pedestal_collar_mid", _make_cylinder(0.13, 0.05, (0.0, col_h * 0.45, 0.0), axis="y", sections=24), accent_mat)
        _add_part(scene, "pedestal_base_hub", _make_cylinder(0.19, 0.09, (0.0, 0.09, 0.0), axis="y", sections=24), frame_mat)
        for i, angle in enumerate(np.linspace(0.0, 2.0 * np.pi, 4, endpoint=False) + np.pi / 4.0):
            fx = float(np.cos(angle)) * 0.34
            fz = float(np.sin(angle)) * 0.34
            _add_part(
                scene,
                f"pedestal_foot_{i+1}",
                _make_box((0.52, 0.06, 0.08), (fx * 0.72, 0.045, fz * 0.72), rot_xyz=(0.0, -float(angle), 0.0)),
                frame_mat,
            )
            _add_part(
                scene,
                f"foot_cap_{i+1}",
                _make_cylinder(0.045, 0.02, (fx * 1.15, 0.01, fz * 1.15), axis="y", sections=16),
                foot_mat,
            )
        return _ground_scene(scene)

    width = 1.90 if not is_coffee else 1.40
    depth = 1.05 if not is_coffee else 0.76
    height = 0.76 if not is_coffee else 0.45
    top_thick = 0.07

    # Tiered / beveled tabletop
    _add_part(scene, "tabletop_main", _make_box((width, top_thick, depth), (0.0, height - top_thick / 2.0, 0.0)), top_mat)
    _add_part(
        scene,
        "tabletop_bevel_under",
        _make_tapered_box((width - 0.10, depth - 0.10), (width - 0.01, depth - 0.01), 0.032, (0.0, height - top_thick - 0.016, 0.0)),
        frame_mat,
    )
    # Subtle edge trim inlay strips along long sides
    for side, sz in (("front", depth / 2.0 + 0.004), ("back", -depth / 2.0 - 0.004)):
        _add_part(scene, f"tabletop_trim_{side}", _make_box((width - 0.02, 0.022, 0.008), (0.0, height - top_thick / 2.0, sz)), accent_mat)

    leg_x = width / 2.0 - 0.16
    leg_z = depth / 2.0 - 0.14
    apron_top = height - top_thick - 0.032
    apron_h = 0.10 if not is_coffee else 0.07
    apron_y = apron_top - apron_h / 2.0

    # Four apron rails under tabletop
    _add_part(scene, "apron_front", _make_box((leg_x * 2.0 - 0.06, apron_h, 0.04), (0.0, apron_y, leg_z)), frame_mat)
    _add_part(scene, "apron_back", _make_box((leg_x * 2.0 - 0.06, apron_h, 0.04), (0.0, apron_y, -leg_z)), frame_mat)
    _add_part(scene, "apron_left", _make_box((0.04, apron_h, leg_z * 2.0 - 0.06), (-leg_x, apron_y, 0.0)), frame_mat)
    _add_part(scene, "apron_right", _make_box((0.04, apron_h, leg_z * 2.0 - 0.06), (leg_x, apron_y, 0.0)), frame_mat)

    # Optional desk drawer bank & modesty panel
    if is_desk or "drawers" in parsed.components:
        _add_part(scene, "desk_modesty_panel", _make_box((leg_x * 2.0 - 0.08, height * 0.44, 0.03), (0.0, apron_top - height * 0.22, -leg_z)), frame_mat)
        for dx, label in ((-0.46, "left"), (0.46, "right")):
            _add_part(scene, f"drawer_front_{label}", _make_box((0.52, apron_h - 0.015, 0.025), (dx, apron_y, leg_z + 0.022)), top_mat)
            _add_part(scene, f"drawer_handle_{label}", _make_box((0.14, 0.018, 0.022), (dx, apron_y, leg_z + 0.045)), accent_mat)

    # Four legs (tapered or straight chamfered) + corner brackets + foot caps
    leg_h = apron_top - 0.025
    leg_center_y = 0.025 + leg_h / 2.0
    leg_positions = (("fl", -leg_x, leg_z), ("fr", leg_x, leg_z), ("bl", -leg_x, -leg_z), ("br", leg_x, -leg_z))
    for label, lx, lz in leg_positions:
        if is_tapered:
            leg = _make_frustum(0.028, 0.052, leg_h, (lx, leg_center_y, lz), axis="y", sections=20)
            cap = _make_cylinder(0.030, 0.025, (lx, 0.0125, lz), axis="y", sections=20)
        else:
            leg = _make_tapered_box((0.068, 0.068), (0.095, 0.095), leg_h, (lx, leg_center_y, lz))
            cap = _make_box((0.072, 0.025, 0.072), (lx, 0.0125, lz))
        _add_part(scene, f"leg_{label}", leg, frame_mat)
        _add_part(scene, f"foot_ferrule_{label}", cap, foot_mat)
        # Corner mounting collar/joint where leg meets apron
        _add_part(
            scene,
            f"corner_joint_{label}",
            _make_box((0.115, 0.045, 0.115), (lx, apron_top - 0.022, lz)),
            accent_mat,
        )

    # Lower structural H-stretcher rails
    stretcher_y = 0.21 if not is_coffee else 0.12
    _add_part(scene, "stretcher_left", _make_box((0.04, 0.045, leg_z * 2.0 - 0.04), (-leg_x, stretcher_y, 0.0)), frame_mat)
    _add_part(scene, "stretcher_right", _make_box((0.04, 0.045, leg_z * 2.0 - 0.04), (leg_x, stretcher_y, 0.0)), frame_mat)
    _add_part(scene, "stretcher_center_rail", _make_box((leg_x * 2.0 - 0.04, 0.045, 0.05), (0.0, stretcher_y, 0.0)), frame_mat)
    _add_part(scene, "stretcher_joint_l", _make_box((0.065, 0.06, 0.075), (-leg_x, stretcher_y, 0.0)), accent_mat)
    _add_part(scene, "stretcher_joint_r", _make_box((0.065, 0.06, 0.075), (leg_x, stretcher_y, 0.0)), accent_mat)

    return _ground_scene(scene)


def _build_chair_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Complete procedural chair (dining, armchair, throne, stool, sofa, or swivel office chair)."""
    scene = trimesh.Scene()
    primary_rgba = _resolve_color(parsed, (164, 114, 68, 255))
    is_office = parsed.subtype == "office_chair"
    is_armchair = parsed.subtype in {"armchair", "throne", "sofa"} or "armrests" in parsed.components
    is_stool = parsed.subtype == "stool"
    is_sofa = parsed.subtype == "sofa"

    frame_mat = MaterialSpec(
        "chair_frame",
        (46, 50, 58, 255) if is_office else primary_rgba,
        metallic=0.65 if is_office else 0.08,
        roughness=0.35 if is_office else 0.62,
    )
    cushion_rgba = (
        _COLOR_RGBA[parsed.primary_color]
        if (is_office and parsed.primary_color in _COLOR_RGBA)
        else ((52, 58, 68, 255) if is_office else _shade(primary_rgba, 0.62))
    )
    cushion_mat = MaterialSpec("chair_upholstery", cushion_rgba, metallic=0.05, roughness=0.76)
    chrome_mat = MaterialSpec("chair_chrome", (198, 204, 214, 255), metallic=0.92, roughness=0.18)
    rubber_mat = MaterialSpec("chair_caster_rubber", (34, 36, 40, 255), metallic=0.05, roughness=0.82)

    if is_office:
        # 5-star swivel base with casters
        base_y = 0.085
        _add_part(scene, "base_hub", _make_cylinder(0.065, 0.07, (0.0, base_y, 0.0), axis="y", sections=20), chrome_mat)
        for i, angle in enumerate(np.linspace(0.0, 2.0 * np.pi, 5, endpoint=False)):
            ca, sa = float(np.cos(angle)), float(np.sin(angle))
            _add_part(
                scene,
                f"base_spoke_{i+1}",
                _make_box((0.32, 0.036, 0.048), (ca * 0.17, base_y - 0.008, sa * 0.17), rot_xyz=(0.0, -float(angle), 0.0)),
                chrome_mat,
            )
            cx, cz = ca * 0.31, sa * 0.31
            _add_part(scene, f"caster_stem_{i+1}", _make_cylinder(0.014, 0.045, (cx, 0.055, cz), axis="y", sections=12), frame_mat)
            _add_part(scene, f"caster_wheel_{i+1}", _make_cylinder(0.028, 0.026, (cx, 0.028, cz), axis="x", sections=16, rot_xyz=(0.0, -float(angle), 0.0)), rubber_mat)

        # Hydraulic gas lift & tilt mechanism
        _add_part(scene, "gas_lift_cylinder", _make_cylinder(0.030, 0.34, (0.0, 0.27, 0.0), axis="y", sections=20), chrome_mat)
        _add_part(scene, "tilt_mechanism", _make_box((0.20, 0.07, 0.22), (0.0, 0.44, -0.02)), frame_mat)

        # Seat pan + padded cushion
        _add_part(scene, "seat_shell", _make_box((0.54, 0.04, 0.52), (0.0, 0.49, 0.0)), frame_mat)
        _add_part(scene, "seat_cushion", _make_tapered_box((0.52, 0.50), (0.48, 0.46), 0.06, (0.0, 0.535, 0.0)), cushion_mat)

        # Armrests (T-bars)
        for side, ax in (("left", -0.30), ("right", 0.30)):
            _add_part(scene, f"armrest_post_{side}", _make_box((0.036, 0.22, 0.055), (ax, 0.60, -0.02)), chrome_mat)
            _add_part(scene, f"armrest_pad_{side}", _make_box((0.075, 0.032, 0.28), (ax, 0.72, 0.02)), rubber_mat)

        # Spine bar + contoured backrest + lumbar + headrest
        _add_part(scene, "back_spine", _make_box((0.09, 0.44, 0.035), (0.0, 0.70, -0.265), rot_xyz=(-0.10, 0.0, 0.0)), chrome_mat)
        _add_part(scene, "backrest_frame", _make_box((0.50, 0.58, 0.04), (0.0, 0.87, -0.25), rot_xyz=(-0.10, 0.0, 0.0)), frame_mat)
        _add_part(scene, "backrest_cushion", _make_box((0.46, 0.54, 0.05), (0.0, 0.87, -0.22), rot_xyz=(-0.10, 0.0, 0.0)), cushion_mat)
        _add_part(scene, "lumbar_support", _make_box((0.42, 0.11, 0.045), (0.0, 0.70, -0.19), rot_xyz=(-0.10, 0.0, 0.0)), cushion_mat)
        _add_part(scene, "headrest_post", _make_box((0.10, 0.10, 0.028), (0.0, 1.18, -0.27)), chrome_mat)
        _add_part(scene, "headrest_pad", _make_tapered_box((0.28, 0.075), (0.24, 0.06), 0.14, (0.0, 1.26, -0.25)), cushion_mat)
        return _ground_scene(scene)

    seat_w = 1.56 if is_sofa else 0.58
    seat_d = 0.68 if is_sofa else 0.56
    seat_y = 0.68 if is_stool else 0.45
    leg_h = seat_y - 0.045
    lx_off = seat_w / 2.0 - 0.075
    lz_off = seat_d / 2.0 - 0.075

    # Seat base frame & cushion
    _add_part(scene, "seat_frame", _make_box((seat_w, 0.048, seat_d), (0.0, seat_y, 0.0)), frame_mat)
    _add_part(
        scene,
        "seat_cushion",
        _make_tapered_box((seat_w - 0.03, seat_d - 0.03), (seat_w - 0.07, seat_d - 0.07), 0.055 if not is_sofa else 0.11, (0.0, seat_y + (0.052 if not is_sofa else 0.08), 0.01)),
        cushion_mat,
    )

    # Under-seat apron rails
    apron_y = seat_y - 0.05
    _add_part(scene, "apron_front", _make_box((lx_off * 2.0, 0.052, 0.035), (0.0, apron_y, lz_off)), frame_mat)
    _add_part(scene, "apron_back", _make_box((lx_off * 2.0, 0.052, 0.035), (0.0, apron_y, -lz_off)), frame_mat)
    _add_part(scene, "apron_left", _make_box((0.035, 0.052, lz_off * 2.0), (-lx_off, apron_y, 0.0)), frame_mat)
    _add_part(scene, "apron_right", _make_box((0.035, 0.052, lz_off * 2.0), (lx_off, apron_y, 0.0)), frame_mat)

    # Four legs + foot caps + corner joints
    for label, lx, lz in (("fl", -lx_off, lz_off), ("fr", lx_off, lz_off), ("bl", -lx_off, -lz_off), ("br", lx_off, -lz_off)):
        _add_part(scene, f"leg_{label}", _make_tapered_box((0.042, 0.042), (0.062, 0.062), leg_h - 0.02, (lx, 0.02 + (leg_h - 0.02) / 2.0, lz)), frame_mat)
        _add_part(scene, f"foot_cap_{label}", _make_box((0.046, 0.02, 0.046), (lx, 0.01, lz)), rubber_mat)
        _add_part(scene, f"corner_joint_{label}", _make_box((0.075, 0.045, 0.075), (lx, apron_y, lz)), chrome_mat)

    # Lower stretcher rails
    st_y = 0.22 if is_stool else 0.16
    _add_part(scene, "stretcher_left", _make_box((0.032, 0.034, lz_off * 2.0), (-lx_off, st_y, 0.0)), frame_mat)
    _add_part(scene, "stretcher_right", _make_box((0.032, 0.034, lz_off * 2.0), (lx_off, st_y, 0.0)), frame_mat)
    _add_part(scene, "stretcher_front", _make_box((lx_off * 2.0, 0.034, 0.032), (0.0, st_y, lz_off)), frame_mat)
    _add_part(scene, "stretcher_rear", _make_box((lx_off * 2.0, 0.034, 0.032), (0.0, st_y, -lz_off)), frame_mat)

    # Backrest (omitted on stool)
    if not is_stool:
        back_h = 0.62 if not is_sofa else 0.56
        back_z = -lz_off - 0.02
        tilt = -0.10
        _add_part(scene, "back_stile_left", _make_box((0.052, back_h, 0.046), (-lx_off, seat_y + back_h / 2.0, back_z), rot_xyz=(tilt, 0.0, 0.0)), frame_mat)
        _add_part(scene, "back_stile_right", _make_box((0.052, back_h, 0.046), (lx_off, seat_y + back_h / 2.0, back_z), rot_xyz=(tilt, 0.0, 0.0)), frame_mat)
        _add_part(scene, "back_crest_rail", _make_box((seat_w, 0.095, 0.048), (0.0, seat_y + back_h - 0.035, back_z - 0.028), rot_xyz=(tilt, 0.0, 0.0)), frame_mat)
        for i, frac in enumerate((0.28, 0.50, 0.72)):
            _add_part(
                scene,
                f"back_slat_{i+1}",
                _make_box((seat_w - 0.12, 0.068, 0.032), (0.0, seat_y + back_h * frac, back_z - 0.015 * frac), rot_xyz=(tilt, 0.0, 0.0)),
                frame_mat,
            )
        if is_armchair or parsed.subtype == "throne":
            _add_part(scene, "back_cushion", _make_box((seat_w - 0.14, back_h * 0.68, 0.055 if not is_sofa else 0.12), (0.0, seat_y + back_h * 0.52, back_z + 0.04), rot_xyz=(tilt, 0.0, 0.0)), cushion_mat)

    # Armrests
    if is_armchair:
        arm_y = seat_y + 0.24
        for side, ax in (("left", -lx_off), ("right", lx_off)):
            _add_part(scene, f"arm_post_front_{side}", _make_box((0.045, 0.22, 0.045), (ax, seat_y + 0.12, lz_off - 0.02)), frame_mat)
            _add_part(scene, f"arm_rail_{side}", _make_box((0.068, 0.042, seat_d - 0.04), (ax, arm_y, -0.01)), frame_mat)
            _add_part(scene, f"arm_pad_{side}", _make_box((0.078, 0.028, seat_d - 0.16), (ax, arm_y + 0.032, 0.0)), cushion_mat)

    return _ground_scene(scene)


def _build_car_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Complete multi-material procedural car (sports car, hypercar, race car, sedan, SUV, truck)."""
    scene = trimesh.Scene()
    body_default = (206, 36, 36, 255)  # Sporty red default when unspecified
    body_rgba = _resolve_color(parsed, body_default)
    is_sport = parsed.subtype in {"sports_car", "hypercar", "race_car", "electric_car"} or parsed.subtype is None
    is_electric = parsed.subtype == "electric_car" or "electric" in parsed.geometric_features
    is_suv = parsed.subtype in {"suv", "truck"}
    is_futuristic = parsed.style == "futuristic" or parsed.subtype == "hypercar"

    paint_mat = MaterialSpec("car_body_paint", body_rgba, metallic=0.68, roughness=0.22)
    paint_dark_mat = MaterialSpec("car_body_accent", _shade(body_rgba, 0.72), metallic=0.55, roughness=0.30)
    trim_mat = MaterialSpec("car_carbon_trim", (30, 34, 40, 255), metallic=0.35, roughness=0.45)
    rubber_mat = MaterialSpec("car_tire_rubber", (26, 28, 32, 255), metallic=0.05, roughness=0.88)
    rim_mat = MaterialSpec("car_alloy_rim", (196, 204, 214, 255), metallic=0.92, roughness=0.18)
    caliper_mat = MaterialSpec("car_brake_caliper", (218, 44, 44, 255) if parsed.primary_color != "red" else (228, 174, 42, 255), metallic=0.65, roughness=0.30)
    glass_mat = MaterialSpec("car_tinted_glass", (34, 48, 66, 255), metallic=0.40, roughness=0.08)
    headlight_mat = MaterialSpec(
        "car_headlight",
        (210, 240, 255, 255) if (is_electric or is_futuristic) else (255, 248, 224, 255),
        metallic=0.20,
        roughness=0.10,
    )
    taillight_mat = MaterialSpec("car_taillight", (235, 32, 32, 255), metallic=0.25, roughness=0.14)
    chrome_mat = MaterialSpec("car_chrome", (216, 222, 232, 255), metallic=0.96, roughness=0.14)

    # Length along X (+X front, -X rear), Width along Z, Height along Y
    body_w = 1.38 if is_sport else 1.28
    half_w = body_w / 2.0
    wheel_r = 0.255 if not is_suv else 0.30
    wheel_y = wheel_r
    wheel_w = 0.20 if is_sport else 0.17
    clearance = 0.11 if is_sport else 0.20

    # 1. Underbody chassis pan & side skirts
    _add_part(scene, "chassis_underbody", _make_box((3.04, 0.08, body_w - 0.10), (0.0, clearance + 0.04, 0.0)), trim_mat)
    for side, sz in (("left", half_w - 0.02), ("right", -(half_w - 0.02))):
        _add_part(scene, f"side_skirt_{side}", _make_box((1.56, 0.09, 0.08), (0.0, clearance + 0.06, sz)), trim_mat)

    # 2. Sculpted main body profile (extruded XY side silhouette — sleek wedge nose for sports/hypercar!)
    if is_suv:
        side_profile = [
            (-1.52, clearance + 0.08),
            (1.52, clearance + 0.08),
            (1.58, clearance + 0.36),
            (1.42, clearance + 0.56),
            (0.68, clearance + 0.62),
            (0.42, clearance + 1.08),
            (-1.26, clearance + 1.08),
            (-1.46, clearance + 0.68),
            (-1.56, clearance + 0.36),
        ]
    elif is_sport:
        side_profile = [
            (-1.58, clearance + 0.08),
            (1.56, clearance + 0.07),
            (1.66, clearance + 0.24),   # low aero nose tip
            (1.42, clearance + 0.38),   # sloped nose hood
            (0.72, clearance + 0.48),   # hood crest
            (0.32, clearance + 0.50),   # base of windshield
            (-0.98, clearance + 0.52),  # rear haunch beltline
            (-1.54, clearance + 0.46),  # rear deck edge
            (-1.62, clearance + 0.26),  # rear fascia
        ]
    else:
        side_profile = [
            (-1.50, clearance + 0.08),
            (1.50, clearance + 0.08),
            (1.58, clearance + 0.28),
            (1.38, clearance + 0.48),
            (0.58, clearance + 0.52),
            (-1.05, clearance + 0.54),
            (-1.48, clearance + 0.46),
            (-1.54, clearance + 0.26),
        ]
    _add_part(scene, "body_shell_main", _make_extruded_xy_polygon(side_profile, body_w - 0.08), paint_mat)

    # Sculpted hood power dome & intake vents
    _add_part(
        scene,
        "hood_panel",
        _make_box((0.92, 0.055, body_w - 0.38), (0.98, clearance + (0.42 if is_sport else 0.49), 0.0), rot_xyz=(0.0, 0.0, -0.10)),
        paint_dark_mat,
    )
    if is_sport:
        for side, sz in (("left", 0.22), ("right", -0.22)):
            _add_part(scene, f"hood_vent_{side}", _make_box((0.26, 0.03, 0.14), (0.95, clearance + 0.45, sz), rot_xyz=(0.0, 0.0, -0.10)), trim_mat)

    # Flared front & rear fenders over wheel arches
    for axle, wx in (("front", 0.96), ("rear", -0.96)):
        for side, sz in (("left", half_w - 0.06), ("right", -(half_w - 0.06))):
            _add_part(
                scene,
                f"fender_flare_{axle}_{side}",
                _make_cylinder(wheel_r + 0.085, 0.16, (wx, wheel_y + 0.04, sz), axis="z", sections=20),
                paint_mat,
            )

    # 3. Cabin glasshouse, windshield, rear fastback window, roof, and pillars
    if not is_suv:
        cabin_profile = [
            (-1.06, clearance + 0.49),
            (0.46, clearance + 0.49),
            (0.06, clearance + (0.88 if is_sport else 0.96)),
            (-0.62, clearance + (0.86 if is_sport else 0.95)),
        ]
        _add_part(scene, "cabin_glasshouse", _make_extruded_xy_polygon(cabin_profile, body_w - 0.28), glass_mat)
        # Roof cap in body paint
        _add_part(scene, "cabin_roof_panel", _make_box((0.76, 0.055, body_w - 0.34), (-0.28, clearance + (0.89 if is_sport else 0.97), 0.0)), paint_mat)
        # Sloped front windshield & rear glass accent frames
        _add_part(scene, "windshield_front", _make_box((0.52, 0.025, body_w - 0.34), (0.28, clearance + (0.69 if is_sport else 0.74), 0.0), rot_xyz=(0.0, 0.0, -0.78 if is_sport else -0.82)), glass_mat)
        _add_part(scene, "rear_window", _make_box((0.52, 0.025, body_w - 0.36), (-0.84, clearance + (0.68 if is_sport else 0.74), 0.0), rot_xyz=(0.0, 0.0, 0.68 if is_sport else 0.78)), glass_mat)
        # A & C pillars on left/right
        for side, sz in (("left", half_w - 0.16), ("right", -(half_w - 0.16))):
            _add_part(scene, f"pillar_a_{side}", _make_box((0.48, 0.04, 0.05), (0.26, clearance + (0.69 if is_sport else 0.73), sz), rot_xyz=(0.0, 0.0, -0.78 if is_sport else -0.82)), trim_mat)
            _add_part(scene, f"pillar_c_{side}", _make_box((0.46, 0.04, 0.055), (-0.83, clearance + (0.68 if is_sport else 0.73), sz), rot_xyz=(0.0, 0.0, 0.68 if is_sport else 0.78)), paint_mat)
            _add_part(scene, f"side_window_{side}", _make_box((0.86, 0.24, 0.025), (-0.28, clearance + 0.68, sz - (0.015 if sz > 0 else -0.015))), glass_mat)
        # Rear deck engine louvers on sports/hypercar
        if is_sport:
            for i, lx in enumerate((-1.14, -1.26, -1.38)):
                _add_part(scene, f"engine_louver_{i+1}", _make_box((0.06, 0.02, 0.56), (lx, clearance + 0.52 - i * 0.015, 0.0), rot_xyz=(0.0, 0.0, 0.08)), trim_mat)
    else:
        # SUV / truck windows
        _add_part(scene, "windshield_front", _make_box((0.52, 0.03, body_w - 0.26), (0.56, clearance + 0.85, 0.0), rot_xyz=(0.0, 0.0, -1.04)), glass_mat)
        _add_part(scene, "rear_window", _make_box((0.44, 0.03, body_w - 0.26), (-1.36, clearance + 0.86, 0.0), rot_xyz=(0.0, 0.0, 1.15)), glass_mat)
        for side, sz in (("left", half_w - 0.045), ("right", -(half_w - 0.045))):
            _add_part(scene, f"side_window_{side}", _make_box((1.58, 0.34, 0.025), (-0.42, clearance + 0.85, sz)), glass_mat)

    # 4. Doors, handles, side mirrors, side air intakes
    for side, sgn in (("left", 1.0), ("right", -1.0)):
        sz = sgn * (half_w - 0.03)
        _add_part(scene, f"door_panel_{side}", _make_box((0.92, 0.28, 0.03), (-0.08, clearance + 0.30, sz)), paint_dark_mat)
        _add_part(scene, f"door_handle_{side}", _make_box((0.14, 0.028, 0.035), (-0.34, clearance + 0.38, sgn * (half_w - 0.005))), chrome_mat)
        # Side mirrors on stalks
        _add_part(scene, f"mirror_stalk_{side}", _make_box((0.06, 0.035, 0.12), (0.30, clearance + 0.54, sgn * (half_w - 0.02))), trim_mat)
        _add_part(scene, f"mirror_housing_{side}", _make_box((0.12, 0.068, 0.13), (0.28, clearance + 0.56, sgn * (half_w + 0.08))), paint_mat)
        _add_part(scene, f"mirror_glass_{side}", _make_box((0.02, 0.052, 0.10), (0.22, clearance + 0.56, sgn * (half_w + 0.08))), chrome_mat)
        if is_sport:
            _add_part(scene, f"side_intake_{side}", _make_box((0.36, 0.16, 0.045), (-0.48, clearance + 0.30, sgn * (half_w - 0.02))), trim_mat)

    # 5. Front & rear bumpers, splitter, grille, diffuser, exhaust tips
    _add_part(scene, "bumper_front", _make_box((0.18, 0.18, body_w + 0.04), (1.60, clearance + 0.14, 0.0)), paint_dark_mat)
    _add_part(scene, "front_splitter", _make_box((0.26, 0.032, body_w + 0.06), (1.64, clearance + 0.04, 0.0)), trim_mat)
    _add_part(scene, "front_grille", _make_box((0.08, 0.14, 0.68), (1.66, clearance + 0.16, 0.0)), trim_mat)
    _add_part(scene, "front_grille_slat", _make_box((0.09, 0.02, 0.64), (1.665, clearance + 0.17, 0.0)), chrome_mat)

    _add_part(scene, "bumper_rear", _make_box((0.16, 0.20, body_w + 0.04), (-1.56, clearance + 0.18, 0.0)), paint_dark_mat)
    _add_part(scene, "rear_diffuser", _make_box((0.22, 0.10, body_w - 0.16), (-1.58, clearance + 0.08, 0.0)), trim_mat)
    for i, fz in enumerate((-0.34, -0.17, 0.0, 0.17, 0.34)):
        _add_part(scene, f"diffuser_fin_{i+1}", _make_box((0.18, 0.09, 0.025), (-1.62, clearance + 0.08, fz)), trim_mat)

    if not is_electric:
        for side, ez in (("left", 0.38), ("right", -0.38)):
            _add_part(scene, f"exhaust_tip_{side}", _make_cylinder(0.042, 0.12, (-1.64, clearance + 0.14, ez), axis="x", sections=18), chrome_mat)

    # 6. Headlights & taillights
    for side, sgn in (("left", 1.0), ("right", -1.0)):
        hl_z = sgn * 0.44
        _add_part(scene, f"headlight_housing_{side}", _make_box((0.14, 0.08, 0.26), (1.58, clearance + 0.26, hl_z), rot_xyz=(0.0, 0.0, -0.18)), trim_mat)
        _add_part(scene, f"headlight_lens_{side}", _make_box((0.10, 0.055, 0.22), (1.61, clearance + 0.265, hl_z), rot_xyz=(0.0, 0.0, -0.18)), headlight_mat)
        tl_z = sgn * 0.44
        _add_part(scene, f"taillight_housing_{side}", _make_box((0.08, 0.075, 0.28), (-1.58, clearance + 0.36, tl_z)), trim_mat)
        _add_part(scene, f"taillight_lens_{side}", _make_box((0.06, 0.052, 0.24), (-1.60, clearance + 0.36, tl_z)), taillight_mat)
    if is_futuristic or is_electric:
        _add_part(scene, "taillight_lightbar", _make_box((0.05, 0.032, body_w - 0.34), (-1.605, clearance + 0.36, 0.0)), taillight_mat)

    # 7. Aerodynamic rear wing / spoiler (sports car, hypercar, race car, or explicitly requested)
    if is_sport or "spoiler" in parsed.components or "aerodynamic" in parsed.geometric_features:
        for side, sz in (("left", 0.34), ("right", -0.34)):
            _add_part(scene, f"spoiler_strut_{side}", _make_box((0.14, 0.22, 0.035), (-1.38, clearance + 0.56, sz), rot_xyz=(0.0, 0.0, 0.16)), trim_mat)
        _add_part(scene, "spoiler_blade", _make_box((0.28, 0.032, body_w - 0.06), (-1.42, clearance + 0.67, 0.0), rot_xyz=(0.0, 0.0, 0.12)), paint_dark_mat)
        for side, sz in (("left", half_w - 0.02), ("right", -(half_w - 0.02))):
            _add_part(scene, f"spoiler_endplate_{side}", _make_box((0.34, 0.11, 0.025), (-1.42, clearance + 0.67, sz)), trim_mat)

    # 8. Four complete wheel assemblies (tire + rim + 5 spokes + hub cap + brake caliper)
    for axle, wx in (("front", 0.96), ("rear", -0.96)):
        for side, sgn in (("left", 1.0), ("right", -1.0)):
            wz = sgn * (half_w - 0.03)
            tag = f"{axle}_{side}"
            _add_part(scene, f"tire_{tag}", _make_cylinder(wheel_r, wheel_w, (wx, wheel_y, wz), axis="z", sections=32), rubber_mat)
            _add_part(scene, f"rim_barrel_{tag}", _make_cylinder(wheel_r * 0.68, wheel_w + 0.012, (wx, wheel_y, wz), axis="z", sections=24), rim_mat)
            _add_part(scene, f"rim_center_{tag}", _make_cylinder(wheel_r * 0.22, wheel_w + 0.03, (wx, wheel_y, wz), axis="z", sections=16), chrome_mat)
            _add_part(scene, f"brake_caliper_{tag}", _make_box((0.09, 0.11, wheel_w - 0.02), (wx + (0.09 if axle == "front" else -0.09), wheel_y + 0.02, wz - sgn * 0.01)), caliper_mat)
            # 5 visible alloy spokes on outer wheel face
            outer_z = wz + sgn * (wheel_w / 2.0 + 0.008)
            for si, angle in enumerate(np.linspace(0.0, 2.0 * np.pi, 5, endpoint=False)):
                sx = wx + float(np.cos(angle)) * (wheel_r * 0.40)
                sy = wheel_y + float(np.sin(angle)) * (wheel_r * 0.40)
                _add_part(
                    scene,
                    f"spoke_{tag}_{si+1}",
                    _make_box((wheel_r * 0.50, 0.026, 0.018), (sx, sy, outer_z), rot_xyz=(0.0, 0.0, float(angle))),
                    rim_mat,
                )

    return _ground_scene(scene)


def _build_spaceship_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Complete multi-material procedural spaceship (fighter, shuttle, cruiser, rocket)."""
    scene = trimesh.Scene()
    hull_rgba = _resolve_color(parsed, (218, 224, 234, 255))
    hull_mat = MaterialSpec("ship_hull", hull_rgba, metallic=0.72, roughness=0.28)
    hull_accent = MaterialSpec("ship_hull_accent", _shade(hull_rgba, 0.62), metallic=0.68, roughness=0.35)
    dark_metal = MaterialSpec("ship_dark_metal", (48, 54, 66, 255), metallic=0.82, roughness=0.34)
    canopy_mat = MaterialSpec("ship_canopy_glass", (28, 72, 110, 255), metallic=0.45, roughness=0.08)
    thruster_glow = MaterialSpec("ship_thruster_core", (68, 206, 255, 255), metallic=0.15, roughness=0.12)
    nav_red = MaterialSpec("ship_nav_port", (235, 42, 42, 255), metallic=0.1, roughness=0.15)
    nav_green = MaterialSpec("ship_nav_starboard", (42, 222, 96, 255), metallic=0.1, roughness=0.15)

    # Axis: +X nose forward, -X engines rear, +Y up, ±Z wingspan
    # 1. Fuselage sections + spine + side chines
    _add_part(scene, "fuselage_core", _make_box((2.05, 0.36, 0.72), (-0.05, 0.44, 0.0)), hull_mat)
    _add_part(scene, "fuselage_spine", _make_tapered_box((1.70, 0.30), (1.35, 0.16), 0.18, (-0.12, 0.68, 0.0)), hull_accent)
    _add_part(scene, "fuselage_belly", _make_tapered_box((1.55, 0.42), (1.90, 0.68), 0.12, (-0.08, 0.20, 0.0)), dark_metal)
    for side, sgn in (("port", 1.0), ("starboard", -1.0)):
        _add_part(scene, f"hull_chine_{side}", _make_box((1.62, 0.22, 0.18), (-0.10, 0.42, sgn * 0.42)), hull_accent)

    # 2. Tapered nose cone & sensor probe
    _add_part(scene, "nose_fairing", _make_frustum(0.32, 0.16, 0.76, (1.34, 0.42, 0.0), axis="x", sections=16), hull_mat)
    _add_part(scene, "nose_cone", _make_frustum(0.16, 0.0, 0.48, (1.96, 0.42, 0.0), axis="x", sections=16), hull_accent)
    _add_part(scene, "sensor_probe", _make_cylinder(0.018, 0.32, (2.26, 0.42, 0.0), axis="x", sections=12), dark_metal)

    # 3. Sloped glass cockpit canopy & frame ribs
    _add_part(scene, "cockpit_canopy", _make_sphere(0.28, (0.48, 0.62, 0.0), scale=(1.95, 0.78, 0.92), subdivisions=2), canopy_mat)
    _add_part(scene, "cockpit_frame_arch", _make_box((0.06, 0.22, 0.50), (0.34, 0.66, 0.0), rot_xyz=(0.0, 0.0, 0.35)), dark_metal)
    _add_part(scene, "cockpit_frame_center", _make_box((0.76, 0.035, 0.04), (0.56, 0.74, 0.0), rot_xyz=(0.0, 0.0, -0.24)), dark_metal)

    # 4. Swept delta main wings + wingtip stabilizers + dorsal tail fin + nav lights
    for side, sgn in (("port", 1.0), ("starboard", -1.0)):
        wing_pts = [
            (0.45, sgn * 0.38),
            (-0.92, sgn * 0.38),
            (-1.26, sgn * 1.48),
            (-0.56, sgn * 1.54),
        ]
        _add_part(scene, f"wing_main_{side}", _make_extruded_xz_polygon(wing_pts, 0.36, 0.44), hull_mat)
        _add_part(scene, f"wing_stripe_{side}", _make_box((0.72, 0.092, 0.22), (-0.42, 0.40, sgn * 0.96), rot_xyz=(0.0, sgn * 0.42, 0.0)), hull_accent)
        # Wingtip vertical stabilizer fin
        fin_pts = [
            (-0.62, 0.40),
            (-1.24, 0.40),
            (-1.38, 0.84),
            (-1.04, 0.84),
        ]
        _add_part(scene, f"wingtip_fin_{side}", _make_extruded_xy_polygon(fin_pts, 0.045, sgn * 1.52), hull_accent)
        nav_mat = nav_red if side == "port" else nav_green
        _add_part(scene, f"nav_light_{side}", _make_sphere(0.045, (-0.56, 0.40, sgn * 1.56), subdivisions=1), nav_mat)

    # Dorsal central vertical tail fin
    tail_pts = [(-0.42, 0.72), (-1.16, 0.72), (-1.38, 1.18), (-0.98, 1.18)]
    _add_part(scene, "dorsal_tail_fin", _make_extruded_xy_polygon(tail_pts, 0.055, 0.0), hull_accent)

    # 5. Twin wing-mounted engine pods + twin central rear thrusters
    pod_positions = (
        ("outer_port", -0.82, 0.42, 0.92, 0.145),
        ("outer_starboard", -0.82, 0.42, -0.92, 0.145),
        ("inner_port", -1.16, 0.44, 0.28, 0.165),
        ("inner_starboard", -1.16, 0.44, -0.28, 0.165),
    )
    for label, ex, ey, ez, er in pod_positions:
        _add_part(scene, f"engine_nacelle_{label}", _make_cylinder(er, 0.88, (ex, ey, ez), axis="x", sections=20), dark_metal)
        _add_part(scene, f"engine_intake_{label}", _make_cylinder(er + 0.02, 0.08, (ex + 0.42, ey, ez), axis="x", sections=20), hull_accent)
        _add_part(scene, f"engine_nozzle_{label}", _make_frustum(er * 0.78, er * 1.04, 0.22, (ex - 0.52, ey, ez), axis="x", sections=20), dark_metal)
        _add_part(scene, f"thruster_core_{label}", _make_cylinder(er * 0.62, 0.08, (ex - 0.61, ey, ez), axis="x", sections=16), thruster_glow)

    # 6. Dorsal radar/antenna & cooling vents + ventral landing skids resting at y=0
    _add_part(scene, "antenna_mast", _make_cylinder(0.018, 0.24, (-0.18, 0.86, 0.0), axis="y", sections=12), dark_metal)
    _add_part(scene, "sensor_pod", _make_sphere(0.048, (-0.18, 0.99, 0.0), subdivisions=1), thruster_glow)
    for i, vx in enumerate((-0.44, -0.60, -0.76)):
        _add_part(scene, f"cooling_vent_{i+1}", _make_box((0.08, 0.045, 0.34), (vx, 0.77, 0.0)), dark_metal)

    # Landing gear skids touching y=0.0
    for side, sgn in (("left", 0.34), ("right", -0.34)):
        _add_part(scene, f"landing_strut_front_{side}", _make_box((0.05, 0.16, 0.05), (0.48, 0.12, sgn)), dark_metal)
        _add_part(scene, f"landing_strut_rear_{side}", _make_box((0.05, 0.16, 0.05), (-0.52, 0.12, sgn)), dark_metal)
        _add_part(scene, f"landing_skid_{side}", _make_box((1.24, 0.045, 0.08), (-0.02, 0.0225, sgn)), dark_metal)

    return _ground_scene(scene)


def _build_castle_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Complete Y-up multi-material procedural castle (or building/house/tower variant)."""
    scene = trimesh.Scene()
    stone_rgba = _resolve_color(parsed, (158, 156, 148, 255))
    stone_mat = MaterialSpec("castle_stone", stone_rgba, metallic=0.04, roughness=0.86)
    stone_dark_mat = MaterialSpec("castle_stone_dark", _shade(stone_rgba, 0.76), metallic=0.05, roughness=0.88)
    roof_mat = MaterialSpec("castle_slate_roof", (54, 68, 92, 255), metallic=0.14, roughness=0.58)
    wood_mat = MaterialSpec("castle_timber_wood", (112, 72, 42, 255), metallic=0.04, roughness=0.78)
    iron_mat = MaterialSpec("castle_iron", (46, 50, 56, 255), metallic=0.78, roughness=0.40)
    window_mat = MaterialSpec("castle_lit_window", (245, 198, 96, 255), metallic=0.10, roughness=0.22)
    banner_mat = MaterialSpec("castle_banner", (186, 36, 40, 255) if parsed.primary_color != "blue" else (40, 92, 192, 255), metallic=0.06, roughness=0.72)

    # 1. Foundation plinth resting cleanly on y=0.0
    _add_part(scene, "foundation_plinth", _make_box((2.96, 0.14, 2.96), (0.0, 0.07, 0.0)), stone_dark_mat)

    wall_y0 = 0.14
    wall_h = 1.02
    wall_cy = wall_y0 + wall_h / 2.0
    w_off = 1.18

    # 2. Four curtain walls (front wall split around gatehouse arch)
    _add_part(scene, "curtain_wall_back", _make_box((2.36, wall_h, 0.24), (0.0, wall_cy, -w_off)), stone_mat)
    _add_part(scene, "curtain_wall_left", _make_box((0.24, wall_h, 2.36), (-w_off, wall_cy, 0.0)), stone_mat)
    _add_part(scene, "curtain_wall_right", _make_box((0.24, wall_h, 2.36), (w_off, wall_cy, 0.0)), stone_mat)
    _add_part(scene, "curtain_wall_front_l", _make_box((0.80, wall_h, 0.24), (-0.78, wall_cy, w_off)), stone_mat)
    _add_part(scene, "curtain_wall_front_r", _make_box((0.80, wall_h, 0.24), (0.78, wall_cy, w_off)), stone_mat)

    # Wall battlements (merlons) along top of back, left, right walls
    merlon_y = wall_y0 + wall_h + 0.09
    for i, coord in enumerate((-0.78, -0.39, 0.0, 0.39, 0.78)):
        _add_part(scene, f"merlon_back_{i+1}", _make_box((0.18, 0.18, 0.22), (coord, merlon_y, -w_off)), stone_dark_mat)
        _add_part(scene, f"merlon_left_{i+1}", _make_box((0.22, 0.18, 0.18), (-w_off, merlon_y, coord)), stone_dark_mat)
        _add_part(scene, f"merlon_right_{i+1}", _make_box((0.22, 0.18, 0.18), (w_off, merlon_y, coord)), stone_dark_mat)

    # Exterior wall buttresses for architectural depth
    for side, bx in (("left", -w_off - 0.14), ("right", w_off + 0.14)):
        for i, bz in enumerate((-0.52, 0.52)):
            _add_part(scene, f"buttress_{side}_{i+1}", _make_tapered_box((0.18, 0.16), (0.09, 0.14), wall_h * 0.78, (bx, wall_y0 + wall_h * 0.39, bz)), stone_dark_mat)

    # 3. Four upright corner towers (properly Y-up!) + collars + battlements + conical slate roofs + finials
    tower_h = 1.62
    tower_cy = wall_y0 + tower_h / 2.0
    for label, tx, tz in (("fl", -w_off, w_off), ("fr", w_off, w_off), ("bl", -w_off, -w_off), ("br", w_off, -w_off)):
        _add_part(scene, f"tower_base_{label}", _make_frustum(0.37, 0.31, 0.22, (tx, wall_y0 + 0.11, tz), axis="y", sections=24), stone_dark_mat)
        _add_part(scene, f"tower_shaft_{label}", _make_cylinder(0.30, tower_h, (tx, tower_cy, tz), axis="y", sections=24), stone_mat)
        _add_part(scene, f"tower_corbel_{label}", _make_frustum(0.30, 0.37, 0.14, (tx, wall_y0 + tower_h + 0.05, tz), axis="y", sections=24), stone_dark_mat)
        # 6 merlons around each tower parapet
        for mi, angle in enumerate(np.linspace(0.0, 2.0 * np.pi, 6, endpoint=False)):
            mx = tx + float(np.cos(angle)) * 0.32
            mz = tz + float(np.sin(angle)) * 0.32
            _add_part(scene, f"tower_merlon_{label}_{mi+1}", _make_box((0.11, 0.15, 0.11), (mx, wall_y0 + tower_h + 0.19, mz), rot_xyz=(0.0, -float(angle), 0.0)), stone_dark_mat)
        # Tall conical spire roof + iron finial
        roof_y = wall_y0 + tower_h + 0.56
        _add_part(scene, f"tower_roof_{label}", _make_frustum(0.38, 0.0, 0.78, (tx, roof_y, tz), axis="y", sections=24), roof_mat)
        _add_part(scene, f"tower_finial_{label}", _make_cylinder(0.018, 0.24, (tx, roof_y + 0.48, tz), axis="y", sections=12), iron_mat)
        # Narrow tower windows facing outward
        win_z = tz + (0.295 if tz > 0 else -0.295)
        _add_part(scene, f"tower_window_{label}", _make_box((0.10, 0.22, 0.04), (tx, wall_y0 + 1.08, win_z)), window_mat)

    # 4. Grand front gatehouse, archway lintel, iron portcullis gate & wooden drawbridge
    _add_part(scene, "gate_pilaster_left", _make_box((0.24, wall_h + 0.36, 0.36), (-0.42, wall_y0 + (wall_h + 0.36) / 2.0, w_off + 0.08)), stone_dark_mat)
    _add_part(scene, "gate_pilaster_right", _make_box((0.24, wall_h + 0.36, 0.36), (0.42, wall_y0 + (wall_h + 0.36) / 2.0, w_off + 0.08)), stone_dark_mat)
    _add_part(scene, "gate_arch_lintel", _make_box((1.08, 0.42, 0.36), (0.0, wall_y0 + wall_h + 0.04, w_off + 0.08)), stone_dark_mat)
    for i, gx in enumerate((-0.38, -0.19, 0.0, 0.19, 0.38)):
        _add_part(scene, f"gate_merlon_{i+1}", _make_box((0.12, 0.18, 0.20), (gx, wall_y0 + wall_h + 0.34, w_off + 0.08)), stone_dark_mat)
    # Recessed wooden gate door + iron portcullis bars + lowered drawbridge
    _add_part(scene, "gate_door_wood", _make_box((0.62, 0.80, 0.08), (0.0, wall_y0 + 0.40, w_off + 0.02)), wood_mat)
    for i, bx in enumerate((-0.20, 0.0, 0.20)):
        _add_part(scene, f"portcullis_vbar_{i+1}", _make_box((0.035, 0.78, 0.04), (bx, wall_y0 + 0.40, w_off + 0.075)), iron_mat)
    _add_part(scene, "portcullis_hbar_1", _make_box((0.60, 0.04, 0.04), (0.0, wall_y0 + 0.62, w_off + 0.075)), iron_mat)
    _add_part(scene, "portcullis_hbar_2", _make_box((0.60, 0.04, 0.04), (0.0, wall_y0 + 0.34, w_off + 0.075)), iron_mat)
    _add_part(scene, "drawbridge_deck", _make_box((0.72, 0.06, 0.68), (0.0, 0.08, w_off + 0.44), rot_xyz=(0.14, 0.0, 0.0)), wood_mat)

    # 5. Tall central inner keep + parapet + lit arched windows + royal banner mast
    keep_h = 2.08
    _add_part(scene, "keep_main_body", _make_box((1.24, keep_h, 1.24), (0.0, wall_y0 + keep_h / 2.0, -0.04)), stone_mat)
    _add_part(scene, "keep_parapet_trim", _make_box((1.38, 0.14, 1.38), (0.0, wall_y0 + keep_h + 0.05, -0.04)), stone_dark_mat)
    for i, offset in enumerate((-0.44, 0.0, 0.44)):
        _add_part(scene, f"keep_merlon_f_{i+1}", _make_box((0.18, 0.18, 0.16), (offset, wall_y0 + keep_h + 0.21, 0.56)), stone_dark_mat)
        _add_part(scene, f"keep_merlon_b_{i+1}", _make_box((0.18, 0.18, 0.16), (offset, wall_y0 + keep_h + 0.21, -0.64)), stone_dark_mat)
    for side, wx in (("l", -0.28), ("r", 0.28)):
        _add_part(scene, f"keep_window_front_hi_{side}", _make_box((0.14, 0.28, 0.04), (wx, wall_y0 + 1.66, 0.59)), window_mat)
        _add_part(scene, f"keep_window_front_lo_{side}", _make_box((0.14, 0.28, 0.04), (wx, wall_y0 + 1.18, 0.59)), window_mat)
        _add_part(scene, f"keep_window_back_{side}", _make_box((0.14, 0.28, 0.04), (wx, wall_y0 + 1.60, -0.67)), window_mat)
    # Keep peaked roof + banner flagpole + fluttering flag
    _add_part(scene, "keep_roof", _make_frustum(0.84, 0.0, 0.72, (0.0, wall_y0 + keep_h + 0.48, -0.04), axis="y", sections=4, rot_xyz=(0.0, np.pi / 4.0, 0.0)), roof_mat)
    _add_part(scene, "keep_flagpole", _make_cylinder(0.022, 0.56, (0.0, wall_y0 + keep_h + 1.06, -0.04), axis="y", sections=12), iron_mat)
    _add_part(scene, "keep_banner_flag", _make_box((0.46, 0.24, 0.025), (0.23, wall_y0 + keep_h + 1.22, -0.04)), banner_mat)

    return _ground_scene(scene)


def _build_robot_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Complete articulated Y-up humanoid robot/mech with joints, hands, visor, core & backpack."""
    scene = trimesh.Scene()
    armor_rgba = _resolve_color(parsed, (172, 182, 198, 255))
    armor_mat = MaterialSpec("robot_armor", armor_rgba, metallic=0.80, roughness=0.28)
    trim_mat = MaterialSpec("robot_armor_trim", _shade(armor_rgba, 0.65), metallic=0.72, roughness=0.36)
    joint_mat = MaterialSpec("robot_dark_joint", (44, 48, 56, 255), metallic=0.68, roughness=0.45)
    glow_rgba = (255, 72, 58, 255) if "red" in parsed.colors and parsed.primary_color != "red" else (58, 214, 255, 255)
    glow_mat = MaterialSpec("robot_emissive_core", glow_rgba, metallic=0.15, roughness=0.10)

    # Facing +Z, +Y up, feet flush at y=0.0
    # 1. Feet & ankle joints
    for side, sgn in (("left", -1.0), ("right", 1.0)):
        lx = sgn * 0.22
        _add_part(scene, f"foot_sole_{side}", _make_box((0.20, 0.08, 0.34), (lx, 0.04, 0.05)), joint_mat)
        _add_part(scene, f"foot_armor_{side}", _make_tapered_box((0.21, 0.28), (0.16, 0.18), 0.07, (lx, 0.105, 0.02)), armor_mat)
        _add_part(scene, f"ankle_joint_{side}", _make_cylinder(0.068, 0.14, (lx, 0.16, 0.0), axis="x", sections=16), joint_mat)

        # 2. Legs (shin + knee joint + thigh + hip joint) — properly Y-up!
        _add_part(scene, f"shin_inner_{side}", _make_cylinder(0.072, 0.42, (lx, 0.39, 0.0), axis="y", sections=18), joint_mat)
        _add_part(scene, f"shin_greave_{side}", _make_tapered_box((0.15, 0.14), (0.19, 0.19), 0.38, (lx, 0.40, 0.025)), armor_mat)
        _add_part(scene, f"knee_joint_{side}", _make_sphere(0.082, (lx, 0.62, 0.0), subdivisions=2), joint_mat)
        _add_part(scene, f"knee_cap_{side}", _make_box((0.13, 0.12, 0.07), (lx, 0.63, 0.09)), trim_mat)
        _add_part(scene, f"thigh_core_{side}", _make_cylinder(0.082, 0.36, (lx, 0.82, 0.0), axis="y", sections=18), joint_mat)
        _add_part(scene, f"thigh_armor_{side}", _make_tapered_box((0.18, 0.18), (0.21, 0.21), 0.32, (lx, 0.84, 0.0)), armor_mat)
        _add_part(scene, f"hip_joint_{side}", _make_sphere(0.085, (lx, 1.02, 0.0), subdivisions=2), joint_mat)

    # 3. Pelvis, segmented waist & armored torso + glowing chest core + backpack
    _add_part(scene, "pelvis_block", _make_tapered_box((0.46, 0.30), (0.56, 0.34), 0.20, (0.0, 1.08, 0.0)), trim_mat)
    _add_part(scene, "abdomen_spine", _make_cylinder(0.15, 0.24, (0.0, 1.28, 0.0), axis="y", sections=18), joint_mat)
    _add_part(scene, "abdomen_plate_1", _make_box((0.36, 0.07, 0.28), (0.0, 1.24, 0.02)), armor_mat)
    _add_part(scene, "abdomen_plate_2", _make_box((0.40, 0.07, 0.30), (0.0, 1.33, 0.02)), armor_mat)

    _add_part(scene, "torso_chest", _make_tapered_box((0.56, 0.36), (0.76, 0.44), 0.48, (0.0, 1.62, 0.0)), armor_mat)
    _add_part(scene, "chest_bezel", _make_cylinder(0.135, 0.07, (0.0, 1.64, 0.21), axis="z", sections=20), joint_mat)
    _add_part(scene, "chest_reactor_core", _make_cylinder(0.092, 0.08, (0.0, 1.64, 0.22), axis="z", sections=20), glow_mat)
    _add_part(scene, "collar_guard", _make_tapered_box((0.44, 0.28), (0.34, 0.24), 0.08, (0.0, 1.88, 0.0)), trim_mat)

    # Dorsal backpack unit with twin vents
    _add_part(scene, "backpack_body", _make_box((0.46, 0.42, 0.20), (0.0, 1.64, -0.28)), trim_mat)
    for side, sgn in (("left", -1.0), ("right", 1.0)):
        _add_part(scene, f"backpack_vent_{side}", _make_cylinder(0.068, 0.14, (sgn * 0.13, 1.54, -0.39), axis="y", sections=16), joint_mat)
        _add_part(scene, f"backpack_glow_{side}", _make_cylinder(0.048, 0.04, (sgn * 0.13, 1.46, -0.39), axis="y", sections=16), glow_mat)

    # 4. Neck, sculpted helmeted head, visor, glowing eyes, ear pods & antenna
    _add_part(scene, "neck_column", _make_cylinder(0.09, 0.14, (0.0, 1.95, 0.0), axis="y", sections=16), joint_mat)
    _add_part(scene, "head_helmet", _make_tapered_box((0.32, 0.34), (0.28, 0.30), 0.32, (0.0, 2.16, 0.01)), armor_mat)
    _add_part(scene, "head_crest", _make_box((0.08, 0.07, 0.26), (0.0, 2.34, 0.0)), trim_mat)
    _add_part(scene, "head_visor_recess", _make_box((0.26, 0.095, 0.045), (0.0, 2.17, 0.165)), joint_mat)
    for side, sgn in (("left", -1.0), ("right", 1.0)):
        _add_part(scene, f"optic_eye_{side}", _make_box((0.075, 0.045, 0.03), (sgn * 0.068, 2.17, 0.185)), glow_mat)
        _add_part(scene, f"ear_sensor_{side}", _make_cylinder(0.068, 0.06, (sgn * 0.175, 2.16, 0.0), axis="x", sections=16), trim_mat)
    _add_part(scene, "antenna_stalk", _make_cylinder(0.012, 0.22, (0.18, 2.32, -0.02), axis="y", sections=10), joint_mat)
    _add_part(scene, "antenna_tip", _make_sphere(0.028, (0.18, 2.44, -0.02), subdivisions=1), glow_mat)

    # 5. Articulated arms (shoulder pauldrons, joints, upper arms, elbows, forearms, wrists, hands + fingers)
    for side, sgn in (("left", -1.0), ("right", 1.0)):
        ax = sgn * 0.50
        _add_part(scene, f"shoulder_joint_{side}", _make_sphere(0.095, (sgn * 0.43, 1.76, 0.0), subdivisions=2), joint_mat)
        _add_part(scene, f"shoulder_pauldron_{side}", _make_box((0.22, 0.18, 0.26), (sgn * 0.48, 1.82, 0.0), rot_xyz=(0.0, 0.0, -sgn * 0.22)), armor_mat)
        _add_part(scene, f"upper_arm_{side}", _make_cylinder(0.068, 0.30, (ax, 1.56, 0.0), axis="y", sections=16), joint_mat)
        _add_part(scene, f"bicep_armor_{side}", _make_box((0.14, 0.20, 0.14), (ax, 1.58, 0.0)), armor_mat)
        _add_part(scene, f"elbow_joint_{side}", _make_sphere(0.072, (ax, 1.38, 0.0), subdivisions=2), joint_mat)
        _add_part(scene, f"forearm_{side}", _make_tapered_box((0.13, 0.13), (0.15, 0.15), 0.30, (ax, 1.19, 0.03), ), armor_mat)
        _add_part(scene, f"wrist_cuff_{side}", _make_cylinder(0.062, 0.06, (ax, 1.02, 0.03), axis="y", sections=16), trim_mat)
        # Palm + 3 articulated finger blocks + thumb
        _add_part(scene, f"hand_palm_{side}", _make_box((0.10, 0.11, 0.12), (ax, 0.94, 0.03)), joint_mat)
        for fi, fz in enumerate((-0.035, 0.0, 0.035)):
            _add_part(scene, f"finger_{side}_{fi+1}", _make_box((0.032, 0.095, 0.024), (ax, 0.85, 0.03 + fz)), trim_mat)
        _add_part(scene, f"thumb_{side}", _make_box((0.036, 0.072, 0.028), (ax - sgn * 0.055, 0.90, 0.08)), trim_mat)

    return _ground_scene(scene)


# ---------------------------------------------------------------------------
# Explicit Simple Geometric / Prop Builders (NOT silent fallbacks)
# ---------------------------------------------------------------------------


def _build_crate_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    """Multi-part reinforced storage crate / chest with frame battens and metal corner brackets."""
    scene = trimesh.Scene()
    wood_rgba = _resolve_color(parsed, (156, 108, 64, 255))
    wood_mat = MaterialSpec("crate_wood", wood_rgba, metallic=0.04, roughness=0.76)
    trim_mat = MaterialSpec("crate_trim", _shade(wood_rgba, 0.72), metallic=0.05, roughness=0.78)
    iron_mat = MaterialSpec("crate_iron_bracket", (58, 62, 70, 255), metallic=0.78, roughness=0.40)

    _add_part(scene, "crate_body", _make_box((0.92, 0.82, 0.92), (0.0, 0.45, 0.0)), wood_mat)
    # Top/bottom frame rails
    for label, ry in (("top", 0.85), ("bottom", 0.05)):
        _add_part(scene, f"crate_rail_{label}_f", _make_box((1.00, 0.10, 0.08), (0.0, ry, 0.46)), trim_mat)
        _add_part(scene, f"crate_rail_{label}_b", _make_box((1.00, 0.10, 0.08), (0.0, ry, -0.46)), trim_mat)
        _add_part(scene, f"crate_rail_{label}_l", _make_box((0.08, 0.10, 0.92), (-0.46, ry, 0.0)), trim_mat)
        _add_part(scene, f"crate_rail_{label}_r", _make_box((0.08, 0.10, 0.92), (0.46, ry, 0.0)), trim_mat)
    # Corner vertical posts & metal brackets
    for label, cx, cz in (("fl", -0.46, 0.46), ("fr", 0.46, 0.46), ("bl", -0.46, -0.46), ("br", 0.46, -0.46)):
        _add_part(scene, f"crate_post_{label}", _make_box((0.10, 0.90, 0.10), (cx, 0.45, cz)), trim_mat)
        _add_part(scene, f"crate_bracket_top_{label}", _make_box((0.12, 0.08, 0.12), (cx, 0.86, cz)), iron_mat)
        _add_part(scene, f"crate_bracket_bot_{label}", _make_box((0.12, 0.08, 0.12), (cx, 0.04, cz)), iron_mat)
    return _ground_scene(scene)


def _build_sphere_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    scene = trimesh.Scene()
    rgba = _resolve_color(parsed, (124, 158, 224, 255))
    mat = MaterialSpec(
        "sphere_surface",
        rgba,
        metallic=0.35 if "glass" in parsed.materials else 0.25,
        roughness=0.14 if "glass" in parsed.materials else 0.38,
    )
    _add_part(scene, "sphere_primary", _make_sphere(0.85, (0.0, 0.85, 0.0), subdivisions=3), mat)
    return _ground_scene(scene)


def _build_cylinder_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    scene = trimesh.Scene()
    rgba = _resolve_color(parsed, (206, 202, 192, 255))
    mat = MaterialSpec("cylinder_surface", rgba, metallic=0.06, roughness=0.72)
    is_pillar = any(t in parsed.matched_terms for t in ("pillar", "column", "greek pillar", "stone pillar"))
    if is_pillar:
        trim_mat = MaterialSpec("pillar_trim", _shade(rgba, 0.88), metallic=0.05, roughness=0.78)
        _add_part(scene, "pillar_plinth", _make_box((0.78, 0.16, 0.78), (0.0, 0.08, 0.0)), trim_mat)
        _add_part(scene, "pillar_base_torus", _make_cylinder(0.32, 0.10, (0.0, 0.21, 0.0), axis="y", sections=28), trim_mat)
        _add_part(scene, "pillar_shaft", _make_frustum(0.26, 0.22, 1.56, (0.0, 1.04, 0.0), axis="y", sections=24), mat)
        _add_part(scene, "pillar_capital_neck", _make_cylinder(0.28, 0.10, (0.0, 1.87, 0.0), axis="y", sections=28), trim_mat)
        _add_part(scene, "pillar_abacus", _make_box((0.74, 0.14, 0.74), (0.0, 1.99, 0.0)), trim_mat)
    else:
        _add_part(scene, "cylinder_primary", _make_cylinder(0.5, 1.8, (0.0, 0.9, 0.0), axis="y", sections=32), mat)
    return _ground_scene(scene)


def _build_torus_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    scene = trimesh.Scene()
    rgba = _resolve_color(parsed, (214, 170, 56, 255))
    mat = MaterialSpec("torus_surface", rgba, metallic=0.65, roughness=0.28)
    torus = trimesh.creation.torus(major_radius=0.85, minor_radius=0.26, major_sections=48, minor_sections=24)
    torus.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [1.0, 0.0, 0.0]))
    _add_part(scene, "torus_primary", _finalize_trimesh(torus), mat)
    return _ground_scene(scene)


def _build_cone_scene(parsed: ParsedPrompt) -> trimesh.Scene:
    scene = trimesh.Scene()
    rgba = _resolve_color(parsed, (206, 178, 132, 255))
    mat = MaterialSpec("cone_surface", rgba, metallic=0.06, roughness=0.72)
    sections = 4 if "pyramid" in parsed.matched_terms else 32
    rot = (0.0, np.pi / 4.0, 0.0) if sections == 4 else None
    _add_part(scene, "cone_primary", _make_frustum(0.85, 0.0, 1.65, (0.0, 0.825, 0.0), axis="y", sections=sections, rot_xyz=rot), mat)
    return _ground_scene(scene)


_BUILDERS = {
    "table": _build_table_scene,
    "chair": _build_chair_scene,
    "car": _build_car_scene,
    "spaceship": _build_spaceship_scene,
    "castle": _build_castle_scene,
    "robot": _build_robot_scene,
    "crate": _build_crate_scene,
    "sphere": _build_sphere_scene,
    "cylinder": _build_cylinder_scene,
    "torus": _build_torus_scene,
    "cone": _build_cone_scene,
}


class SyntheticGeometryAdapter:
    """Explicitly isolated deterministic procedural 3D generator.

    Produces complete multi-part, multi-material 3D models via rule-based prompt
    parsing and parametric geometry builders. Never silently replaces real neural
    inference and never falls back to an unrelated red cube for unknown prompts.
    """

    ADAPTER_NAME: str = "synthetic_geometry_adapter"
    IS_SYNTHETIC: bool = True

    @classmethod
    def resolve_material_properties(cls, prompt: str) -> dict[str, Any]:
        """Resolve primary PBR material parameters based on structured prompt parsing."""
        parsed = interpret_prompt(prompt)
        default_rgba = (210, 195, 175, 255)
        if parsed.category == "car":
            default_rgba = (206, 36, 36, 255)
        elif parsed.category in {"table", "chair"}:
            default_rgba = (164, 114, 68, 255)
        elif parsed.category == "spaceship":
            default_rgba = (218, 224, 234, 255)
        elif parsed.category == "castle":
            default_rgba = (158, 156, 148, 255)
        elif parsed.category == "robot":
            default_rgba = (172, 182, 198, 255)

        base_color = _resolve_color(parsed, default_rgba)
        metallic = 0.2
        roughness = 0.6

        if any(m in parsed.materials for m in ("wood", "oak", "walnut")):
            metallic = 0.05
            roughness = 0.68
        elif parsed.category == "car":
            metallic = 0.68
            roughness = 0.22
        elif parsed.category == "robot":
            metallic = 0.80
            roughness = 0.28
        elif parsed.category == "spaceship":
            metallic = 0.72
            roughness = 0.28
        elif parsed.category in {"table", "chair"}:
            metallic = 0.06
            roughness = 0.65
        elif any(m in parsed.materials for m in ("metal", "steel", "chrome", "gold")):
            metallic = 0.82
            roughness = 0.24
        elif any(m in parsed.materials for m in ("stone", "brick")):
            metallic = 0.04
            roughness = 0.86

        return {
            "base_color_factor": base_color,
            "metallic_factor": metallic,
            "roughness_factor": roughness,
        }

    @classmethod
    def generate_scene(cls, prompt: str, components: Any = None) -> trimesh.Scene:
        """Generate a named multi-part, multi-material trimesh.Scene for a supported prompt.

        Raises:
            UnsupportedPromptError: If the prompt does not map to a supported category.
        """
        parsed = interpret_prompt(prompt)
        if parsed.category is None or parsed.category not in _BUILDERS:
            raise UnsupportedPromptError(prompt)

        scene = _BUILDERS[parsed.category](parsed)
        scene.metadata["adapter_name"] = cls.ADAPTER_NAME
        scene.metadata["is_synthetic"] = True
        scene.metadata["parsed_prompt"] = parsed.to_dict()
        scene.metadata["component_count"] = len(scene.geometry)
        return scene

    @classmethod
    def generate(cls, prompt: str, components: Any = None) -> trimesh.Trimesh:
        """Generate a combined single trimesh.Trimesh for backward compatibility.

        Raises:
            UnsupportedPromptError: If the prompt does not map to a supported category.
        """
        scene = cls.generate_scene(prompt=prompt, components=components)
        meshes = list(scene.geometry.values())
        if not meshes:
            raise ValueError("Procedural builder returned an empty scene.")
        combined = trimesh.util.concatenate(meshes)
        if not isinstance(combined, trimesh.Trimesh):
            raise ValueError("Combined procedural geometry did not produce a Trimesh.")
        combined.metadata.update(scene.metadata)
        return combined
