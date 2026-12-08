from pathlib import Path

from ai_generation.model_readiness import (
    inspect_project_files,
    inspect_requirements,
    inspect_model_loader,
    collect_readiness,
)


def test_project_file_inspection(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "torch\n", encoding="utf-8"
    )

    result = inspect_project_files(tmp_path)

    assert result["requirements.txt"] is True
    assert result["ai_generation/generator.py"] is False


def test_requirement_filtering(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "torch>=2.0\n"
        "numpy\n"
        "fastapi\n"
        "# comment\n",
        encoding="utf-8",
    )

    result = inspect_requirements(tmp_path)

    assert "torch>=2.0" in result
    assert "numpy" in result
    assert "fastapi" not in result


def test_missing_requirements_file(tmp_path):
    assert inspect_requirements(tmp_path) == []


def test_model_loader_inspection(tmp_path):
    loader = tmp_path / "ai_generation/models"
    loader.mkdir(parents=True)

    (loader / "model_loader.py").write_text(
        "import shap_e\n"
        "model = load_model()\n",
        encoding="utf-8",
    )

    result = inspect_model_loader(tmp_path)

    assert result["exists"] is True
    assert result["mentions_shap_e"] is True
    assert result["lines"] == 2


def test_missing_model_loader(tmp_path):
    result = inspect_model_loader(tmp_path)

    assert result["exists"] is False


def test_readiness_report_structure(tmp_path):
    report = collect_readiness(tmp_path)

    assert "python" in report
    assert "modules" in report
    assert "torch" in report
    assert "project_files" in report
    assert "real_inference_ready" in report
    assert isinstance(report["missing_modules"], list)
