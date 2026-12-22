# Day 21 - Generation Audit Integration

## Implementation

`TextTo3DGenerator` now uses `GenerationAuditLog` to record generation
lifecycle events.

The default JSON Lines log is stored at:

`metadata/generation_audit.jsonl`

The log location follows the configured metadata directory.

## Recorded events

- `generation_started`: records the run ID, prompt, and initial stage.
- `generation_completed`: records the run ID and exported output path.
- `generation_failed`: records the run ID, failure stage, error code,
  and error message.

Each generation uses one unique run ID across its audit events.

## Reliability

Audit-write failures are intentionally isolated. An unavailable audit
file must not hide a successful generation or replace the original
generation error.

## Tests

Tests cover successful generation, inference failure, invalid prompts,
and audit-storage failure.
