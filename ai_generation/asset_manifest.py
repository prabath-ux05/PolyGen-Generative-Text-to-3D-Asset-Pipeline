"""Build and save SHA-256 manifests for exported 3D assets."""

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class AssetManifest:
    """Describe an exported 3D asset."""

    schema_version: int
    asset_name: str
    asset_path: str
    file_format: str
    size_bytes: int
    sha256: str
    created_at_utc: str

    def to_dict(self):
        """Return JSON-friendly manifest data."""
        return asdict(self)


class AssetManifestBuilder:
    """Create integrity and provenance information for OBJ and GLB files."""

    SUPPORTED_FORMATS = {".obj", ".glb"}
    CHUNK_SIZE = 1024 * 1024

    def calculate_sha256(self, file_path):
        """Calculate a file hash without loading the entire file."""
        path = Path(file_path)
        digest = hashlib.sha256()

        with path.open("rb") as file:
            while True:
                chunk = file.read(self.CHUNK_SIZE)

                if not chunk:
                    break

                digest.update(chunk)

        return digest.hexdigest()

    def build(self, file_path):
        """Build a manifest for an existing exported asset."""
        path = Path(file_path)

        if not path.exists() or not path.is_file():
            raise FileNotFoundError(
                f"Asset file does not exist: {path}"
            )

        extension = path.suffix.lower()

        if extension not in self.SUPPORTED_FORMATS:
            raise ValueError(
                "Only OBJ and GLB assets are supported"
            )

        size = path.stat().st_size

        if size <= 0:
            raise ValueError("Cannot create a manifest for an empty asset")

        return AssetManifest(
            schema_version=1,
            asset_name=path.name,
            asset_path=str(path.resolve()),
            file_format=extension,
            size_bytes=size,
            sha256=self.calculate_sha256(path),
            created_at_utc=datetime.now(timezone.utc).isoformat(),
        )

    def save(self, manifest, output_path):
        """Save a manifest using an atomic file replacement."""
        if not isinstance(manifest, AssetManifest):
            raise TypeError("manifest must be an AssetManifest")

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        temporary = path.with_name(path.name + ".tmp")

        try:
            temporary.write_text(
                json.dumps(
                    manifest.to_dict(),
                    indent=4,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            os.replace(temporary, path)

        finally:
            if temporary.exists():
                temporary.unlink()

        return path