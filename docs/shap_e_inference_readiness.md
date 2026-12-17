# Shap-E Inference Readiness Assessment

## Purpose

This assessment checks the existing Python environment and project
structure before connecting real Shap-E inference to the generation engine.

## Checks performed

- Python interpreter and platform information
- PyTorch installation and version
- CUDA availability
- Shap-E package availability
- Trimesh, NumPy, SciPy, and TorchVision availability
- Existing model loader and generation files
- Relevant dependencies in requirements.txt

## Run the assessment

Activate the project environment and execute:

```powershell
python -m ai_generation.model_readiness
```

The diagnostic report is saved to:

`artifacts/diagnostics/shap_e_readiness.json`

## Important limitations

Finding an installed package does not prove that model weights are
available or that real inference works.

The actual model-loading and inference interface must be verified
before connecting the adapter to TextTo3DGenerator.

No model weights are downloaded by this assessment.

## Automated tests

Run:

```powershell
python -m pytest tests/test_model_readiness.py -q
```
