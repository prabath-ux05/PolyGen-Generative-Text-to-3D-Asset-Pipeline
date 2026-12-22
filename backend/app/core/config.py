"""Centralized application configuration and metadata."""

import os
import sys
from pathlib import Path

APP_NAME: str = "PolyGen API"
APP_DESCRIPTION: str = "Generative Text-to-3D Asset Pipeline"
API_VERSION: str = "0.1.0"

ROOT_DIR: Path = Path(__file__).resolve().parent.parent.parent.parent

# Default allowed frontend origins for CORS (e.g. React/Vite/Next development servers)
DEFAULT_CORS_ORIGINS: list[str] = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5175",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
]


def _load_server_dotenv() -> None:
    """Load root .env when running the FastAPI server outside pytest unit suites."""
    if "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ:
        return
    env_file = ROOT_DIR / ".env"
    if not env_file.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(dotenv_path=env_file, override=False)
    except ImportError:
        pass


def get_cors_origins() -> list[str]:
    """Retrieve allowed frontend origins from environment or sensible defaults.

    Reads ALLOWED_ORIGINS as a comma-separated list of origins.
    Wildcard ('*') origins with credentials enabled are strictly prevented.
    """
    _load_server_dotenv()
    raw_origins = os.getenv("ALLOWED_ORIGINS")
    if raw_origins:
        parsed = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
        if parsed:
            return parsed
    return list(DEFAULT_CORS_ORIGINS)


# Pipeline adapter mode configuration:
# "none" -> unintegrated (returns 503 per scaffold contracts)
# "synthetic" -> isolated deterministic geometry generation (Preview Generation)
# "neural" -> live local experimental neural inference (Shap-E)
# "remote" -> remote high-quality neural provider (e.g. fal.ai FLUX schnell -> TRELLIS)
DEFAULT_PIPELINE_ADAPTER: str = "none"
DEFAULT_HIGH_QUALITY_ADAPTER: str = "none"
DEFAULT_REMOTE_3D_PROVIDER: str = "fal_trellis"


def get_pipeline_adapter() -> str:
    """Retrieve active legacy/default pipeline adapter from environment or default."""
    _load_server_dotenv()
    return os.getenv("POLYGEN_PIPELINE_ADAPTER", DEFAULT_PIPELINE_ADAPTER).strip().lower()


def get_high_quality_adapter() -> str:
    """Retrieve engine for explicit quality_mode='high' ('none', 'remote', or 'shap_e')."""
    _load_server_dotenv()
    return os.getenv("POLYGEN_HIGH_QUALITY_ADAPTER", DEFAULT_HIGH_QUALITY_ADAPTER).strip().lower()


def get_remote_3d_provider_name() -> str:
    """Retrieve configured remote 3D provider identifier."""
    _load_server_dotenv()
    return os.getenv("POLYGEN_REMOTE_3D_PROVIDER", DEFAULT_REMOTE_3D_PROVIDER).strip().lower()
