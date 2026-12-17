# Neural Runtime Machine Comparison & Candidate Selection Template

This document provides a structured comparison template and cautious candidate-selection rubric for evaluating teammate machines for **PolyGen**'s integrated FastAPI + Shap-E neural inference verification.

> **Important Notice**: Static hardware and environment checks (`scripts/check_neural_runtime_readiness.ps1`) identify obvious blockers and rank candidate machines, but **do not guarantee successful neural inference**. Any selected candidate still requires controlled empirical validation on the target machine.

---

## 1. Classification Definitions

Assign exactly one assessment status per machine based strictly on verified diagnostic output:

| Status | Meaning | Criteria |
| :--- | :--- | :--- |
| **`READY FOR FURTHER VALIDATION`** | Candidate meets baseline hardware and environment checks for controlled empirical testing. | Free RAM `>= 4.00 GB` (preferably `16 GB+` total), NVIDIA CUDA GPU detected (`nvidia-smi` present, `>= 6–8 GB` VRAM preferred), disk `>= 10 GB` free on project and cache drives, and compatible Python/CUDA/cache setup (or clear path to configure it). |
| **`BLOCKED`** | One or more critical requirements are unmet; do not schedule live neural inference until resolved. | Free RAM `< 4.00 GB`, no NVIDIA CUDA GPU / CPU-only PyTorch (`CUDA=False`), disk `< 10 GB` free, missing/corrupted checkpoint cache for offline runs, or missing required pipeline packages (`trimesh`, `fastapi`, etc.). |
| **`NOT TESTED`** | Diagnostic output has not been submitted or required fields are incomplete. | Missing diagnostic run or unpopulated/unverified hardware and runtime fields. |

---

## 2. Machine Comparison Matrix

Populate rows **only** from observed output of `scripts/check_neural_runtime_readiness.ps1`. Leave unknown values as `<TBD>` — never guess or extrapolate hardware metrics.

| Machine Identifier | OS / Arch | Total RAM (GB) | Free RAM (GB) | GPU Model | Total / Free VRAM (MiB) | Free Disk (Project / Cache GB) | Python Version | PyTorch Version | CUDA Available | Shap-E / CLIP / Trimesh | Cache Status | Assessment Status | Notes / Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `<Teammate-1>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `NOT TESTED` | `<TBD>` |
| `<Teammate-2>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `NOT TESTED` | `<TBD>` |
| `<Teammate-3>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `<TBD>` | `NOT TESTED` | `<TBD>` |

---

## 3. Individual Machine Submission Card (Copy & Fill Per Machine)

```markdown
### Machine: <Non-sensitive identifier, e.g. TeammateA-Win11-Desktop>
- **Assessment Status**: `NOT TESTED` | `BLOCKED` | `READY FOR FURTHER VALIDATION`
- **Power / Usage Context**: `<Desktop AC / Laptop Plugged-In / Battery; background apps closed?>`
- **OS & Architecture**: `<Caption, Version, Build, Architecture>`
- **Memory**: Total `<X.XX>` GB | Used `<X.XX>` GB | Free `<X.XX>` GB
- **GPU (nvidia-smi)**: Model `<Name>` | Driver `<Version>` | Total `<X>` MiB | Used `<X>` MiB | Free `<X>` MiB
- **Disk Space**: Project Drive `<X:>` Free `<X.XX>` GB | Cache Drive `<X:>` Free `<X.XX>` GB
- **Python Environment**: `<Executable path or venv name>` (`Python <X.Y.Z>`)
- **AI & Pipeline Packages**: `torch=<ver>`, `torchvision=<ver>`, `numpy=<ver>`, `CUDA=<True/False>`, `shap_e=<OK/MISSING>`, `clip=<OK/MISSING>`, `trimesh=<ver/MISSING>`, `fastapi=<ver/MISSING>`, `uvicorn=<ver/MISSING>`, `pydantic=<ver/MISSING>`
- **Checkpoint Cache**: Path `<Resolved dir>` | Status `<All 6 files OK / Missing [...]>`
- **Diagnostic Summary Counts**: `PASS: <N> | BLOCKED: <N> | NOT INSTALLED: <N>`
- **Blockers / Notes**: `<Any BLOCKED or NOT INSTALLED details>`
```

---

## 4. Cautious Candidate-Selection Method

Evaluate submitted machines strictly in the priority order below. Do not advance a machine past a `BLOCKED` gate.

### Tier 1 — Available Physical RAM (Highest Priority)
1. **Hard Gate**: Exclude (`BLOCKED`) any machine with `< 4.00 GB` free physical RAM during idle state. Shap-E model loading and Windows WDDM PCIe paging will thrash or trigger memory errors below this threshold.
2. **Ranking Preference**: Prefer machines with `16 GB+` (or `32 GB+`) total RAM and the highest free physical RAM (`>= 8.00 GB` free strongly preferred).

### Tier 2 — GPU Model & Available VRAM (Second Priority)
1. **Hard Gate**: Require an NVIDIA CUDA-capable GPU detected by `nvidia-smi` (CPU-only machines are `BLOCKED` for GPU inference validation).
2. **Ranking Preference**:
   - Prefer GPUs with `>= 6–8 GB` (or more) **free** VRAM at idle so `transmitter` and `text300M` fit natively in VRAM without Windows WDDM system-RAM paging.
   - Lower-VRAM GPUs (e.g., `4 GB` laptops) may still run functionally but are ranked lower due to heavy PCIe paging (~21.55 min empirical latency observed on RTX 2050 4 GB for 64 steps).
   - Compare **free VRAM** as well as total VRAM (desktop compositors/browsers commonly consume `300–900 MiB`).

### Tier 3 — Runtime & Dependency Compatibility (Third Priority)
1. Prefer machines that already have an isolated `Python 3.10.11` environment matching the verified stack (`torch==2.5.1+cu121`, `torchvision==0.20.1+cu121`, `numpy==1.26.4`, `shap-e`, `clip`, `trimesh==5.2.1`, `fastapi`, `uvicorn`, `pydantic`) and `torch.cuda.is_available() == True`.
2. Machines without an existing environment rank below pre-configured machines, provided they can safely create an isolated Python 3.10 environment without affecting other coursework/projects.
3. Machines using Conda or non-standard virtualenv paths must re-run the diagnostic with `-PythonPath "<path>\python.exe"` so package versions are verified rather than assumed.

### Tier 4 — Disk Space & Checkpoint-Cache Availability (Fourth Priority)
1. **Hard Gate**: Require `>= 10.0 GB` free disk space on both the project drive and cache drive (`BLOCKED` otherwise).
2. **Ranking Preference**: Prefer machines with `20 GB+` free disk space and all 6 verified cache files (`transmitter.pt`, `text_cond.pt`, `ViT-L-14.pt`, and the 3 `.yaml` configs) already present and readable in `~/.cache/shap_e` or `SHAP_E_CACHE_DIR`.

### Selection Outcome Rule
- The highest-ranked **`READY FOR FURTHER VALIDATION`** machine is selected **only** for a controlled single-run integration verification (`POLYGEN_PIPELINE_ADAPTER=neural`, `POLYGEN_SHAP_E_STEPS=16`, `POLYGEN_SHAP_E_AUTO_UNLOAD=true`, local `127.0.0.1` binding).
- Passing candidate selection does **not** certify stability, latency, or multi-job concurrency until the controlled run succeeds end-to-end (`POST /api/v1/generations` -> GLB export -> asset retrieval).

---

## 5. Information Needed From Teammates

Ask each teammate to complete the following read-only check without installing packages or downloading weights:

1. Run from the repo root:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\check_neural_runtime_readiness.ps1
   ```
2. If their Python environment lives in Conda or a custom folder not auto-detected, re-run with `-PythonPath`:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\scripts\check_neural_runtime_readiness.ps1 -PythonPath "<path-to-python.exe>"
   ```
3. Share:
   - Full console output of the diagnostic script
   - A non-sensitive machine identifier (e.g., `TeammateA-Desktop`)
   - Whether a laptop was plugged into AC power during the check and whether major background apps (browsers, IDEs, games) were closed when measuring free RAM/VRAM.
