"""Provider-independent interface and safety helpers for remote 3D generation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import ipaddress
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse


class RemoteProviderError(RuntimeError):
    """Base error for remote 3D generation failures (messages must be secret-safe)."""


class RemoteProviderConfigError(RemoteProviderError):
    """Raised when a remote 3D provider is missing required configuration or credentials."""


class RemoteProviderTimeoutError(RemoteProviderError):
    """Raised when a remote 3D generation exceeds its configured timeout budget."""


class RemoteProviderResponseError(RemoteProviderError):
    """Raised when a remote 3D provider returns an error, bad payload, or invalid GLB."""


@dataclass(frozen=True)
class RemoteGenerationStage:
    """Real lifecycle stage update emitted by a remote 3D provider."""

    stage: str
    message: str
    request_id: str | None = None


@dataclass(frozen=True)
class RemoteGenerationResult:
    """Verified result metadata returned by a remote 3D provider."""

    glb_path: Path
    provider: str
    models_used: tuple[str, ...]
    file_size_bytes: int
    stage_timings_ms: dict[str, float] = field(default_factory=dict)
    remote_request_ids: dict[str, str] = field(default_factory=dict)


StageCallback = Callable[[RemoteGenerationStage], None]
CancelCheck = Callable[[], bool]


def redact_secret(text: str, secret: str | None) -> str:
    """Remove any occurrence of a credential string from logs or error messages."""
    cleaned = str(text or "")
    if secret and len(secret) >= 4:
        cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def validate_remote_url(
    url: str,
    allowed_host_suffixes: tuple[str, ...],
    *,
    label: str = "Remote URL",
) -> str:
    """Validate that a remote URL is HTTPS, credential-free, non-IP, and host-allowlisted."""
    if not isinstance(url, str) or not url.strip():
        raise RemoteProviderResponseError(f"{label} is empty or missing.")

    candidate = url.strip()
    parsed = urlparse(candidate)
    if parsed.scheme.lower() != "https":
        raise RemoteProviderResponseError(f"{label} must use HTTPS.")
    if parsed.username or parsed.password:
        raise RemoteProviderResponseError(f"{label} must not embed credentials.")

    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        raise RemoteProviderResponseError(f"{label} is missing a hostname.")
    if host in {"localhost", "127.0.0.1", "::1"}:
        raise RemoteProviderResponseError(f"{label} points to a disallowed local host.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise RemoteProviderResponseError(f"{label} must not target a raw IP address.")

    if not any(
        host == suffix.lower().lstrip(".")
        or host.endswith("." + suffix.lower().lstrip("."))
        for suffix in allowed_host_suffixes
    ):
        raise RemoteProviderResponseError(
            f"{label} host '{host}' is not in the configured allowlist."
        )

    return candidate


class Remote3DProvider(ABC):
    """Abstract interface for remote high-quality text-to-3D providers."""

    provider_name: str

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when required backend credentials and config are present."""

    @abstractmethod
    def validate_configuration(self) -> None:
        """Raise RemoteProviderConfigError when required configuration is missing/invalid."""

    @abstractmethod
    def generate_glb(
        self,
        prompt: str,
        output_path: Path,
        *,
        on_stage: StageCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> RemoteGenerationResult:
        """Execute remote generation and write a validated GLB file to output_path."""
