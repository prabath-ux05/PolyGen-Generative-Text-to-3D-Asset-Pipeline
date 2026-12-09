# Shap-E Inference Adapter

## Purpose

The Shap-E inference adapter connects the PolyGen text-to-3D engine
to the official OpenAI Shap-E inference workflow.

## Inference flow

1. Load the transmitter model.
2. Load the text300M model.
3. Load the diffusion configuration.
4. Create the diffusion process.
5. Pass the user's text prompt to sample_latents.
6. Decode the first latent into a Shap-E mesh.
7. Convert the mesh into a Trimesh object.

## Usage

```python
from ai_generation.shap_e_adapter import (
    ShapEInferenceAdapter,
    ShapEInferenceConfig,
)

config = ShapEInferenceConfig(
    device="cpu",
    batch_size=1,
    karras_steps=16,
)

adapter = ShapEInferenceAdapter(config=config)
mesh = adapter.generate_mesh("A small wooden chair")

print(mesh.vertices.shape)
print(mesh.faces.shape)
```

## Dependencies

The adapter requires the official OpenAI Shap-E repository,
PyTorch, NumPy, and Trimesh.

Follow the installation instructions in:
https://github.com/openai/shap-e

The adapter imports Shap-E lazily. Importing this module does not
download model weights. Model loading happens only when inference
is requested.

## Hardware note

The default configuration uses one sample and 16 Karras steps.
CPU inference can be slow and memory-intensive. CUDA half precision
is enabled only when a CUDA device is selected.

## Testing

The adapter tests use mocked model components. They verify loading,
caching, prompt handling, latent sampling, decoding, and unloading.

Passing these tests does not prove that real Shap-E inference works.
A separate test with the installed package and model weights is required.
