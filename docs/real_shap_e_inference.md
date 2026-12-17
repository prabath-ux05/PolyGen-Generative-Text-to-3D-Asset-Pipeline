# PolyGen - Real Shap-E Inference

## Purpose

This document describes the real Shap-E inference procedure.

## Model workflow

1. Receive a text prompt.
2. Process the prompt using the existing prompt processor.
3. Load the Shap-E text model and transmitter.
4. Initialize the diffusion configuration.
5. Sample latent representations.
6. Decode the latent representation into a native mesh.
7. Convert the mesh into Trimesh.
8. Validate the generated mesh.
9. Export the mesh as GLB.
10. Check exported asset integrity.

## Running real inference

Activate the PolyGen Python environment.

Run:

```powershell
python scripts/run_real_shap_e.py
```

Use a custom prompt:

```powershell
python scripts/run_real_shap_e.py --prompt "A wooden chair"
```

Run repeated sequential generations:

```powershell
python scripts/run_real_shap_e.py --runs 2
```

## Configuration

The runner uses CPU execution.

Supported environment settings include:

- POLYGEN_SHAPE_E_DEVICE
- POLYGEN_SHAPE_E_BATCH_SIZE
- POLYGEN_SHAPE_E_GUIDANCE_SCALE
- POLYGEN_SHAPE_E_KARRAS_STEPS
- POLYGEN_SHAPE_E_PROGRESS
- POLYGEN_SHAPE_E_USE_KARRAS

## Generated files

Generated GLB files:

`artifacts/real_inference/generated/`

Generation metadata:

`artifacts/real_inference/metadata/`

Benchmark report:

`artifacts/benchmarks/real_shap_e_benchmark.json`

## Error handling

The runner checks whether inference failures are converted into
structured generation errors.

Model initialization, inference, mesh validation and export failures
are recorded in the diagnostic report.

## Performance measurements

The report records:

- Model initialization duration.
- Total generation duration.
- Pipeline performance metrics.
- Mesh vertex and face counts.
- Exported file size.
- Validation results.
- Execution environment.

## Limitations

CPU inference may be slow and may require substantial RAM.

Sequential generation tests do not prove concurrent inference safety.

A successful generation only demonstrates the tested prompt and
environment. It does not guarantee that every prompt produces
semantically correct geometry.
