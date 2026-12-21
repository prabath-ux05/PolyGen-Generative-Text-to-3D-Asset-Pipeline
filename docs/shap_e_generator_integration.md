# Shap-E Generator Integration

## Overview

The TextTo3DGenerator can now use ShapEInferenceAdapter directly.

When an inference adapter is provided and no custom generation function
is supplied, the generator calls:

    inference_adapter.generate_mesh(cleaned_prompt)

The adapter loads and caches its own Shap-E components. The generator
does not load the legacy model-loader components in this path.

## Backward compatibility

The existing generation_fn interface remains supported:

    generation_fn(prompt, components)

An explicitly supplied generation function takes priority over the
inference adapter. Existing tests and custom integrations can continue
using the original interface.

## Error handling

Adapter errors are passed through the generator's existing structured
error handler. Mesh validation, export, metadata creation, and
performance monitoring remain part of the generation pipeline.

## Hardware and model requirements

Real inference requires the Shap-E package and model weights.
The integration tests use a fake adapter and do not prove that real
Shap-E inference works on the current machine.
