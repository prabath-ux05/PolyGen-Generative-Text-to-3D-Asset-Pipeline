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


def compute_crease_normals(
    mesh: trimesh.Trimesh,
    crease_angle_deg: float = 45.0,
) -> np.ndarray:
    """Compute crease-angle-aware per-face-corner normals for split-vertex meshes.

    Adjacent faces sharing a mesh vertex are averaged only when their angle is
    within ``crease_angle_deg`` so curved surfaces (tires, cylinders, domes,
    spheres) shade smoothly while sharp edges (boxes, walls, splitters) remain crisp.
    """
    faces = np.asarray(mesh.faces, dtype=np.int64)
    face_normals = np.asarray(mesh.face_normals, dtype=np.float64)
    face_areas = np.asarray(mesh.area_faces, dtype=np.float64)
    weighted_fn = face_normals * face_areas[:, None]
    cos_threshold = float(np.cos(np.radians(crease_angle_deg)))

    # Map each shared vertex index -> list of incident face indices
    num_verts = len(mesh.vertices)
    vertex_faces: list[list[int]] = [[] for _ in range(num_verts)]
    for f_idx, tri in enumerate(faces):
        vertex_faces[int(tri[0])].append(f_idx)
        vertex_faces[int(tri[1])].append(f_idx)
        vertex_faces[int(tri[2])].append(f_idx)

    out_normals = np.empty((len(faces) * 3, 3), dtype=np.float64)
    for f_idx, tri in enumerate(faces):
        fn = face_normals[f_idx]
        for corner, v_idx in enumerate(tri):
            acc = weighted_fn[f_idx].copy()
            for adj_idx in vertex_faces[int(v_idx)]:
                if adj_idx == f_idx:
                    continue
                if float(np.dot(fn, face_normals[adj_idx])) >= cos_threshold:
                    acc += weighted_fn[adj_idx]
            norm = float(np.linalg.norm(acc))
            if norm > 1e-12:
                out_normals[f_idx * 3 + corner] = acc / norm
            else:
                out_normals[f_idx * 3 + corner] = fn if float(np.linalg.norm(fn)) > 1e-12 else np.array([0.0, 1.0, 0.0])

    return out_normals


def generate_uv(
    mesh: trimesh.Trimesh,
    strategy: str = "planar",
    preserve_normals: bool = True,
    crease_angle_deg: float = 45.0,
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
        if preserve_normals:
            mapped_mesh.vertex_normals = compute_crease_normals(
                mesh, crease_angle_deg=crease_angle_deg
            )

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
        if preserve_normals and len(mesh.vertex_normals) == len(mesh.vertices):
            mapped_mesh.vertex_normals = np.asarray(mesh.vertex_normals, dtype=np.float64).copy()

    if not np.isfinite(uv).all():
        raise ValueError("Generated UV coordinates contain non-finite values.")

    mapped_mesh.visual = trimesh.visual.TextureVisuals(uv=uv)

    return mapped_mesh