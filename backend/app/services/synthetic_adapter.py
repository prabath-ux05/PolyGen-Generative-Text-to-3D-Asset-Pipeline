"""Synthetic geometry adapter for deterministic integration tests and offline local execution.

This adapter provides procedural geometry generation without invoking neural networks or
downloading model weights. It is explicitly isolated and marked as synthetic to ensure it
is never mistaken for real AI inference.
"""

import re
from typing import Any
import numpy as np
import trimesh


def _build_spaceship() -> trimesh.Trimesh:
    fuselage = trimesh.creation.box(extents=(0.7, 0.35, 2.2))
    nose = trimesh.creation.cone(radius=0.32, height=0.8)
    nose.apply_translation((0.0, 0.0, 1.4))
    wings = trimesh.creation.box(extents=(2.4, 0.08, 0.7))
    wings.apply_translation((0.0, -0.02, -0.2))
    cockpit = trimesh.creation.icosphere(subdivisions=1, radius=0.25)
    cockpit.apply_translation((0.0, 0.24, 0.35))
    thruster_l = trimesh.creation.cylinder(radius=0.14, height=0.4)
    thruster_l.apply_translation((-0.24, 0.0, -1.2))
    thruster_r = trimesh.creation.cylinder(radius=0.14, height=0.4)
    thruster_r.apply_translation((0.24, 0.0, -1.2))
    return trimesh.util.concatenate([fuselage, nose, wings, cockpit, thruster_l, thruster_r])


def _build_castle_or_building() -> trimesh.Trimesh:
    keep = trimesh.creation.box(extents=(1.4, 1.2, 1.4))
    keep.apply_translation((0.0, 0.6, 0.0))
    parts = [keep]
    for dx in (-0.75, 0.75):
        for dz in (-0.75, 0.75):
            tower = trimesh.creation.cylinder(radius=0.24, height=1.6)
            tower.apply_translation((dx, 0.8, dz))
            roof = trimesh.creation.cone(radius=0.3, height=0.45)
            roof.apply_translation((dx, 1.75, dz))
            parts.extend([tower, roof])
    return trimesh.util.concatenate(parts)


def _build_robot() -> trimesh.Trimesh:
    torso = trimesh.creation.box(extents=(0.8, 1.0, 0.45))
    torso.apply_translation((0.0, 1.1, 0.0))
    head = trimesh.creation.box(extents=(0.45, 0.42, 0.42))
    head.apply_translation((0.0, 1.88, 0.0))
    arm_l = trimesh.creation.cylinder(radius=0.12, height=0.85)
    arm_l.apply_translation((-0.58, 1.1, 0.0))
    arm_r = trimesh.creation.cylinder(radius=0.12, height=0.85)
    arm_r.apply_translation((0.58, 1.1, 0.0))
    leg_l = trimesh.creation.cylinder(radius=0.14, height=0.75)
    leg_l.apply_translation((-0.22, 0.375, 0.0))
    leg_r = trimesh.creation.cylinder(radius=0.14, height=0.75)
    leg_r.apply_translation((0.22, 0.375, 0.0))
    return trimesh.util.concatenate([torso, head, arm_l, arm_r, leg_l, leg_r])


def _make_box(
    extents: tuple[float, float, float],
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> trimesh.Trimesh:
    """Create a box primitive translated to the given center."""
    part = trimesh.creation.box(extents=extents)
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return part


def _make_cylinder(
    radius: float,
    height: float,
    center: tuple[float, float, float] = (0.0, 0.0, 0.0),
    axis: str = "y",
    sections: int = 24,
) -> trimesh.Trimesh:
    """Create a cylinder primitive oriented along 'x', 'y', or 'z' (default trimesh Z)."""
    part = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    if axis == "y":
        part.apply_transform(
            trimesh.transformations.rotation_matrix(np.pi / 2.0, [1.0, 0.0, 0.0])
        )
    elif axis == "x":
        part.apply_transform(
            trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 1.0, 0.0])
        )
    if center != (0.0, 0.0, 0.0):
        part.apply_translation(center)
    return part


def _combine_parts(parts: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Concatenate multiple valid Trimesh parts into a single Trimesh."""
    combined = trimesh.util.concatenate(parts)
    if not isinstance(combined, trimesh.Trimesh):
        raise ValueError("Combined procedural template did not produce a Trimesh.")
    return combined


def _has_keyword(prompt_lower: str, keywords: tuple[str, ...]) -> bool:
    """Match any keyword as a whole word (or simple plural) in normalized prompt text."""
    pattern = r"\b(?:" + "|".join(re.escape(kw) for kw in keywords) + r")\b"
    return bool(re.search(pattern, prompt_lower))


class SyntheticGeometryAdapter:
    """Explicitly isolated synthetic geometry generator.

    Produces deterministic 3D meshes for pipeline integration testing and local demos.
    Never silently replaces real neural inference.
    """

    ADAPTER_NAME: str = "synthetic_geometry_adapter"
    IS_SYNTHETIC: bool = True

    @classmethod
    def _build_table(cls) -> trimesh.Trimesh:
        """Build a procedural table with tabletop, four legs, and supporting apron rails (Y-up)."""
        parts: list[trimesh.Trimesh] = [
            # Tabletop (top at y=0.80, bottom at y=0.70)
            _make_box(extents=(1.80, 0.10, 1.10), center=(0.0, 0.75, 0.0)),
            # Front & back supporting apron rails
            _make_box(extents=(1.54, 0.08, 0.05), center=(0.0, 0.66, 0.43)),
            _make_box(extents=(1.54, 0.08, 0.05), center=(0.0, 0.66, -0.43)),
            # Left & right supporting apron rails
            _make_box(extents=(0.05, 0.08, 0.86), center=(0.77, 0.66, 0.0)),
            _make_box(extents=(0.05, 0.08, 0.86), center=(-0.77, 0.66, 0.0)),
            # Lower cross-support stretcher bar
            _make_box(extents=(1.54, 0.04, 0.05), center=(0.0, 0.22, 0.0)),
        ]

        # Four legs from y=0.0 to y=0.70
        for lx in (-0.77, 0.77):
            for lz in (-0.43, 0.43):
                parts.append(
                    _make_box(extents=(0.10, 0.70, 0.10), center=(lx, 0.35, lz))
                )

        return _combine_parts(parts)

    @classmethod
    def _build_chair(cls) -> trimesh.Trimesh:
        """Build a procedural chair with seat, backrest, supporting rails, and four legs (Y-up)."""
        parts: list[trimesh.Trimesh] = [
            # Seat (bottom y=0.42, top y=0.48)
            _make_box(extents=(0.64, 0.06, 0.60), center=(0.0, 0.45, 0.0)),
            # Under-seat support rails
            _make_box(extents=(0.50, 0.05, 0.04), center=(0.0, 0.395, 0.23)),
            _make_box(extents=(0.50, 0.05, 0.04), center=(0.0, 0.395, -0.23)),
            _make_box(extents=(0.04, 0.05, 0.46), center=(0.25, 0.395, 0.0)),
            _make_box(extents=(0.04, 0.05, 0.46), center=(-0.25, 0.395, 0.0)),
            # Backrest vertical stiles (at rear z=-0.27, rising from y=0.48 to y=1.06)
            _make_box(extents=(0.06, 0.58, 0.05), center=(-0.25, 0.77, -0.27)),
            _make_box(extents=(0.06, 0.58, 0.05), center=(0.25, 0.77, -0.27)),
            # Backrest top crest rail & middle lumbar slat
            _make_box(extents=(0.56, 0.14, 0.05), center=(0.0, 0.99, -0.27)),
            _make_box(extents=(0.48, 0.10, 0.04), center=(0.0, 0.73, -0.27)),
        ]

        # Four legs from y=0.0 to y=0.42
        for lx in (-0.25, 0.25):
            for lz in (-0.23, 0.23):
                parts.append(
                    _make_box(extents=(0.06, 0.42, 0.06), center=(lx, 0.21, lz))
                )

        return _combine_parts(parts)

    @classmethod
    def _build_car(cls) -> trimesh.Trimesh:
        """Build a procedural car with main body, cabin, four wheels, and simple details (Y-up)."""
        parts: list[trimesh.Trimesh] = [
            # Main lower chassis body (X=length, Y=height, Z=width)
            _make_box(extents=(2.40, 0.44, 1.12), center=(0.0, 0.40, 0.0)),
            # Upper passenger cabin (slightly set back so front hood is longer than rear deck)
            _make_box(extents=(1.15, 0.38, 0.96), center=(-0.10, 0.81, 0.0)),
            # Front & rear bumpers
            _make_box(extents=(0.10, 0.14, 1.16), center=(1.23, 0.27, 0.0)),
            _make_box(extents=(0.10, 0.14, 1.16), center=(-1.23, 0.27, 0.0)),
            # Front grille & subtle rear spoiler detail
            _make_box(extents=(0.05, 0.16, 0.52), center=(1.21, 0.43, 0.0)),
            _make_box(extents=(0.14, 0.06, 0.96), center=(-1.06, 0.65, 0.0)),
        ]

        # Left/right headlights (X=+1.20) and side mirrors
        for sz in (-0.38, 0.38):
            parts.append(
                _make_cylinder(radius=0.07, height=0.06, center=(1.21, 0.46, sz), axis="x", sections=16)
            )
        for sz in (-0.54, 0.54):
            parts.append(
                _make_box(extents=(0.10, 0.07, 0.12), center=(0.35, 0.66, sz))
            )

        # Four wheels (bottom touches y=0.0) + axle hubcap detail (axis='z')
        for wx in (-0.72, 0.72):
            for wz in (-0.56, 0.56):
                parts.append(
                    _make_cylinder(radius=0.22, height=0.16, center=(wx, 0.22, wz), axis="z", sections=24)
                )
                parts.append(
                    _make_cylinder(radius=0.11, height=0.19, center=(wx, 0.22, wz), axis="z", sections=16)
                )

        return _combine_parts(parts)

    @classmethod
    def resolve_material_properties(cls, prompt: str) -> dict[str, Any]:
        """Resolve basic PBR material parameters based on prompt color/material cues."""
        prompt_lower = (prompt or "").lower().strip()

        color_map: tuple[tuple[tuple[str, ...], tuple[int, int, int, int]], ...] = (
            (("red", "crimson", "scarlet"), (205, 42, 42, 255)),
            (("blue", "navy", "azure"), (48, 102, 196, 255)),
            (("green", "emerald", "forest"), (46, 148, 78, 255)),
            (("yellow", "gold", "golden"), (224, 178, 42, 255)),
            (("orange",), (222, 118, 38, 255)),
            (("white", "ivory", "snow"), (236, 238, 242, 255)),
            (("black", "dark", "charcoal", "obsidian"), (48, 52, 60, 255)),
            (("silver", "gray", "grey", "chrome", "steel"), (168, 176, 188, 255)),
            (("wood", "wooden", "oak", "walnut", "timber", "brown"), (156, 102, 58, 255)),
        )

        base_color: tuple[int, int, int, int] = (210, 195, 175, 255)
        metallic = 0.2
        roughness = 0.6

        matched_color = False
        for keywords, rgba in color_map:
            if _has_keyword(prompt_lower, keywords):
                base_color = rgba
                matched_color = True
                break

        if _has_keyword(prompt_lower, ("wood", "wooden", "oak", "walnut", "timber")):
            metallic = 0.05
            roughness = 0.72
        elif _has_keyword(prompt_lower, ("car", "cars", "sedan", "suv", "truck", "vehicle", "automobile", "racecar", "rover")):
            if not matched_color:
                base_color = (185, 52, 52, 255)
            metallic = 0.55
            roughness = 0.30
        elif _has_keyword(prompt_lower, ("table", "tables", "desk", "desks", "chair", "chairs", "armchair", "stool", "seat", "sofa")):
            if not matched_color:
                base_color = (168, 118, 74, 255)
            metallic = 0.06
            roughness = 0.68
        elif _has_keyword(prompt_lower, ("metal", "metallic", "steel", "chrome", "iron", "gold")):
            metallic = 0.80
            roughness = 0.25

        return {
            "base_color_factor": base_color,
            "metallic_factor": metallic,
            "roughness_factor": roughness,
        }

    @classmethod
    def generate(cls, prompt: str, components: Any = None) -> trimesh.Trimesh:
        """Generate a valid procedural mesh based on the prompt.

        Args:
            prompt: Text prompt describing the target object.
            components: Optional model components (ignored by synthetic adapter).

        Returns:
            A valid trimesh.Trimesh object.
        """
        prompt_lower = (prompt or "").lower().strip()

        # Specific multi-part procedural templates
        if _has_keyword(prompt_lower, ("table", "tables", "desk", "desks")):
            return cls._build_table()
        if _has_keyword(prompt_lower, ("chair", "chairs", "armchair", "stool", "seat", "sofa")):
            return cls._build_chair()
        if _has_keyword(prompt_lower, ("car", "cars", "sedan", "suv", "truck", "vehicle", "automobile", "racecar", "rover")):
            return cls._build_car()
        if _has_keyword(prompt_lower, ("spaceship", "spacecraft", "starship", "shuttle")):
            return _build_spaceship()
        if _has_keyword(prompt_lower, ("castle", "building", "fortress", "house", "cottage", "architecture")):
            return _build_castle_or_building()
        if _has_keyword(prompt_lower, ("robot", "mech", "android", "cyborg", "bot")):
            return _build_robot()

        # Single-primitive geometric templates
        if any(kw in prompt_lower for kw in ["sphere", "orb", "ball", "planet"]):
            return trimesh.creation.icosphere(subdivisions=2, radius=1.0)
        if any(kw in prompt_lower for kw in ["cylinder", "column", "pillar", "tube", "bottle"]):
            return trimesh.creation.cylinder(radius=0.5, height=2.0)
        if any(kw in prompt_lower for kw in ["torus", "ring", "donut"]):
            return trimesh.creation.torus(major_radius=1.0, minor_radius=0.3)
        if any(kw in prompt_lower for kw in ["cone", "pyramid", "hat"]):
            return trimesh.creation.cone(radius=0.8, height=1.6)

        # Default procedural primitive: a centered cube/box
        return trimesh.creation.box(extents=(1.0, 1.0, 1.0))
