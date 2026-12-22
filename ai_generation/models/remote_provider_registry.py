"""Factory registry for pluggable remote 3D generation providers."""

from __future__ import annotations

import os

from ai_generation.models.fal_trellis_provider import FalTrellisProvider
from ai_generation.models.remote_3d_base import (
    Remote3DProvider,
    RemoteProviderConfigError,
)


def build_remote_3d_provider(provider_name: str | None = None) -> Remote3DProvider:
    """Instantiate a configured remote 3D provider by name."""
    selected = (
        provider_name
        if provider_name is not None
        else os.getenv("POLYGEN_REMOTE_3D_PROVIDER", "fal_trellis")
    ).strip().lower()

    if selected == "fal_trellis":
        return FalTrellisProvider()

    raise RemoteProviderConfigError(
        f"Unsupported remote 3D provider '{selected}'. Supported providers: fal_trellis."
    )
