"""Generate UV coordinates for 3D meshes."""

import numpy as np
import trimesh


def _generate_face_uv(vertices: np.ndarray) -> np.ndarray:
    """Generate non-degenerate planar UVs for one triangular face."""

    projections = [
        vertices[:, [0, 1]],
        vertices[:, [0, 2]],
        vertices[:, [1, 2]],
    ]

    areas = []

    for projected in projections:
        edge_1 = projected[1] - projected[0]
        edge_2 = projected[2] - projected[0]

        area = abs(
            edge_1[0] * edge_2[1]
            - edge_1[1] * edge_2[0]
        )

        areas.append(area)

    # Select the projection plane with the largest triangle area.
    projected = projections[int(np.argmax(areas))]

    minimum = projected.min(axis=0)
    dimensions = projected.max(axis=0) - minimum
    dimensions[dimensions <= 1e-12] = 1.0

    return (projected - minimum) / dimensions


def generate_uv(
    mesh: trimesh.Trimesh,
    strategy: str = "planar",
) -> trimesh.Trimesh:
    """
    Generate normalized UV coordinates using a selected strategy.

    Planar mapping creates face-local UV coordinates by splitting vertices.
    Spherical and cylindrical mapping assign UVs per existing vertex.

    The original mesh is not modified.
    """

    if not isinstance(mesh, trimesh.Trimesh):
        raise TypeError("Expected a trimesh.Trimesh object.")

    if len(mesh.vertices) == 0 or len(mesh.faces) == 0:
        raise ValueError("Cannot generate UVs for an empty mesh.")

    if strategy not in {"planar", "spherical", "cylindrical"}:
        raise ValueError(
            "Unsupported UV strategy. Choose planar, spherical, or cylindrical."
        )

    vertices = np.asarray(mesh.vertices, dtype=float)

    if not np.isfinite(vertices).all():
        raise ValueError("Mesh contains non-finite vertex coordinates.")

    minimum = vertices.min(axis=0)
    maximum = vertices.max(axis=0)
    center = (minimum + maximum) / 2.0
    dimensions = maximum - minimum

    if strategy == "planar":
        # Duplicate vertices so each face can have independent UV coordinates.
        face_vertices = vertices[mesh.faces]
        uv = np.vstack([
            _generate_face_uv(face)
            for face in face_vertices
        ])

        mapped_mesh = mesh.copy()

        mapped_mesh.vertices = face_vertices.reshape(-1, 3)
        mapped_mesh.faces = np.arange(
            len(mesh.faces) * 3
        ).reshape(-1, 3)

    else:
        centered = vertices - center
        radius = np.linalg.norm(centered, axis=1)

        if np.any(radius <= 1e-12):
            raise ValueError(
                f"{strategy.capitalize()} mapping cannot map vertices at "
                "the mesh center."
            )

        x, y, z = centered.T

        u = (np.arctan2(y, x) / (2.0 * np.pi)) + 0.5

        if strategy == "spherical":
            v = 0.5 - (
                np.arcsin(np.clip(z / radius, -1.0, 1.0)) / np.pi
            )
        else:
            height_range = dimensions[2]

            if height_range <= 1e-12:
                raise ValueError(
                    "Cylindrical mapping requires non-zero height."
                )

            v = (vertices[:, 2] - minimum[2]) / height_range

        uv = np.column_stack((u, v))
        mapped_mesh = mesh.copy()

    if not np.isfinite(uv).all():
        raise ValueError("Generated UV coordinates contain non-finite values.")

    mapped_mesh.visual = trimesh.visual.TextureVisuals(uv=uv)

    return mapped_mesh