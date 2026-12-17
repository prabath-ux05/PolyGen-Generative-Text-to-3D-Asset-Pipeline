
# Texture Engine and Mesh Processing

## Responsibility

This module handles 3D mesh loading, inspection, repair, optimization, UV mapping, texture application, PBR material assignment, and GLB export within PolyGen.

## Mesh Processing

Implemented capabilities:

- Load and process supported 3D mesh formats.
- Inspect mesh geometry, topology, and quality.
- Identify mesh quality issues and generate warnings.
- Repair mesh normals and face winding.
- Optimize meshes using face reduction and simplification.
- Generate planar, spherical, and cylindrical UV coordinates.
- Validate UV coordinates for shape, range, finite values, and degenerate faces.
- Export processed meshes to GLB format.
- Verify exported geometry and preserve UV and PBR material information.

## Texture Engine

Implemented capabilities:

- Generate material-aware procedural textures as a fallback.
- Support material categories such as wood, stone, marble, metal, and fabric.
- Validate texture file formats, dimensions, and image modes.
- Resize and convert texture images.
- Generate texture thumbnails.
- Cache and process texture assets.
- Apply base-color textures to meshes.
- Assign PBR materials with metallic and roughness factors.
- Integrate texture application with mesh processing and GLB export.

### AI Texture Generation

The project includes an integration with Hugging Face Inference API using FLUX.1-schnell.

AI inference requires a valid Hugging Face access token and an available inference provider. Hosted inference may be unavailable due to provider credits or billing restrictions. The procedural texture generator provides a local fallback.

## End-to-End Processing Pipeline

The `texture_engine.pipeline` module provides:

1. Input mesh validation.
2. Mesh inspection.
3. Mesh repair.
4. Optional mesh optimization.
5. UV validation.
6. Texture application and PBR material assignment.
7. Final UV validation.
8. GLB export and verification.

The pipeline supports both an in-memory mesh through `process_mesh()` and a mesh file through `process_asset()`.

## Performance Benchmarking

The benchmark module is available at:

`mesh_processing/benchmark.py`

Run it from the project root:

```powershell
python -m mesh_processing.benchmark
```

The benchmark measures execution time and peak Python memory allocation for six mesh-processing operations.

### Benchmark Configuration

| Parameter | Value |
|---|---:|
| Input mesh vertices | 642 |
| Input mesh faces | 1,280 |
| Texture resolution | 512 × 512 |
| Export format | GLB |
| Benchmark operations | 6 |

### Measured Results

| Operation | Execution time (seconds) | Peak Python memory (MB) |
|---|---:|---:|
| Mesh inspection | 0.013460 | 0.9579 |
| Mesh repair | 0.003628 | 0.6744 |
| Mesh optimization | 0.043761 | 1.8222 |
| UV generation | 0.120690 | 0.4577 |
| Texture application | 0.009675 | 0.3207 |
| GLB export | 0.025645 | 2.0820 |

- Total measured execution time: approximately 0.217 seconds.
- Exported GLB file size: approximately 93.34 KB.
- All six benchmark operations completed successfully.

**Measurement note:** Peak memory is measured using Python's `tracemalloc`. It represents Python-tracked memory allocations and does not include all native memory allocations made by external libraries.

The benchmark generates a JSON report at:

`benchmark_results/mesh_benchmark_report.json`

## Dependencies

| Library | Purpose |
|---|---|
| trimesh | 3D mesh loading and processing |
| numpy | Numerical and geometric operations |
| Pillow | Image and texture processing |
| scipy | Scientific and geometric operations |
| fast-simplification | Mesh decimation and optimization |
| pytest | Automated testing |

See the root `requirements.txt` for the complete dependency list.

## Development Environment

- Python 3.12
- Virtual environment: `.venv`
- Dependencies: root `requirements.txt`
- Run tests:

```powershell
python -m pytest -q
```

## Testing

The module includes tests for:

- Mesh loading, inspection, repair, and optimization.
- UV generation and validation.
- Texture validation and processing.
- Texture application and material assignment.
- GLB export, including UV and PBR material preservation.
- End-to-end mesh processing.

The latest full test run completed with **363 passing tests**.

## Current Limitations

- Hosted AI texture generation depends on Hugging Face provider availability and account credits.
- Procedural textures are used as a fallback when hosted inference is unavailable.
- PBR material assignment currently supports a base-color texture and scalar metallic and roughness factors; separate normal, metallic, and roughness texture maps are not yet implemented.
- Benchmark memory figures represent Python-tracked allocations rather than total process memory.

## Project Structure

- `mesh_processing/` — Mesh loading, inspection, repair, optimization, UV mapping, export, and benchmarks.
- `texture_engine/` — Texture validation, processing, caching, PBR material assignment, and pipeline integration.
- `ai_generation/` — AI texture generation and procedural fallback.
- `benchmark_results/` — Generated benchmark report and local benchmark artifacts.
- `docs/` — Technical documentation.
