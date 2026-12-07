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

---

## 6. Neural Adapter Configuration & Execution Boundary Hardening (Phase B)

### Environment Boundary & Supported Execution Setup
- **Server / Test Environment**: Python 3.13.1 hosts the FastAPI web server, synthetic adapter, and the 350+ automated unit/integration test suite.
- **Neural CUDA Environment**: Python 3.10.11 Virtual Environment (`%USERPROFILE%\.virtualenvs\polygen-shape-py310`) hosts PyTorch CUDA 12.1, OpenAI `shap-e`, and `clip`.
- **Supported Operational Deployment**: When deploying PolyGen with neural generation enabled (`POLYGEN_PIPELINE_ADAPTER=neural`), the server application runs within the Python environment where `shap-e` and PyTorch CUDA are installed (e.g. the Python 3.10.11 venv). Cross-environment IPC and subprocess bridges are deliberately avoided to prevent IPC serialization overhead, protocol brittleness, and duplicate process memory overhead on 4 GB VRAM machines.

### Configuration Environment Variables

| Variable | Default | Purpose / Allowed Values |
| :--- | :--- | :--- |
| `POLYGEN_PIPELINE_ADAPTER` | `none` | Active pipeline adapter: `none` (HTTP 503), `synthetic`, `neural`. |
| `SHAP_E_CACHE_DIR` | `~/.cache/shap_e` | Directory holding downloaded/validated checkpoints (`transmitter.pt`, `text_cond.pt`, `ViT-L-14.pt`, YAML configs). |
| `POLYGEN_SHAP_E_DEVICE` | Auto-detected (`cuda` if available, else `cpu`) | Compute device: `cpu`, `cuda`, or `cuda:X`. |
| `POLYGEN_SHAP_E_STEPS` | `64` | Karras diffusion sampling steps (positive integer; ~21.55 min on RTX 2050 4GB). E.g. `16` or `32` for faster testing. |
| `POLYGEN_SHAP_E_GUIDANCE_SCALE` | `15.0` | Classifier-free guidance scale (float >= 0.0). |
| `POLYGEN_SHAP_E_AUTO_UNLOAD` | `false` | When `true`, automatically unloads model weights and clears GPU VRAM cache after each generation. |

### Hardware Performance & Latency Considerations
- **RTX 2050 (4 GB VRAM) Empirical Latency**: As verified empirically in Section 3, executing 64 Karras steps on the mobile RTX 2050 requires approximately **21.55 minutes** (1,292.82 seconds total end-to-end latency: 18.41s model loading, 1,229.28s latent sampling over 256 internal forward evaluations, 43.68s mesh decoding). This duration is governed by PCIe memory paging under Windows WDDM when physical VRAM (4,096 MiB) is fully saturated.
- **Asynchronous Polling**: Due to multi-minute generation latencies on mobile GPUs, neural jobs are executed asynchronously via `GenerationJobService` and polled via the generation status API.
- **Accelerated Testing**: For local development or rapid testing, set `POLYGEN_SHAP_E_STEPS=16` or `32` to proportionally reduce diffusion duration.

### Configuration Examples (PowerShell)

```powershell
# Run with neural mode on GPU with custom steps and auto-unload enabled:
$env:POLYGEN_PIPELINE_ADAPTER = "neural"
$env:POLYGEN_SHAP_E_DEVICE = "cuda"
$env:POLYGEN_SHAP_E_STEPS = "32"
$env:POLYGEN_SHAP_E_GUIDANCE_SCALE = "12.0"
$env:POLYGEN_SHAP_E_AUTO_UNLOAD = "true"
$env:SHAP_E_CACHE_DIR = "$HOME\.cache\shap_e"

uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
