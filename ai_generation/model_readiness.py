"""Inspect whether the current environment is ready for Shap-E inference."""

import importlib.util
import json
import platform
import sys
from pathlib import Path


REQUIRED_MODULES = [
    "torch",
    "torchvision",
    "trimesh",
    "numpy",
    "scipy",
    "shap_e",
]

IMPORTANT_FILES = [
    "ai_generation/model_manager.py",
    "ai_generation/models/model_loader.py",
    "ai_generation/generator.py",
    "ai_generation/config.py",
    "requirements.txt",
]


def module_available(module_name):
    """Return whether a Python module can be located."""
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def inspect_modules():
    """Check availability of important Python packages."""
    return {
        name: module_available(name)
        for name in REQUIRED_MODULES
    }


def inspect_torch():
    """Collect PyTorch and hardware information."""
    result = {
        "installed": False,
        "version": None,
        "cuda_available": False,
        "device": "cpu",
        "cuda_version": None,
        "error": None,
    }

    try:
        import torch

        result["installed"] = True
        result["version"] = torch.__version__
        result["cuda_available"] = torch.cuda.is_available()
        result["cuda_version"] = torch.version.cuda

        if result["cuda_available"]:
            result["device"] = "cuda"
            result["gpu_name"] = torch.cuda.get_device_name(0)

    except Exception as exc:
        result["error"] = str(exc)

    return result


def inspect_project_files(root):
    """Check whether expected generation files exist."""
    return {
        relative: (root / relative).is_file()
        for relative in IMPORTANT_FILES
    }


def inspect_requirements(root):
    """Read relevant dependencies without modifying them."""
    requirements_file = root / "requirements.txt"

    if not requirements_file.exists():
        return []

    relevant = []

    for line in requirements_file.read_text(
        encoding="utf-8"
    ).splitlines():
        cleaned = line.strip()

        if not cleaned or cleaned.startswith("#"):
            continue

        lowered = cleaned.lower()

        if any(
            package in lowered
            for package in (
                "torch",
                "torchvision",
                "trimesh",
                "numpy",
                "scipy",
                "shap-e",
                "shap_e",
            )
        ):
            relevant.append(cleaned)

    return relevant


def inspect_model_loader(root):
    """Read the existing model loader for manual review."""
    loader = root / "ai_generation/models/model_loader.py"

    if not loader.exists():
        return {
            "exists": False,
            "lines": 0,
            "mentions_shap_e": False,
        }

    source = loader.read_text(encoding="utf-8")

    return {
        "exists": True,
        "lines": len(source.splitlines()),
        "mentions_shap_e": "shap_e" in source.lower(),
        "mentions_download": (
            "download" in source.lower()
            or "from_pretrained" in source.lower()
        ),
    }


def collect_readiness(root=None):
    """Create a complete environment readiness report."""
    root = Path(root or Path.cwd()).resolve()

    modules = inspect_modules()
    torch_info = inspect_torch()
    files = inspect_project_files(root)

    missing_modules = [
        name for name, available in modules.items()
        if not available
    ]

    missing_files = [
        name for name, available in files.items()
        if not available
    ]

    return {
        "python": {
            "version": sys.version,
            "executable": sys.executable,
            "platform": platform.platform(),
        },
        "project_root": str(root),
        "modules": modules,
        "missing_modules": missing_modules,
        "torch": torch_info,
        "project_files": files,
        "missing_files": missing_files,
        "requirements": inspect_requirements(root),
        "model_loader": inspect_model_loader(root),
        "real_inference_ready": (
            not missing_modules
            and not missing_files
            and torch_info["installed"]
        ),
        "note": (
            "Package availability does not prove that model weights "
            "or real inference are working. Run a separate inference test."
        ),
    }


def main():
    """Print and save the readiness report."""
    report = collect_readiness()

    output = Path("artifacts/diagnostics")
    output.mkdir(parents=True, exist_ok=True)

    report_path = output / "shap_e_readiness.json"
    report_path.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8",
    )

    print("\n========== PYTHON ENVIRONMENT ==========")
    print("Version:", report["python"]["version"].split()[0])
    print("Platform:", report["python"]["platform"])

    print("\n========== MODULE AVAILABILITY ==========")
    for name, available in report["modules"].items():
        status = "AVAILABLE" if available else "MISSING"
        print(f"{name}: {status}")

    print("\n========== PYTORCH ==========")
    print(json.dumps(report["torch"], indent=4))

    print("\n========== PROJECT FILES ==========")
    for name, available in report["project_files"].items():
        status = "FOUND" if available else "MISSING"
        print(f"{name}: {status}")

    print("\n========== MODEL LOADER ==========")
    print(json.dumps(report["model_loader"], indent=4))

    print("\n========== RESULT ==========")
    print("Missing modules:", report["missing_modules"])
    print("Missing files:", report["missing_files"])
    print("Readiness:", report["real_inference_ready"])
    print("Report saved:", report_path)

    print("\nNOTE:", report["note"])


if __name__ == "__main__":
    main()
