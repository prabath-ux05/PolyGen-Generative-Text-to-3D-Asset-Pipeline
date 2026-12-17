# Day 18 - Asset Integrity Checker Pipeline Integration

## Objective

Connect the exported asset integrity checker to the
Text-to-3D generation pipeline.

## Pipeline Workflow

The generation pipeline now follows these steps:

1. Process the input prompt.
2. Load the generation model or inference adapter.
3. Generate the 3D mesh.
4. Validate the generated mesh.
5. Export the mesh as OBJ or GLB.
6. Reload the exported file.
7. Check exported asset integrity.
8. Update model status.
9. Save generation metadata.
10. Return the generation result.

## Changes

- Integrated ExportIntegrityChecker into TextTo3DGenerator.
- Added an optional checker dependency for testing.
- Added ExportIntegrityError for failed integrity checks.
- Added EXPORT_INTEGRITY_FAILED error classification.
- Added integrity information to GenerationResult.
- Added integrity information to generation metadata.
- Added tests for OBJ and GLB pipeline integration.
- Added tests for corrupted export handling.
- Added a test to verify that checking happens after export.

## Structured Error Handling

If the exported file fails integrity checking, the pipeline
raises a structured GenerationError.

The error code is:

export_integrity_failed

The error stage is:

export_integrity_check

The generation operation does not report success when
the exported file fails the integrity check.

## Testing

The integration tests verify:
- Successful OBJ integrity checking.
- Successful GLB integrity checking.
- Integrity report in the generation result.
- Detection of a corrupted exported file.
- Correct error code and pipeline stage.
- Integrity checker execution after export.

## Scope

This work belongs to the Text-to-3D Generation Engine.

No frontend, backend API, texture engine, or teammate-owned
modules were modified.

## Limitation

The integrity checker verifies basic exported mesh structure.
It does not measure visual similarity to the prompt or
texture quality. Real Shap-E inference still requires its
package, model weights, and supported runtime.
