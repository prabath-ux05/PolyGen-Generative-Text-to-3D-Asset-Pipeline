
"""Performance benchmarks for PolyGen mesh processing and texturing."""

import json
import time
import tracemalloc
from pathlib import Path

import trimesh
from PIL import Image

from mesh_processing.mesh_inspector import inspect_mesh
from mesh_processing.mesh_repair import repair_mesh
from mesh_processing.mesh_optimizer import optimize_mesh
from mesh_processing.uv_mapper import generate_uv
from mesh_processing.mesh_exporter import export_mesh
from texture_engine.texture_applier import apply_texture


def measure_operation(name, operation):
    """Measure execution time and peak Python memory allocation."""

    tracemalloc.start()
    start = time.perf_counter()

    try:
        result = operation()
        success = True
        error = None
    except Exception as exc:
        result = None
        success = False
        error = str(exc)

    elapsed = time.perf_counter() - start
    _, peak_memory = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    return {
        "operation": name,
        "success": success,
        "elapsed_seconds": round(elapsed, 6),
        "peak_python_memory_mb": round(
            peak_memory / (1024 * 1024), 4
        ),
        "error": error,
    }, result


def run_mesh_benchmarks(output_dir="benchmark_results"):
    """Benchmark the complete mesh processing workflow."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    mesh = trimesh.creation.icosphere(subdivisions=3)

    texture_path = output_dir / "benchmark_texture.png"
    Image.new("RGBA", (512, 512), (120, 80, 40, 255)).save(
        texture_path
    )

    results = []

    # 1. Mesh inspection
    report, _ = measure_operation(
        "mesh_inspection",
        lambda: inspect_mesh(mesh.copy()),
    )
    results.append(report)

    # 2. Mesh repair
    report, _ = measure_operation(
        "mesh_repair",
        lambda: repair_mesh(mesh.copy()),
    )
    results.append(report)

    # 3. Mesh optimization
    report, optimized_result = measure_operation(
        "mesh_optimization",
        lambda: optimize_mesh(
            mesh.copy(),
            reduction_percent=25,
        ),
    )
    results.append(report)

    # 4. UV generation
    report, uv_mesh = measure_operation(
        "uv_generation",
        lambda: generate_uv(mesh.copy(), strategy="planar"),
    )
    results.append(report)

    # 5. Texture application
    report, textured_mesh = measure_operation(
        "texture_application",
        lambda: apply_texture(
            uv_mesh if uv_mesh is not None else mesh.copy(),
            texture_path,
        ),
    )
    results.append(report)

    # 6. GLB export
    export_mesh_input = (
        textured_mesh[0]
        if textured_mesh is not None
        else mesh.copy()
    )

    report, _ = measure_operation(
        "glb_export",
        lambda: export_mesh(
            export_mesh_input,
            output_dir / "benchmark_model.glb",
        ),
    )
    results.append(report)

    summary = {
        "benchmark": "PolyGen Mesh Processing",
        "mesh_vertices": len(mesh.vertices),
        "mesh_faces": len(mesh.faces),
        "texture_resolution": "512x512",
        "results": results,
        "all_operations_successful": all(
            item["success"] for item in results
        ),
    }

    report_path = output_dir / "mesh_benchmark_report.json"

    report_path.write_text(
        json.dumps(summary, indent=4),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=4))
    print(f"\nBenchmark report saved to: {report_path.resolve()}")

    return summary


if __name__ == "__main__":
    run_mesh_benchmarks()
