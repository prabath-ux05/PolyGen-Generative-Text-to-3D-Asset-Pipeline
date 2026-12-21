import json

import pytest

from ai_generation.generation_audit import (
    GenerationAuditEvent,
    GenerationAuditLog,
)


def make_event(run_id="run-001", status="success"):
    return GenerationAuditEvent(
        run_id=run_id,
        event_type="generation_completed",
        status=status,
        stage="completed",
        timestamp_utc="2026-12-17T10:00:00+00:00",
        prompt="A wooden chair",
        output_path="chair.obj",
    )


def test_audit_log_creates_parent_directory(tmp_path):
    path = tmp_path / "logs" / "audit.jsonl"

    log = GenerationAuditLog(path)
    log.append(make_event())

    assert path.exists()


def test_audit_log_appends_multiple_events(tmp_path):
    log = GenerationAuditLog(tmp_path / "audit.jsonl")

    log.append(make_event("run-1"))
    log.append(make_event("run-2"))

    assert len(log.read_all()) == 2


def test_audit_log_stores_json_lines(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = GenerationAuditLog(path)

    log.append(make_event())

    lines = path.read_text(encoding="utf-8").splitlines()

    assert len(lines) == 1
    assert json.loads(lines[0])["run_id"] == "run-001"


def test_audit_log_filters_by_run_id(tmp_path):
    log = GenerationAuditLog(tmp_path / "audit.jsonl")

    log.append(make_event("run-1"))
    log.append(make_event("run-2"))
    log.append(make_event("run-1", "failed"))

    result = log.filter_by_run_id("run-1")

    assert len(result) == 2
    assert all(event["run_id"] == "run-1" for event in result)


def test_audit_log_returns_empty_list_when_missing(tmp_path):
    log = GenerationAuditLog(tmp_path / "missing.jsonl")

    assert log.read_all() == []


def test_audit_log_rejects_invalid_event_type(tmp_path):
    log = GenerationAuditLog(tmp_path / "audit.jsonl")

    event = make_event().to_dict()
    event["event_type"] = "unknown"

    with pytest.raises(ValueError):
        log.append(event)


def test_audit_log_rejects_missing_required_fields(tmp_path):
    log = GenerationAuditLog(tmp_path / "audit.jsonl")

    with pytest.raises(ValueError):
        log.append({"run_id": "run-1"})


def test_audit_log_rejects_empty_run_id(tmp_path):
    log = GenerationAuditLog(tmp_path / "audit.jsonl")

    with pytest.raises(ValueError):
        log.append(make_event(" "))


def test_audit_log_detects_corrupted_json(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_text("{invalid json}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="line 1"):
        GenerationAuditLog(path).read_all()


def test_create_event_generates_utc_timestamp(tmp_path):
    log = GenerationAuditLog(tmp_path / "audit.jsonl")

    event = log.create_event(
        run_id="run-10",
        event_type="generation_started",
        status="started",
        stage="prompt_processing",
        prompt="A small table",
    )

    log.append(event)

    assert event.timestamp_utc
    assert event.run_id == "run-10"