"""Mocked automated tests for remote 3D provider architecture and Phase B quality modes.

Zero live fal.ai API calls or billable operations are performed in this module.
All HTTP interactions use httpx.MockTransport.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
import trimesh
from fastapi.testclient import TestClient

from ai_generation.models.fal_trellis_provider import FalTrellisProvider
from ai_generation.models.remote_3d_base import (
    RemoteGenerationResult,
    RemoteGenerationStage,
    RemoteProviderConfigError,
    RemoteProviderError,
    RemoteProviderResponseError,
    RemoteProviderTimeoutError,
    validate_remote_url,
)
from ai_generation.models.remote_provider_registry import build_remote_3d_provider
from backend.app.main import app
from backend.app.schemas.generation import OutputFormat, QualityMode
from backend.app.services.generation_job_service import generation_job_service
from backend.app.services.pipeline_orchestrator import (
    GenerationPipelineOrchestrator,
    PipelineExecutionError,
    pipeline_orchestrator,
)
from backend.app.services.synthetic_adapter import SyntheticGeometryAdapter

TEST_SECRET_KEY = "fal_test_secret_key_DO_NOT_LEAK_98765"
client = TestClient(app)


def _make_valid_glb_bytes() -> bytes:
    """Create a real, minimal glTF 2.0 binary using trimesh (zero external network)."""
    mesh = trimesh.creation.icosphere(subdivisions=1, radius=0.8)
    data = mesh.export(file_type="glb")
    assert isinstance(data, bytes) and data[:4] == b"glTF"
    return data


@pytest.fixture(autouse=True)
def reset_state():
    generation_job_service.clear()
    app.dependency_overrides.clear()
    yield
    generation_job_service.clear()
    app.dependency_overrides.clear()


# ==============================================================================
# 1. URL & Secret Security Helpers
# ==============================================================================


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://queue.fal.run/fal-ai/trellis",
        "https://user:pass@queue.fal.run/fal-ai/trellis",
        "https://localhost/model.glb",
        "https://127.0.0.1/model.glb",
        "https://10.0.0.5/model.glb",
        "https://evil.example.com/model.glb",
        "file:///etc/passwd",
    ],
)
def test_validate_remote_url_rejects_unsafe_or_disallowed_targets(bad_url):
    with pytest.raises(RemoteProviderResponseError):
        validate_remote_url(bad_url, ("fal.media", "fal.run"))


def test_validate_remote_url_accepts_allowlisted_https():
    url = "https://v3b.fal.media/files/abc/model.glb"
    assert validate_remote_url(url, ("fal.media", "fal.run")) == url


def test_registry_returns_fal_trellis_and_rejects_unknown():
    provider = build_remote_3d_provider("fal_trellis")
    assert isinstance(provider, FalTrellisProvider)
    assert provider.provider_name == "fal_trellis"

    with pytest.raises(RemoteProviderConfigError, match="Unsupported remote 3D provider"):
        build_remote_3d_provider("nonexistent_provider")


# ==============================================================================
# 2. FalTrellisProvider Mocked Queue Lifecycle Tests
# ==============================================================================


def test_fal_trellis_two_stage_success(tmp_path):
    glb_bytes = _make_valid_glb_bytes()
    calls: list[tuple[str, str]] = []
    stages: list[RemoteGenerationStage] = []
    poll_counts = {"t2i": 0, "i23d": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        assert request.url.host in {"queue.fal.run", "v3b.fal.media"}
        if request.url.host == "queue.fal.run":
            assert request.headers.get("Authorization") == f"Key {TEST_SECRET_KEY}"

        if request.method == "POST" and str(request.url) == "https://queue.fal.run/fal-ai/flux/schnell":
            body = json.loads(request.content.decode("utf-8"))
            assert "red electric hypercar" in body["prompt"]
            return httpx.Response(
                202,
                json={
                    "request_id": "req-t2i-1",
                    "status": "IN_QUEUE",
                    "status_url": "https://queue.fal.run/fal-ai/flux/requests/req-t2i-1/status",
                    "response_url": "https://queue.fal.run/fal-ai/flux/requests/req-t2i-1",
                    "cancel_url": "https://queue.fal.run/fal-ai/flux/requests/req-t2i-1/cancel",
                },
            )
        if str(request.url) == "https://queue.fal.run/fal-ai/flux/requests/req-t2i-1/status":
            poll_counts["t2i"] += 1
            if poll_counts["t2i"] == 1:
                return httpx.Response(200, json={"status": "IN_QUEUE", "queue_position": 2})
            return httpx.Response(200, json={"status": "COMPLETED"})
        if str(request.url) == "https://queue.fal.run/fal-ai/flux/requests/req-t2i-1":
            return httpx.Response(
                200,
                json={"images": [{"url": "https://v3b.fal.media/files/ref/car.png"}]},
            )
        if request.method == "POST" and str(request.url) == "https://queue.fal.run/fal-ai/trellis":
            body = json.loads(request.content.decode("utf-8"))
            assert body["image_url"] == "https://v3b.fal.media/files/ref/car.png"
            assert body["texture_size"] == 1024
            return httpx.Response(
                202,
                json={
                    "request_id": "req-3d-1",
                    "status": "IN_QUEUE",
                    "status_url": "https://queue.fal.run/fal-ai/trellis/requests/req-3d-1/status",
                    "response_url": "https://queue.fal.run/fal-ai/trellis/requests/req-3d-1",
                    "cancel_url": "https://queue.fal.run/fal-ai/trellis/requests/req-3d-1/cancel",
                },
            )
        if str(request.url) == "https://queue.fal.run/fal-ai/trellis/requests/req-3d-1/status":
            poll_counts["i23d"] += 1
            if poll_counts["i23d"] == 1:
                return httpx.Response(200, json={"status": "IN_PROGRESS"})
            return httpx.Response(200, json={"status": "COMPLETED"})
        if str(request.url) == "https://queue.fal.run/fal-ai/trellis/requests/req-3d-1":
            return httpx.Response(
                200,
                json={
                    "model_mesh": {
                        "url": "https://v3b.fal.media/files/out/hypercar.glb",
                        "content_type": "model/gltf-binary",
                        "file_size": len(glb_bytes),
                    }
                },
            )
        if str(request.url) == "https://v3b.fal.media/files/out/hypercar.glb":
            return httpx.Response(
                200,
                content=glb_bytes,
                headers={"content-type": "model/gltf-binary"},
            )
        raise AssertionError(f"Unexpected HTTP call: {request.method} {request.url}")

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = FalTrellisProvider(
        api_key=TEST_SECRET_KEY,
        poll_interval_seconds=0.0,
        http_client=http_client,
        sleep_fn=lambda _: None,
    )
    out_path = tmp_path / "hypercar.glb"
    result = provider.generate_glb(
        "A red electric hypercar",
        out_path,
        on_stage=stages.append,
    )

    assert result.provider == "fal_trellis"
    assert result.models_used == ("fal-ai/flux/schnell", "fal-ai/trellis")
    assert result.remote_request_ids == {
        "text_to_image": "req-t2i-1",
        "image_to_3d": "req-3d-1",
    }
    assert result.file_size_bytes == len(glb_bytes)
    assert out_path.read_bytes() == glb_bytes
    assert {"text_to_image", "image_to_3d", "download_glb"} <= {s.stage for s in stages}
    http_client.close()


def test_fal_trellis_missing_credentials_fails_before_http(monkeypatch, tmp_path):
    monkeypatch.delenv("FAL_KEY", raising=False)
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(500)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = FalTrellisProvider(http_client=http_client)
    assert provider.is_configured() is False
    with pytest.raises(RemoteProviderConfigError, match="FAL_KEY"):
        provider.generate_glb("A sports car", tmp_path / "out.glb")
    assert called is False
    http_client.close()


@pytest.mark.parametrize("status_code,expected_substr", [(401, "authentication failed"), (429, "rate limit"), (500, "HTTP 500")])
def test_fal_trellis_http_errors_redact_secret_key(tmp_path, status_code, expected_substr):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status_code,
            json={"detail": f"Upstream error referencing {TEST_SECRET_KEY}"},
        )

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = FalTrellisProvider(
        api_key=TEST_SECRET_KEY,
        http_client=http_client,
        sleep_fn=lambda _: None,
    )
    with pytest.raises(RemoteProviderResponseError) as exc_info:
        provider.generate_glb("A sports car", tmp_path / "out.glb")

    assert expected_substr in str(exc_info.value)
    assert TEST_SECRET_KEY not in str(exc_info.value)
    http_client.close()


def test_fal_trellis_timeout_triggers_best_effort_cancel(tmp_path):
    cancelled = False
    clock = {"now": 0.0}

    def fake_monotonic():
        return clock["now"]

    def fake_sleep(_):
        clock["now"] += 10.0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cancelled
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "request_id": "req-slow",
                    "status_url": "https://queue.fal.run/fal-ai/flux/requests/req-slow/status",
                    "response_url": "https://queue.fal.run/fal-ai/flux/requests/req-slow",
                    "cancel_url": "https://queue.fal.run/fal-ai/flux/requests/req-slow/cancel",
                },
            )
        if request.method == "PUT" and str(request.url).endswith("/cancel"):
            cancelled = True
            return httpx.Response(200, json={"status": "CANCELLED"})
        return httpx.Response(200, json={"status": "IN_PROGRESS"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = FalTrellisProvider(
        api_key=TEST_SECRET_KEY,
        timeout_seconds=5.0,
        poll_interval_seconds=1.0,
        http_client=http_client,
        monotonic_fn=fake_monotonic,
        sleep_fn=fake_sleep,
    )
    with pytest.raises(RemoteProviderTimeoutError, match="timed out"):
        provider.generate_glb("A sports car", tmp_path / "out.glb")
    assert cancelled is True
    http_client.close()


def test_fal_trellis_rejects_cancelled_job_and_sends_cancel(tmp_path):
    cancelled = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal cancelled
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "request_id": "req-cancel",
                    "status_url": "https://queue.fal.run/fal-ai/flux/requests/req-cancel/status",
                    "response_url": "https://queue.fal.run/fal-ai/flux/requests/req-cancel",
                    "cancel_url": "https://queue.fal.run/fal-ai/flux/requests/req-cancel/cancel",
                },
            )
        if request.method == "PUT" and str(request.url).endswith("/cancel"):
            cancelled = True
            return httpx.Response(200, json={"status": "CANCELLED"})
        return httpx.Response(200, json={"status": "IN_PROGRESS"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = FalTrellisProvider(
        api_key=TEST_SECRET_KEY,
        http_client=http_client,
        sleep_fn=lambda _: None,
    )
    with pytest.raises(RemoteProviderError, match="cancelled"):
        provider.generate_glb(
            "A sports car",
            tmp_path / "out.glb",
            should_cancel=_CancelAfterFirstCall(),
        )
    assert cancelled is True
    http_client.close()


class _CancelAfterFirstCall:
    def __init__(self):
        self.calls = 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.calls >= 2


def test_fal_trellis_rejects_non_glb_and_oversized_downloads(tmp_path):
    def make_handler(glb_payload: bytes):
        def handler(request: httpx.Request) -> httpx.Response:
            u = str(request.url)
            if request.method == "POST" and u.endswith("flux/schnell"):
                return httpx.Response(202, json={"request_id": "t1", "status_url": "https://queue.fal.run/t1/status", "response_url": "https://queue.fal.run/t1"})
            if u.endswith("/t1/status"):
                return httpx.Response(200, json={"status": "COMPLETED"})
            if u.endswith("/t1"):
                return httpx.Response(200, json={"images": [{"url": "https://v3b.fal.media/a.png"}]})
            if request.method == "POST" and u.endswith("trellis"):
                return httpx.Response(202, json={"request_id": "d1", "status_url": "https://queue.fal.run/d1/status", "response_url": "https://queue.fal.run/d1"})
            if u.endswith("/d1/status"):
                return httpx.Response(200, json={"status": "COMPLETED"})
            if u.endswith("/d1"):
                return httpx.Response(200, json={"model_mesh": {"url": "https://v3b.fal.media/out.glb"}})
            if u == "https://v3b.fal.media/out.glb":
                return httpx.Response(200, content=glb_payload)
            raise AssertionError(f"Unexpected {u}")
        return handler

    # Non-GLB payload
    c1 = httpx.Client(transport=httpx.MockTransport(make_handler(b"<html>not a glb</html>")))
    p1 = FalTrellisProvider(api_key=TEST_SECRET_KEY, http_client=c1, sleep_fn=lambda _: None)
    out1 = tmp_path / "bad.glb"
    with pytest.raises(RemoteProviderResponseError, match="valid glTF"):
        p1.generate_glb("A sports car", out1)
    assert not out1.exists()
    assert not out1.with_suffix(".glb.part").exists()
    c1.close()

    # Oversized payload
    c2 = httpx.Client(transport=httpx.MockTransport(make_handler(b"glTF" + b"\x00" * 2048)))
    p2 = FalTrellisProvider(api_key=TEST_SECRET_KEY, max_glb_bytes=1024, http_client=c2, sleep_fn=lambda _: None)
    out2 = tmp_path / "big.glb"
    with pytest.raises(RemoteProviderResponseError, match="maximum allowed size"):
        p2.generate_glb("A sports car", out2)
    assert not out2.exists()
    assert not out2.with_suffix(".glb.part").exists()
    c2.close()


# ==============================================================================
# 3. Phase B API Quality-Mode Separation & Strict Isolation
# ==============================================================================


def test_api_high_quality_returns_503_when_unconfigured(monkeypatch):
    monkeypatch.setenv("POLYGEN_HIGH_QUALITY_ADAPTER", "none")
    resp = client.post(
        "/api/v1/generations",
        json={"prompt": "A red hypercar", "output_format": "glb", "quality_mode": "high"},
    )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"].lower()


def test_api_high_quality_remote_missing_key_returns_503(monkeypatch):
    monkeypatch.setenv("POLYGEN_HIGH_QUALITY_ADAPTER", "remote")
    monkeypatch.delenv("FAL_KEY", raising=False)
    fresh_provider = FalTrellisProvider()
    with patch.object(pipeline_orchestrator, "_remote_provider", fresh_provider):
        resp = client.post(
            "/api/v1/generations",
            json={"prompt": "A red hypercar", "output_format": "glb", "quality_mode": "high"},
        )
    assert resp.status_code == 503
    assert "FAL_KEY" in resp.json()["detail"]


def test_api_high_quality_remote_success_isolated_from_preview_and_shap_e(monkeypatch, tmp_path):
    monkeypatch.setenv("POLYGEN_HIGH_QUALITY_ADAPTER", "remote")
    glb_bytes = _make_valid_glb_bytes()

    class MockRemoteProvider:
        provider_name = "fal_trellis"

        def validate_configuration(self):
            return None

        def generate_glb(self, prompt, output_path: Path, *, on_stage=None, should_cancel=None):
            if on_stage:
                on_stage(RemoteGenerationStage("image_to_3d", "Reconstructing 3D mesh via TRELLIS"))
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(glb_bytes)
            return RemoteGenerationResult(
                glb_path=output_path,
                provider="fal_trellis",
                models_used=("fal-ai/flux/schnell", "fal-ai/trellis"),
                file_size_bytes=len(glb_bytes),
                stage_timings_ms={"text_to_image_ms": 12.0, "image_to_3d_ms": 25.0},
                remote_request_ids={"text_to_image": "t1", "image_to_3d": "d1"},
            )

    out_dir = tmp_path / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    with (
        patch.object(pipeline_orchestrator, "output_dir", out_dir),
        patch.object(pipeline_orchestrator, "_remote_provider", MockRemoteProvider()),
        patch.object(
            SyntheticGeometryAdapter,
            "generate_scene",
            side_effect=AssertionError("Procedural preview must NEVER run in high quality mode"),
        ),
        patch.object(
            pipeline_orchestrator.neural_adapter,
            "generate",
            side_effect=AssertionError("Local Shap-E must NEVER run when remote provider is selected"),
        ),
    ):
        submit_resp = client.post(
            "/api/v1/generations",
            json={"prompt": "A red electric hypercar", "output_format": "glb", "quality_mode": "high"},
        )
        assert submit_resp.status_code == 202
        job_id = submit_resp.json()["job_id"]
        assert submit_resp.json()["quality_mode"] == "high"
        assert submit_resp.json()["generation_engine"] == "remote_fal_trellis"
        assert submit_resp.json()["is_synthetic"] is False

        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        job_data = status_resp.json()
        assert job_data["status"] == "completed"
        assert job_data["is_synthetic"] is False
        assert job_data["generation_engine"] == "remote_fal_trellis"
        assert TEST_SECRET_KEY not in json.dumps(job_data)

        asset_resp = client.get(job_data["model_url"])
        assert asset_resp.status_code == 200
        assert asset_resp.content == glb_bytes


def test_orchestrator_remote_failure_never_falls_back_to_synthetic_or_shap_e(tmp_path):
    class FailingRemoteProvider:
        provider_name = "fal_trellis"

        def validate_configuration(self):
            return None

        def generate_glb(self, prompt, output_path: Path, *, on_stage=None, should_cancel=None):
            raise RemoteProviderResponseError("Remote provider rate limit exceeded (HTTP 429).")

    orch = GenerationPipelineOrchestrator(
        job_service=generation_job_service,
        output_dir=tmp_path / "assets",
        remote_provider=FailingRemoteProvider(),
    )
    job = generation_job_service.create_job(
        prompt="A red sports car",
        output_format=OutputFormat.GLB,
        quality_mode=QualityMode.HIGH,
    )

    with (
        patch.object(
            SyntheticGeometryAdapter,
            "generate_scene",
            side_effect=AssertionError("Must never fall back to synthetic"),
        ),
        patch.object(
            orch.neural_adapter,
            "generate",
            side_effect=AssertionError("Must never fall back to Shap-E"),
        ),
    ):
        with pytest.raises(PipelineExecutionError, match="429"):
            orch.run_pipeline(job.job_id, job.prompt, OutputFormat.GLB, adapter_name="remote", quality_mode=QualityMode.HIGH)

    updated = generation_job_service.get_job(job.job_id)
    assert updated.status.value == "failed"
    assert updated.model_url is None


def test_api_preview_mode_runs_synthetic_without_touching_remote(monkeypatch, tmp_path):
    monkeypatch.setenv("POLYGEN_HIGH_QUALITY_ADAPTER", "remote")
    out_dir = tmp_path / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)

    class ForbiddenRemoteProvider:
        provider_name = "fal_trellis"

        def validate_configuration(self):
            raise AssertionError("Remote provider must not be touched in preview mode")

        def generate_glb(self, *args, **kwargs):
            raise AssertionError("Remote provider must not be called in preview mode")

    with (
        patch.object(pipeline_orchestrator, "output_dir", out_dir),
        patch.object(pipeline_orchestrator, "_remote_provider", ForbiddenRemoteProvider()),
    ):
        submit_resp = client.post(
            "/api/v1/generations",
            json={"prompt": "A wooden dining table", "output_format": "glb", "quality_mode": "preview"},
        )
        assert submit_resp.status_code == 202
        job_id = submit_resp.json()["job_id"]
        status_resp = client.get(f"/api/v1/generations/{job_id}")
        assert status_resp.status_code == 200
        job_data = status_resp.json()
        assert job_data["status"] == "completed"
        assert job_data["quality_mode"] == "preview"
        assert job_data["generation_engine"] == "procedural_preview"
        assert job_data["is_synthetic"] is True
