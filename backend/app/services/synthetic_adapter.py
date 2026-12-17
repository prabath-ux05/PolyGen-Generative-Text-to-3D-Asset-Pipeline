"""Synthetic geometry adapter for deterministic integration tests and offline local execution.

This adapter provides procedural geometry generation without invoking neural networks or
downloading model weights. It is explicitly isolated and marked as synthetic to ensure it
is never mistaken for real AI inference.
"""

from typing import Any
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


def _build_chair() -> trimesh.Trimesh:
    seat = trimesh.creation.box(extents=(0.9, 0.1, 0.9))
    seat.apply_translation((0.0, 0.55, 0.0))
    backrest = trimesh.creation.box(extents=(0.9, 0.9, 0.1))
    backrest.apply_translation((0.0, 1.0, -0.4))
    parts = [seat, backrest]
    for dx in (-0.36, 0.36):
        for dz in (-0.36, 0.36):
            leg = trimesh.creation.cylinder(radius=0.05, height=0.55)
            leg.apply_translation((dx, 0.275, dz))
            parts.append(leg)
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


def _build_car() -> trimesh.Trimesh:
    chassis = trimesh.creation.box(extents=(1.1, 0.35, 2.3))
    chassis.apply_translation((0.0, 0.32, 0.0))
    cabin = trimesh.creation.box(extents=(0.9, 0.35, 1.1))
    cabin.apply_translation((0.0, 0.65, -0.1))
    parts = [chassis, cabin]
    for dx in (-0.58, 0.58):
        for dz in (-0.7, 0.7):
            wheel = trimesh.creation.icosphere(subdivisions=1, radius=0.24)
            wheel.apply_translation((dx, 0.24, dz))
            parts.append(wheel)
    return trimesh.util.concatenate(parts)


class SyntheticGeometryAdapter:
    """Explicitly isolated synthetic geometry generator.

    Produces deterministic 3D meshes for pipeline integration testing and local demos.
    Never silently replaces real neural inference.
    """

    ADAPTER_NAME: str = "synthetic_geometry_adapter"
    IS_SYNTHETIC: bool = True

    @classmethod
    def generate(cls, prompt: str, components: Any = None) -> trimesh.Trimesh:
        """Generate a valid, manifold synthetic mesh based on the prompt.

        Args:
            prompt: Text prompt describing the target object.
            components: Optional model components (ignored by synthetic adapter).

        Returns:
            A clean, watertight trimesh.Trimesh object.
        """
        prompt_lower = (prompt or "").lower().strip()

        # Deterministic shape selection based on prompt keywords
        if any(kw in prompt_lower for kw in ["spaceship", "spacecraft", "starship", "shuttle"]):
            mesh = _build_spaceship()
        elif any(kw in prompt_lower for kw in ["castle", "building", "fortress", "house", "cottage", "architecture"]):
            mesh = _build_castle_or_building()
        elif any(kw in prompt_lower for kw in ["chair", "stool", "seat", "sofa"]):
            mesh = _build_chair()
        elif any(kw in prompt_lower for kw in ["robot", "mech", "android", "cyborg", "bot"]):
            mesh = _build_robot()
        elif any(kw in prompt_lower for kw in ["car", "vehicle", "truck", "sedan", "rover"]):
            mesh = _build_car()
        elif any(kw in prompt_lower for kw in ["sphere", "orb", "ball", "planet"]):
            mesh = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
        elif any(kw in prompt_lower for kw in ["cylinder", "column", "pillar", "tube", "bottle"]):
            mesh = trimesh.creation.cylinder(radius=0.5, height=2.0)
        elif any(kw in prompt_lower for kw in ["torus", "ring", "donut"]):
            mesh = trimesh.creation.torus(major_radius=1.0, minor_radius=0.3)
        elif any(kw in prompt_lower for kw in ["cone", "pyramid", "hat"]):
            mesh = trimesh.creation.cone(radius=0.8, height=1.6)
        else:
            # Default procedural primitive: a centered cube/box
            mesh = trimesh.creation.box(extents=(1.0, 1.0, 1.0))

        return mesh
