
# PolyGen — Generative Text-to-3D Asset Pipeline

PolyGen is an end-to-end generative AI pipeline designed to convert natural language prompts into 3D assets with geometry, textures, and mesh processing capabilities.

---

## 1. Problem Statement

Creating high-quality 3D assets for games, simulations, virtual reality, and digital media is traditionally a labor-intensive, multi-step process requiring specialized modeling, sculpting, UV unwrapping, and texturing skills. While generative AI has accelerated 2D media creation, automated text-to-3D generation remains fragmented, often producing dense meshes with poor topology, unoptimized UVs, or uncoordinated textures that cannot be directly integrated into real-time rendering engines.

PolyGen aims to solve this bottleneck by providing a cohesive pipeline that translates descriptive text prompts into textured 3D models with production-friendly formats and mesh processing capabilities.

---

## 2. Main Project Objectives

- **Automated Text-to-3D Generation**: Synthesize 3D meshes from natural language prompts.
- **PBR Texture Synthesis**: Generate and apply realistic textures and materials corresponding to 3D geometry.
- **Mesh Post-Processing & Optimization**: Perform mesh validation, UV preparation, geometry inspection, and optimization for real-time asset workflows.
- **Unified Pipeline Orchestration**: Coordinate modules through a backend and pipeline management system.
- **Interactive Web Interface**: Provide a responsive dashboard with an interactive 3D viewer for asset preview, inspection, and export.

---

## 3. Core Modules & Team Allocation

| Module | Responsible | Scope & Responsibility | Status |
| :--- | :--- | :--- | :--- |
| **Backend & AI Pipeline Orchestration** | **Team Lead** | API gateway, pipeline orchestration, asset lifecycle, service integration, and storage. | In Progress |
| **Text-to-3D Generation Engine** | **Janvi** | Text conditioning, 3D generative model inference, and raw geometry generation. | In Progress |
| **Frontend & 3D Viewer** | **Samiksha** | Web dashboard, prompt submission interface, real-time status tracking, and 3D asset viewer. | In Progress |
| **Texture Engine & Mesh Processing** | **Jay** | Texture generation, PBR material application, mesh inspection, UV mapping/validation, and GLB export. | Implemented |

---

## 4. Initial Project Structure

```text
PolyGen/
│
├── backend/                         # Backend service (FastAPI)
│   ├── app/
│   │   ├── api/                     # API router definitions
│   │   ├── core/                    # Core configuration and settings
│   │   ├── schemas/                  # Pydantic schemas / DTOs
│   │   ├── services/                 # Pipeline orchestration & business logic
│   │   └── main.py                  # FastAPI entrypoint
│   └── tests/                        # Backend automated tests
│   │   ├── api/                  # API router definitions
│   │   ├── core/                 # Core configuration and settings
│   │   ├── schemas/              # Pydantic schemas / DTOs
│   │   ├── services/             # Pipeline orchestration & business logic
│   │   └── main.py               # FastAPI entrypoint & health endpoints
│   └── tests/                    # Backend automated test suite
│       └── test_health.py        # Health check & root API tests
│
├── ai_generation/                # Text-to-3D AI generation engine
│   ├── models/
│   │   └── model_loader.py       # Shap-E model loading
│   ├── __init__.py
│   ├── model_manager.py          # Model selection and device management
│   ├── prompt_processor.py       # Prompt validation and processing
│   ├── generator.py              # Complete generation workflow
│   ├── exporter.py               # OBJ and GLB mesh export
│   ├── generation_validator.py   # Generated mesh validation
│   ├── generation_metadata.py    # Generation metadata management
│   ├── performance_monitor.py    # Generation performance tracking
│   ├── error_handler.py          # Centralized error handling
│   ├── config.py                 # Generation configuration
│   └── benchmark.py              # Prompt benchmarking and reports
│   ├── texture_generator.py           # Hugging Face texture generation
│   ├── fallback_texture.py            # Local procedural texture generation
│   └── texture_workflow.py            # Texture generation + mesh workflow
│
├── texture_engine/                   # Texture processing and material pipeline
│   ├── texture_validator.py            # Texture validation
│   ├── texture_cache.py                # Texture caching
│   ├── texture_processor.py             # Texture processing
│   ├── material_builder.py              # PBR material construction
│   ├── texture_applier.py               # Texture application to meshes
│   └── pipeline.py                      # Integrated asset processing pipeline
│
├── mesh_processing/                   # Mesh loading, inspection, UV, optimization and export
│   ├── mesh_loader.py                  # Mesh loading
│   ├── mesh_inspector.py               # Geometry, topology and quality inspection
│   ├── mesh_repair.py                  # Mesh normal and winding repair
│   ├── mesh_optimizer.py               # Mesh cleanup and decimation
│   ├── uv_mapper.py                    # Planar, spherical and cylindrical UV mapping
│   ├── uv_validator.py                 # UV validation
│   ├── mesh_exporter.py                # GLB export and verification
│   └── benchmark.py                    # Mesh-processing performance benchmarks
│
<<<<<<< HEAD
├── frontend/                         # Web dashboard and interactive 3D asset viewer
│   ├── public/                       # Static public assets served directly
│   │   ├── models/                   # Sample 3D test assets (.obj)
│   │   └── textures/                 # Sample PBR diffuse textures (.png)
│   ├── src/                          # Application source code
│   │   ├── components/               # Modular, reusable UI components
│   │   │   ├── EmptyState/           # Fallback cards and empty gallery placeholder
│   │   │   ├── GenerationStatus/     # Pipeline lifecycle status panel (pending, processing, 503, completed, failed)
│   │   │   ├── ModelViewer/          # Interactive 3D WebGL viewport and controls
│   │   │   │   
│   │   │   │   
│   │   │   │   
│   │   │   │   
│   │   │   ├── Navbar/               # Top header with search, notifications & auth controls
│   │   │   ├── PromptInput/          # Prompt textarea, character counter, suggestions & format toggle
│   │   │   ├── RecentAssets/         # Dashboard recent generation preview cards
│   │   │   ├── Sidebar/              # Left navigation rail with active page highlights
│   │   │   ├── StatsCard/            # Generation overview metric summary cards
│   │   │   └── Toast/                # Floating notification toast component
│   │   ├── pages/                    # Application route views
│   │   │   ├── Auth/                 # Authentication pages (Login.jsx, SignUp.jsx) with validation
│   │   │   ├── CreateModel/          # Dedicated 3D model generation studio & workspace
│   │   │   ├── Dashboard/            # SaaS dashboard overview with prompt bar & 3D preview
│   │   │   ├── GenerationHistory/    # Historical log of generated 3D assets and jobs
│   │   │   ├── HelpSupport/          # API documentation, support & user FAQ
│   │   │   ├── MyAssets/             # Asset library with search, filtering, and view toggles
│   │   │   │   
│   │   │   ├── Settings/             # Generation preferences, formats & API configuration
│   │   │   └── Templates/            # Starter prompt inspiration & template cards
│   │   ├── services/                 # Backend API service integration
│   │   │   
│   │   ├── context/                  # React Context providers for global state & hooks (useAuth, useAssets, useToast)
│   │   │   
│   │   ├── data/                     # Mock data & sample presets
│   │   │
│   │   ├── styles/                   # Global style sheets & design tokens
│   │   │   
│   │   ├── test/                     # Automated Vitest test suite
│   │   │  
│   ├── .eslintrc.cjs                 # ESLint configuration for React & hooks
│   ├── index.html                    # Single-page HTML document entrypoint
│   ├── package.json                  # Frontend dependencies, scripts & metadata
│   ├── vite.config.js                # Vite build configuration & Vitest test runner setup
│   └── README.md                     # Frontend module architecture & setup documentation
│
├── shared/                       # Shared models, constants, and contracts
│   └── contracts/
│
├── generated_assets/             # Storage for generated pipeline assets (git-ignored)
│   ├── meshes/                   # Generated 3D geometries (.obj, .gltf, .glb)
│   └── textures/                 # Synthesized texture maps (diffuse, normal, roughness)
=======
├── frontend/                           # Web dashboard & 3D viewer
├── shared/                              # Shared models, constants, and contracts
├── generated_assets/                    # Generated assets (local storage)
│   ├── meshes/
│   └── textures/
>>>>>>> origin/main
│
├── docs/                         # Architecture documentation & API specs
│   ├── ai_generation_engine.md   # AI generation engine documentation
│   └── texture-mesh-setup.md     # Jay's mesh processing and texture module documentation
│
├── tests/                        # AI generation engine automated tests
│   ├── test_config.py
│   ├── test_benchmark.py
│   └── test_pipeline_e2e.py
│
├── .gitignore                    # Environment, cache, and large asset exclusions
├── README.md                     # Project documentation & setup instructions
└── requirements.txt              # Python project dependencies
```

---

## 5. Backend Setup Instructions

### Prerequisites

- Python 3.10+
- pip
- Git
- Virtual environment (`venv`)

### 1. Clone the repository

```bash
git clone https://github.com/prabath-ux05/PolyGen-Generative-Text-to-3D-Asset-Pipeline.git
cd PolyGen-Generative-Text-to-3D-Asset-Pipeline
```

### 2. Create and activate a virtual environment

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## 6. How to Run the FastAPI Server

Start the local development server with auto-reload:

```bash
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Once running, access:

- **API Root**: http://127.0.0.1:8000/
- **Health Check**: http://127.0.0.1:8000/health
- **Interactive Swagger Docs**: http://127.0.0.1:8000/docs
- **Alternative ReDoc**: http://127.0.0.1:8000/redoc

---

## 7. How to Run Tests

Run the entire project test suite:

```bash
python -m pytest -q
```

Run tests with verbose output:

```bash
python -m pytest -v
```

Run specific module tests:

```bash
python -m pytest mesh_processing/tests -v
python -m pytest texture_engine/tests -v
python -m pytest ai_generation/tests -v
```

Latest verified result for the complete project test suite:

**363 passed**

---

## 8. Texture Synthesis & Mesh Processing — Jay

The Texture Engine & Mesh Processing module handles mesh loading, inspection, repair, optimization, UV mapping and validation, texture generation and processing, PBR material application, and verified GLB export.

### Features

- Mesh loading for supported 3D formats using Trimesh.
- Mesh geometry, topology, and quality inspection with processing reports and warnings.
- Mesh repair, including face-winding and normal correction.
- Mesh cleanup and optimization using face reduction and decimation.
- Planar, spherical, and cylindrical UV generation.
- UV validation for coordinate shape, range, finite values, and degenerate faces.
- Texture validation, resizing, image-mode conversion, thumbnail generation, and caching.
- PBR material construction and application with a base-color texture and scalar metallic and roughness factors.
- Text-driven texture generation integration through Hugging Face Inference API using FLUX.1-schnell; hosted inference requires a valid token and available provider credits.
- Material-aware local procedural texture generation as a fallback for development and testing.
- Integrated mesh processing, texturing, validation, and GLB export pipeline.
- GLB export with reload verification, including tests for UV and PBR material preservation.
- Performance benchmarks for mesh inspection, repair, optimization, UV generation, texture application, and GLB export.

### Module Structure

```text
mesh_processing/
├── mesh_loader.py
├── mesh_inspector.py
├── mesh_repair.py
├── mesh_optimizer.py
├── uv_mapper.py
├── uv_validator.py
├── mesh_exporter.py
├── benchmark.py
└── tests/

texture_engine/
├── texture_validator.py
├── texture_cache.py
├── texture_processor.py
├── material_builder.py
├── texture_applier.py
├── pipeline.py
└── tests/

ai_generation/
├── texture_generator.py
├── fallback_texture.py
├── texture_workflow.py
└── tests/
```

### Mesh Processing Workflow

The integrated pipeline is available through `texture_engine.pipeline`:

1. Validate the input mesh.
2. Inspect mesh geometry and quality.
3. Repair a copy of the mesh.
4. Optionally optimize the repaired mesh using a target face count or reduction percentage.
5. Validate existing UV coordinates.
6. Apply the texture and PBR material, generating UV coordinates when needed.
7. Validate the final UV coordinates.
8. Export the processed asset to GLB and verify the exported file.

`process_mesh()` accepts an in-memory `trimesh.Trimesh` object. `process_asset()` loads a mesh from a file and then runs the same processing pipeline. The original input mesh is not modified.

### Texture Generation

The module supports AI-based texture generation using Hugging Face Inference.

The texture generator accepts a text prompt and generates a texture image that can be used in the mesh texturing pipeline.

The default model is:

`black-forest-labs/FLUX.1-schnell`

Texture generation is configurable through the inference provider and requires appropriate Hugging Face access and available inference credits.

### Procedural Fallback

A local procedural fallback texture generator is available for development and testing without external AI inference.

The fallback:

- Generates texture images locally.
- Supports configurable output dimensions.
- Saves the generated texture to a specified location.
- Returns generation details, including output path, dimensions, and generator information.

The procedural fallback is intended for local testing and pipeline verification; it is not AI-generated texture synthesis. It creates material-aware texture patterns locally. Hosted FLUX.1-schnell inference is integrated but has not been reliably demonstrated in the current environment because provider availability and credits can prevent inference.

### End-to-End Texture Workflow

The integrated workflow combines texture generation and mesh processing.

```text
Input Mesh + Text Prompt
          │
          ▼
   Texture Generation
   ├── Hugging Face AI Generator
   └── Local Procedural Fallback
          │
          ▼
     Mesh Processing
          │
          ▼
   Mesh Inspection
          │
          ▼
    UV Preparation
          │
          ▼
   Texture Application
          │
          ▼
   PBR Material Setup
          │
          ▼
   UV & Asset Validation
          │
          ▼
    GLB Export
          │
          ▼
 Export Reload Verification
          │
          ▼
    Textured 3D Asset
```

### Example Usage

```python
from ai_generation.texture_workflow import generate_and_texture_asset

result = generate_and_texture_asset(
    mesh_path="input_mesh.glb",
    prompt="realistic dark oak wood texture",
    texture_path="generated_textures/wood.png",
    output_path="outputs/textured_wood.glb",
    use_fallback=True,
)

print(result["success"])
print(result["output_file"])
```

Use `use_fallback=True` to generate a local procedural texture.

Use `use_fallback=False` to use the Hugging Face AI texture generation provider.

### PBR Material Support and Current Limitations

The current material pipeline applies a base-color texture and supports scalar metallic and roughness factors. Separate normal-map, metallic-map, and roughness-map image inputs are not currently implemented. Hosted AI texture generation also depends on Hugging Face provider availability and account credits; the procedural fallback remains available locally.

### Output

The integrated pipeline produces a textured GLB asset containing the processed mesh and applied material.

The output includes processing information such as:

- Mesh inspection report.
- Geometry statistics.
- UV validation results.
- Texture generation report.
- Texture application details.
- Material properties.
- Export status.
- Output file information.
- Validation warnings, if any.

### Performance Benchmarking

Run the mesh-processing benchmarks from the repository root:

```bash
python -m mesh_processing.benchmark
```

The benchmark uses an icosphere with 642 vertices and 1,280 faces and a 512 × 512 texture. The latest recorded run completed all six operations successfully:

| Operation | Execution time (seconds) | Peak Python memory (MB) |
|---|---:|---:|
| Mesh inspection | 0.013460 | 0.9579 |
| Mesh repair | 0.003628 | 0.6744 |
| Mesh optimization | 0.043761 | 1.8222 |
| UV generation | 0.120690 | 0.4577 |
| Texture application | 0.009675 | 0.3207 |
| GLB export | 0.025645 | 2.0820 |

The total measured execution time was approximately 0.217 seconds. The exported GLB was approximately 93.34 KB. Peak memory is measured with Python `tracemalloc` and does not include all native allocations made by external libraries. The JSON report is saved to `benchmark_results/mesh_benchmark_report.json`.

### Testing

Run all tests for the module:

```bash
python -m pytest ai_generation/tests mesh_processing/tests texture_engine/tests -v
```

Run the complete PolyGen test suite:

```bash
python -m pytest -q
```

## AI Generation Engine

See [AI Generation Engine documentation](docs/ai_generation_engine.md) for configuration, pipeline modules, benchmarking, and test instructions.

See [Texture Engine and Mesh Processing documentation](docs/texture-mesh-setup.md) for details about Jay's mesh processing, texturing, integrated pipeline, and benchmark implementation.
