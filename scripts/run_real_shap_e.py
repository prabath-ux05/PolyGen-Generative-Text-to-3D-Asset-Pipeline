"""Run genuine Shap-E inference through the existing PolyGen generator."""

import argparse
import json
import platform
import sys
import time
import traceback

from datetime import datetime, timezone
from pathlib import Path

# Make the project root available when this file is run directly.
ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_generation.config import GenerationConfig
from ai_generation.generator import TextTo3DGenerator
from ai_generation.shap_e_adapter import (
    ShapEInferenceAdapter,
    ShapEInferenceConfig,
)
from ai_generation.error_handler import ErrorCode, GenerationError


ROOT = Path(__file__).resolve().parents[1]

EVIDENCE_DIR = ROOT / "artifacts" / "real_inference"
BENCHMARK_DIR = ROOT / "artifacts" / "benchmarks"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=4, default=str),
        encoding="utf-8",
    )


def verify_inference_error_handling():
    """Verify that inference exceptions become structured errors."""

    class FailingAdapter:
        def generate_mesh(self, prompt):
            raise RuntimeError("Controlled inference failure test")

    config = GenerationConfig(
        output_dir=ROOT / "artifacts" / "error_test",
        metadata_dir=ROOT / "artifacts" / "error_test_metadata",
        device="cpu",
    )

    generator = TextTo3DGenerator(
        config=config,
        inference_adapter=FailingAdapter(),
    )

    try:
        generator.generate("A small wooden chair")
    except GenerationError as exc:
        if exc.code != ErrorCode.INFERENCE_FAILED:
            raise RuntimeError(
                "Inference failure was not classified correctly: "
                + exc.code.value
            ) from exc

        return {
            "passed": True,
            "error_code": exc.code.value,
            "stage": exc.stage,
            "message": str(exc),
        }

    raise RuntimeError("Expected inference failure was not raised")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--prompt",
        default="A simple wooden chair with four legs and a flat seat",
    )

    parser.add_argument(
        "--runs",
        type=int,
        default=1,
    )

    args = parser.parse_args()

    if args.runs < 1 or args.runs > 3:
        raise ValueError("Runs must be between 1 and 3.")

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    BENCHMARK_DIR.mkdir(parents=True, exist_ok=True)

    report = {
        "project": "PolyGen Text-to-3D Generation Engine",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "prompt": args.prompt,
        "requested_runs": args.runs,
        "python_version": sys.version,
        "platform": platform.platform(),
        "device": "cpu",
        "runs": [],
    }

    report_path = BENCHMARK_DIR / "real_shap_e_benchmark.json"

    try:
        print("\n========== ENVIRONMENT ==========")

        import torch
        import shap_e
        import trimesh
        import numpy

        report["environment"] = {
            "torch": torch.__version__,
            "shap_e": "installed",
            "trimesh": trimesh.__version__,
            "numpy": numpy.__version__,
            "cuda_available": torch.cuda.is_available(),
            "device": "cpu",
        }

        print("PyTorch:", torch.__version__)
        print("Shap-E: installed")
        print("CUDA:", torch.cuda.is_available())
        print("Device: CPU")

        print("\n========== ERROR HANDLING TEST ==========")

        report["error_handling_test"] = (
            verify_inference_error_handling()
        )

        print("Inference error handling: PASSED")

        print("\n========== MODEL INITIALIZATION ==========")

        inference_config = ShapEInferenceConfig.from_env()

        adapter = ShapEInferenceAdapter(
            config=inference_config,
        )

        loading_start = time.perf_counter()

        # This loads the actual model checkpoints.
        adapter.load_components()

        loading_seconds = time.perf_counter() - loading_start

        report["model_initialization"] = {
            "success": adapter.is_loaded,
            "loading_seconds": loading_seconds,
            "settings": inference_config.to_dict(),
        }

        print("Model loaded successfully.")
        print("Loading time:", round(loading_seconds, 2), "seconds")

        print("\n========== REAL GENERATION ==========")

        generation_config = GenerationConfig(
            output_dir=EVIDENCE_DIR / "generated",
            metadata_dir=EVIDENCE_DIR / "metadata",
            default_format="glb",
            device="cpu",
        )

        generator = TextTo3DGenerator(
            config=generation_config,
            inference_adapter=adapter,
        )

        for index in range(1, args.runs + 1):
            print(f"\nGeneration {index}/{args.runs}")

            start = time.perf_counter()

            result = generator.generate(
                args.prompt,
                file_format="glb",
                filename=f"real_shap_e_generation_{index}",
            )

            wall_seconds = time.perf_counter() - start

            if not result.output_path.exists():
                raise RuntimeError("Generated GLB file does not exist.")

            if not result.validation.valid:
                raise RuntimeError("Generated mesh failed validation.")

            if not result.export_integrity.valid:
                raise RuntimeError("Generated asset failed integrity check.")

            run_report = {
                "run": index,
                "prompt": args.prompt,
                "output_path": str(result.output_path),
                "file_size_bytes": result.output_path.stat().st_size,
                "wall_time_seconds": wall_seconds,
                "pipeline_performance": result.performance.to_dict(),
                "mesh_validation": result.validation.to_dict(),
                "export_integrity": result.export_integrity.to_dict(),
                "metadata": result.metadata.to_dict(),
            }

            report["runs"].append(run_report)

            print("Generated:", result.output_path)
            print("Vertices:", result.validation.vertex_count)
            print("Faces:", result.validation.face_count)
            print("Generation time:", round(wall_seconds, 2), "seconds")
            print("Mesh validation: PASSED")
            print("Export integrity: PASSED")

        report["success"] = True
        report["average_generation_seconds"] = (
            sum(item["wall_time_seconds"] for item in report["runs"])
            / len(report["runs"])
        )

        report["limitations"] = [
            "Measurements were collected on CPU.",
            "Python memory measurements do not represent total process RAM.",
            "Only the recorded prompts and runs were tested.",
            "Sequential runs do not prove concurrent request safety.",
        ]

        print("\n========== UNLOAD MODEL ==========")

        adapter.unload()

        report["model_unloaded"] = not adapter.is_loaded

    except Exception as exc:
        report["success"] = False
        report["error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }

        write_json(report_path, report)

        print("\nREAL INFERENCE FAILED")
        print(type(exc).__name__ + ":", exc)
        print("Diagnostic report:", report_path)

        raise

    finally:
        if "adapter" in locals():
            adapter.unload()

    write_json(report_path, report)

    print("\n========== FINAL RESULT ==========")
    print("Success:", report["success"])
    print("Benchmark:", report_path)
    print("Average generation time:",
          round(report["average_generation_seconds"], 2), "seconds")


if __name__ == "__main__":
    main()

