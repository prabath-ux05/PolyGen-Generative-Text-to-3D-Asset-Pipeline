# Day 19 - Generation Audit Log

## Purpose

The generation audit log records important generation events.

## Features

- Stores generation events in JSON Lines format.
- Records run IDs, timestamps, status, stage and prompt.
- Stores output paths and structured error information.
- Supports filtering events by run ID.
- Creates the log directory automatically.
- Detects corrupted JSON records.

## Module

`ai_generation/generation_audit.py`

## Tests

`tests/test_generation_audit.py`

## Storage

The audit log uses JSONL, with one JSON event per line.

This module is a reusable audit service. It does not automatically
change the existing generation pipeline.