# Real Neural Inference & GLB Asset Pipeline Validation

## 1. Overview

This document records the empirical validation of the **Shap-E neural inference adapter**, real GPU-accelerated text-to-3D mesh generation, and subsequent modular post-processing (UV mapping, PBR material assignment, and binary glTF/GLB export) within the PolyGen asset pipeline.

---

## 2. Validated Isolated Compute Environment

To resolve dependency constraints (such as PyTorch CUDA wheel availability and NumPy 2.x C-ABI incompatibilities on newer Python releases), genuine Shap-E neural inference was isolated and validated in a dedicated Python 3.10 environment:

- **OS / Platform**: Windows 11 (AMD64)
- **Isolated Environment**: Python 3.10.11 Virtual Environment (`polygen-shape-py310`)
- **PyTorch Stack**: `torch==2.5.1+cu121`, `torchvision==0.20.1+cu121`
- **NumPy**: `numpy==1.26.4`
- **Neural Modules**: Official OpenAI `shap-e` and `clip` (ViT-L/14)
- **Checkpoints**: SHA256-verified offline local cache:
  - `transmitter.pt` (1,776,048,343 bytes)
  - `text_cond.pt` (1,262,868,003 bytes)
  - `ViT-L-14.pt` (932,768,134 bytes)
  - Configuration YAML files (`diffusion_config.yaml`, `text_cond_config.yaml`, `transmitter_config.yaml`)

---

## 3. Real Neural Inference Evidence (Phase 5)

Actual prompt-conditioned 3D generative inference was executed on the local hardware stack:

- **Target Prompt**: `"A small smooth geometric stone sculpture."`
- **Compute Hardware**: NVIDIA GeForce RTX 2050 Laptop GPU (4,096 MiB physical VRAM)
- **Diffusion Configuration**:
  - Sampler: Karras second-order predictor-corrector scheduler (`use_karras=True`)
  - Steps: 64 steps (256 internal model forward evaluations)
  - Guidance Scale (CFG): 15.0
  - Batch Size: 1
  - Mixed Precision: `torch.autocast(device_type="cuda", enabled=True)` (activations in FP16, model weights in FP32)
- **Stage Latencies**:
  - Model Loading: 18.41 s
  - Latent Sampling: 1,229.28 s (~20.49 min)
  - Mesh Decoding: 43.68 s
  - Total End-to-End Latency: 1,292.82 s (~21.55 min)
- **Resulting Mesh Geometry**:
  - Vertices: 180,062
  - Faces: 360,124
  - Coordinates: All finite (`np.isfinite().all() == True`)
  - Topology: Manifold and watertight (`is_watertight == True`)
  - Extents (X, Y, Z): `[1.9830, 1.9836, 1.7117]` units
  - Vertex Colors: RGB stone-gray tones (`[0.24, 0.25, 0.25]`)

---

## 4. Hardware Behavior & Performance Limitations

1. **4 GB VRAM Budget & Memory Paging**:
   The physical 4 GB VRAM of the mobile RTX 2050 is fully saturated by the combined transmitter and 300M diffusion weights. Under Windows WDDM, PyTorch dynamically pages working sets to system RAM. While preventing CUDA `OutOfMemoryError`, memory paging over PCIe expands diffusion duration to ~20 minutes for 64 steps.
2. **Inference Concurrency**:
   Neural inference is strictly serialized via `GenerationPipelineOrchestrator._inference_lock`. Only a single generation may access GPU compute at any given time.
3. **Precision Architecture**:
   Enabling `use_fp16=True` invokes PyTorch autocast context for activations and attention tensors. Model weights remain loaded in FP32 format.

---

## 5. Real Mesh Post-Processing & GLB Integration (Phase 6)

The real mesh generated in Phase 5 was passed through PolyGen's post-processing stages to validate production asset delivery:

```
[Real Raw Mesh] (180,062 vertices, 360,124 faces)
       │
       ▼
[MeshValidator] ─── Verified watertightness, non-empty geometry, finite bounds
       │
       ▼
[inspect_mesh] ──── Surface area: 32.36, Volume: 1.14, 6 degenerate faces (< 0.002%)
       │
       ▼
[generate_uv] ───── Normalized planar UV coordinates (180,062 x 2 in [0, 1])
       │
       ▼
[build_pbr_material] ─ Attached PBR material (base_color=(210,195,175), metallic=0.2, roughness=0.6)
       │
       ▼
[MeshExporter] ──── Exported standard binary glTF (7,923,920 bytes / 7.56 MB)
       │
       ▼
[Asset Route] ───── Streamed via GET /api/v1/generations/{job_id}/asset (model/gltf-binary)
```

### Critical Architectural Distinctions
- **PBR Material Properties vs. Texture Synthesis**:
  The material builder applies physically-based rendering material parameters (`baseColorFactor`, `metallicFactor`, `roughnessFactor`). It does **not** generate synthetic or diffusion-based 2D texture bitmaps, which are reserved for dedicated texture synthesis modules.
- **Testing Strategy**:
  Automated CI and regression test suites utilize lightweight, mockable geometries (or synthetic procedural primitives) to ensure rapid execution without requiring local GPU weights or downloads. Real inference validation was confirmed empirically and is documented herein.
- **Asset Cleanliness**:
  All generated test OBJ/PLY/GLB artifacts, model weights, and cache directories remain strictly external to git version control.
