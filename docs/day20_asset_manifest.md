# Day 20 - 3D Asset Manifest

## Purpose

The asset manifest stores important information about an exported 3D file.

## Features

- Supports OBJ and GLB files.
- Calculates SHA-256 using file chunks.
- Stores file name, path, format and size.
- Records a UTC creation timestamp.
- Saves manifest information as JSON.
- Uses atomic replacement when saving a manifest.
- Rejects missing, empty and unsupported assets.

## Module

`ai_generation/asset_manifest.py`

## Tests

`tests/test_asset_manifest.py`

## Integrity

The SHA-256 value can help detect whether an asset file has changed.

This module is a reusable asset-provenance service. It does not
automatically modify the existing generation pipeline.