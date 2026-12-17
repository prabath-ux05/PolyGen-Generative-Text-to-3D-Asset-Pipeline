# Neural Runtime Hardware Readiness & Diagnostic Guide

This guide explains how to run PolyGen's portable Windows readiness diagnostic (`scripts/check_neural_runtime_readiness.ps1`) to evaluate whether a teammate's machine is suitable for real Shap-E text-to-3D neural inference.

**No dependencies need to be installed and no model checkpoints need to be downloaded just to run this diagnostic.** The script is strictly read-only: it never installs software, modifies environment variables, downloads weights, or starts inference.

---

## 1. How to Run the Diagnostic

From the repository root in Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\check_neural_runtime_readiness.ps1
```

Optional parameters:

```powershell
# Inspect a specific Python interpreter and/or custom cache directory
powershell -ExecutionPolicy Bypass -File .\scripts\check_neural_runtime_readiness.ps1 `
    -PythonPath "$env:USERPROFILE\.virtualenvs\polygen-shape-py310\Scripts\python.exe" `
    -CacheDir "$env:USERPROFILE\.cache\shap_e"
```

If `nvidia-smi`, Python, or checkpoint files are missing on a machine, the script reports `[NOT INSTALLED]` or `[BLOCKED]` cleanly without crashing.

---

## 2. Classification & Measurement Reference

Every diagnostic section outputs exact observed measurements alongside one of three classifications:

- **`PASS`**: The check succeeded against the diagnostic threshold.
- **`BLOCKED`**: An important requirement for running live neural inference is not satisfied.
- **`NOT INSTALLED`**: An optional utility or software stack (e.g., `nvidia-smi` or neural packages in a secondary Python environment) is unavailable.

> **Important**: Static hardware and package detection (`PASS` on RAM and GPU) does **not** prove a machine is fully inference-ready. Actual stability, driver paging, and generation latency still require controlled empirical verification on the target machine.

### Measurements Explained

| Check | What Is Measured | Why It Matters |
| :--- | :--- | :--- |
| **1. Windows OS & Architecture** | OS name, version, build number, and CPU/OS architecture (`64-bit` / `AMD64`). | PyTorch CUDA Windows wheels require 64-bit Windows (`AMD64`). |
| **2. System Physical Memory (RAM)** | Total, used, and free physical RAM (in GB). | Model loading and Windows WDDM GPU-to-RAM paging require substantial RAM headroom. Free physical RAM `< 4.00 GB` is classified `BLOCKED` before inference. |
| **3. GPU & VRAM (`nvidia-smi`)** | GPU name, NVIDIA driver version, and total / used / free VRAM (MiB & GB). | Identifies whether an NVIDIA CUDA GPU is available and how much VRAM is already consumed by desktop/browser processes. |
| **4. Free Disk Space** | Available and total storage on both the project drive and the Shap-E cache drive. | Shap-E + CLIP checkpoints require ~3.7 GB on disk, plus space for exported `.glb` assets and Windows pagefile overhead (`< 10 GB` free is flagged `BLOCKED`). |
| **5. Python Installations & Packages** | Discovered Python interpreters, `torch`, `torchvision`, `numpy`, `torch.cuda.is_available()`, `shap_e`, `clip`, `trimesh`, `fastapi`, `uvicorn`, and `pydantic`. | Verifies whether a Python environment exists with CUDA-enabled PyTorch and all integrated backend + pipeline modules. |
| **6. Shap-E Cache & Configuration** | Resolved cache path (`-CacheDir` -> `SHAP_E_CACHE_DIR` -> `~/.cache/shap_e`), active `POLYGEN_*` env vars, and presence/readability of `transmitter.pt`, `text_cond.pt`, `ViT-L-14.pt`, and the 3 YAML config files. | Confirms weights can load offline without unexpected downloads during API execution. |

---

## 3. Recommended Hardware Planning Targets

Use the following **planning targets** when evaluating teammate hardware for local neural Shap-E inference:

- **System RAM**: **16 GB or more** (with at least **4 GB+ free physical RAM** available before starting a generation).
- **GPU**: **NVIDIA CUDA-capable GPU, preferably 6–8 GB or more VRAM**.
- **Disk Space**: **Sufficient free disk space** (at least **10 GB+ free** on both project and cache drives for ~3.7 GB checkpoints, pagefile headroom, and generated `.glb` assets).
- **OS**: 64-bit Windows 10/11 with up-to-date NVIDIA GPU drivers supporting CUDA.

> **Planning Targets Disclaimer**: These values are **planning targets, not guaranteed minimum requirements**. For example, empirical testing on an NVIDIA GeForce RTX 2050 Laptop GPU (4 GB VRAM, 15.67 GB RAM) completed real Shap-E generation, but VRAM saturation caused Windows WDDM PCIe paging that extended 64-step generation to ~21.55 minutes. Conversely, driver versions, thermal limits, or background memory pressure can still block inference even on higher-spec machines.

---

## 4. Verified Reference Python 3.10.11 Stack

The repository's verified neural runtime environment uses an isolated Python 3.10.11 virtual environment (`%USERPROFILE%\.virtualenvs\polygen-shape-py310\Scripts\python.exe`) with the following **protected** AI/CUDA packages:

- `torch==2.5.1+cu121`
- `torchvision==0.20.1+cu121`
- `numpy==1.26.4`
- `shap-e==0.0.0` (OpenAI `shap-e` git commit `50131012ee11c9d2617f3886c10f000d3c7a3b43`)
- `clip==1.0` (OpenAI `CLIP` git commit `d05afc436d78f1c48dc0dbf8e5980a9d471f35f6`)

Integrated backend & pipeline runtime dependencies verified alongside this stack (passing `373/373` automated tests in Python 3.10.11):

- `trimesh==5.2.1`
- `fastapi==0.162.5`, `uvicorn==0.54.0`, `pydantic==2.14.4`
- `httpx==0.28.1`, `pytest==9.2.0`

> **Warning**: Do **not** run `pip install -r requirements.txt` directly inside an existing CUDA PyTorch environment, as `requirements.txt` pins different `torch`/`torchvision` versions that will overwrite the verified `cu121` build.

---

## 5. What Teammates Must Share When Reporting Readiness

When sharing diagnostic results with the team to coordinate hardware verification or deployment, include the full diagnostic output covering:

1. **OS & Architecture** (Windows version, build, architecture)
2. **System RAM** (total GB and free GB during typical idle state)
3. **NVIDIA GPU Details** (GPU model, driver version, total/used/free VRAM from `nvidia-smi`)
4. **Disk Space** (free GB on the project drive and model cache drive)
5. **Python Environments** (discovered Python versions, `torch` + CUDA status, `numpy`, `shap_e`, `clip`, and backend/mesh packages)
6. **Cache Status** (whether `~/.cache/shap_e` / `SHAP_E_CACHE_DIR` already contains all 6 readable files)
7. **Summary Counts** (`PASS`, `BLOCKED`, `NOT INSTALLED`)
