"""Two-stage fal.ai remote 3D provider (FLUX.1 [schnell] -> TRELLIS GLB).

This provider NEVER runs automatically in CI/tests without an injected HTTP client,
reads credentials strictly from backend environment variables (FAL_KEY), enforces
allowlisted HTTPS download URLs, supports cancellation/timeouts, and never falls
back to local Shap-E or procedural preview geometry.
"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

import httpx

from ai_generation.models.remote_3d_base import (
    CancelCheck,
    Remote3DProvider,
    RemoteGenerationResult,
    RemoteGenerationStage,
    RemoteProviderConfigError,
    RemoteProviderError,
    RemoteProviderResponseError,
    RemoteProviderTimeoutError,
    StageCallback,
    redact_secret,
    validate_remote_url,
)

logger = logging.getLogger(__name__)

FAL_QUEUE_BASE_URL = "https://queue.fal.run"
DEFAULT_T2I_MODEL = "fal-ai/flux/schnell"
DEFAULT_I23D_MODEL = "fal-ai/trellis"
DEFAULT_TEXTURE_SIZE = 1024
DEFAULT_TIMEOUT_SECONDS = 180.0
DEFAULT_POLL_INTERVAL_SECONDS = 2.0
DEFAULT_MAX_GLB_BYTES = 100 * 1024 * 1024  # 100 MB
_ALLOWED_QUEUE_HOSTS = ("fal.run",)
_ALLOWED_MEDIA_HOSTS = ("fal.media", "fal.run")
_VALID_TEXTURE_SIZES = frozenset({512, 1024, 2048})


def _parse_int_env(name: str, default: int, *, min_val: int, max_val: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError as exc:
        raise RemoteProviderConfigError(f"Invalid integer for {name}.") from exc
    if not min_val <= val <= max_val:
        raise RemoteProviderConfigError(
            f"{name} must be between {min_val} and {max_val}."
        )
    return val


def _parse_float_env(name: str, default: float, *, min_val: float, max_val: float) -> float:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        val = float(raw.strip())
    except ValueError as exc:
        raise RemoteProviderConfigError(f"Invalid number for {name}.") from exc
    if not min_val <= val <= max_val:
        raise RemoteProviderConfigError(
            f"{name} must be between {min_val} and {max_val}."
        )
    return val


def _build_studio_prompt(user_prompt: str) -> str:
    """Wrap the user's description with neutral single-object framing for 3D lifting."""
    core = (user_prompt or "").strip().rstrip(".")
    return (
        f"{core}, single isolated complete object centered in frame, "
        "three-quarter product studio view, plain light neutral background, "
        "even soft studio lighting, crisp surface details, no cropped edges, no text, no watermark"
    )


def _check_glb_header_bytes(data: bytes) -> None:
    if len(data) < 20:
        raise RemoteProviderResponseError("Downloaded GLB file is empty or truncated.")
    if data[:4] != b"glTF":
        raise RemoteProviderResponseError(
            "Downloaded asset does not have a valid glTF 2.0 binary header."
        )


class FalTrellisProvider(Remote3DProvider):
    """fal.ai two-stage remote provider: Text -> Image (FLUX schnell) -> 3D GLB (TRELLIS)."""

    provider_name: str = "fal_trellis"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        t2i_model: str | None = None,
        i23d_model: str | None = None,
        texture_size: int | None = None,
        timeout_seconds: float | None = None,
        poll_interval_seconds: float | None = None,
        max_glb_bytes: int | None = None,
        ss_guidance_strength: float | None = None,
        ss_sampling_steps: int | None = None,
        slat_guidance_strength: float | None = None,
        slat_sampling_steps: int | None = None,
        mesh_simplify: float | None = None,
        http_client: httpx.Client | None = None,
        sleep_fn=time.sleep,
        monotonic_fn=time.monotonic,
    ) -> None:
        self._explicit_api_key = api_key
        self._explicit_t2i_model = t2i_model
        self._explicit_i23d_model = i23d_model
        self._explicit_texture_size = texture_size
        self._explicit_timeout = timeout_seconds
        self._explicit_poll_interval = poll_interval_seconds
        self._explicit_max_glb_bytes = max_glb_bytes
        self._explicit_ss_guidance = ss_guidance_strength
        self._explicit_ss_steps = ss_sampling_steps
        self._explicit_slat_guidance = slat_guidance_strength
        self._explicit_slat_steps = slat_sampling_steps
        self._explicit_mesh_simplify = mesh_simplify
        self._http_client = http_client
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn

    def _get_api_key(self) -> str:
        raw = self._explicit_api_key if self._explicit_api_key is not None else os.getenv("FAL_KEY", "")
        return raw.strip()

    def _resolve_config(self) -> dict[str, Any]:
        api_key = self._get_api_key()
        if not api_key:
            raise RemoteProviderConfigError(
                "Remote high-quality 3D generation is not configured: "
                "missing FAL_KEY backend environment variable."
            )

        t2i_model = (
            self._explicit_t2i_model
            or os.getenv("POLYGEN_REMOTE_T2I_MODEL", DEFAULT_T2I_MODEL)
        ).strip().strip("/")
        i23d_model = (
            self._explicit_i23d_model
            or os.getenv("POLYGEN_REMOTE_I23D_MODEL", DEFAULT_I23D_MODEL)
        ).strip().strip("/")
        if not t2i_model or not i23d_model:
            raise RemoteProviderConfigError("Remote model identifiers must be non-empty.")

        texture_size = (
            self._explicit_texture_size
            if self._explicit_texture_size is not None
            else _parse_int_env("POLYGEN_REMOTE_TEXTURE_SIZE", DEFAULT_TEXTURE_SIZE, min_val=512, max_val=2048)
        )
        if texture_size not in _VALID_TEXTURE_SIZES:
            raise RemoteProviderConfigError(
                f"POLYGEN_REMOTE_TEXTURE_SIZE must be one of {sorted(_VALID_TEXTURE_SIZES)}."
            )

        timeout_s = (
            float(self._explicit_timeout)
            if self._explicit_timeout is not None
            else _parse_float_env("POLYGEN_REMOTE_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS, min_val=5.0, max_val=600.0)
        )
        poll_s = (
            float(self._explicit_poll_interval)
            if self._explicit_poll_interval is not None
            else _parse_float_env("POLYGEN_REMOTE_POLL_INTERVAL_SECONDS", DEFAULT_POLL_INTERVAL_SECONDS, min_val=0.0, max_val=30.0)
        )
        max_bytes = (
            int(self._explicit_max_glb_bytes)
            if self._explicit_max_glb_bytes is not None
            else _parse_int_env("POLYGEN_REMOTE_MAX_GLB_BYTES", DEFAULT_MAX_GLB_BYTES, min_val=1024, max_val=500 * 1024 * 1024)
        )

        ss_guidance = (
            float(self._explicit_ss_guidance)
            if self._explicit_ss_guidance is not None
            else _parse_float_env("POLYGEN_REMOTE_SS_GUIDANCE", 7.5, min_val=0.0, max_val=10.0)
        )
        ss_steps = (
            int(self._explicit_ss_steps)
            if self._explicit_ss_steps is not None
            else _parse_int_env("POLYGEN_REMOTE_SS_STEPS", 12, min_val=1, max_val=50)
        )
        slat_guidance = (
            float(self._explicit_slat_guidance)
            if self._explicit_slat_guidance is not None
            else _parse_float_env("POLYGEN_REMOTE_SLAT_GUIDANCE", 3.0, min_val=0.0, max_val=10.0)
        )
        slat_steps = (
            int(self._explicit_slat_steps)
            if self._explicit_slat_steps is not None
            else _parse_int_env("POLYGEN_REMOTE_SLAT_STEPS", 12, min_val=1, max_val=50)
        )
        mesh_simplify = (
            float(self._explicit_mesh_simplify)
            if self._explicit_mesh_simplify is not None
            else _parse_float_env("POLYGEN_REMOTE_MESH_SIMPLIFY", 0.95, min_val=0.90, max_val=0.98)
        )

        return {
            "api_key": api_key,
            "t2i_model": t2i_model,
            "i23d_model": i23d_model,
            "texture_size": texture_size,
            "timeout_seconds": timeout_s,
            "poll_interval_seconds": poll_s,
            "max_glb_bytes": max_bytes,
            "ss_guidance_strength": ss_guidance,
            "ss_sampling_steps": ss_steps,
            "slat_guidance_strength": slat_guidance,
            "slat_sampling_steps": slat_steps,
            "mesh_simplify": mesh_simplify,
        }

    def is_configured(self) -> bool:
        try:
            self._resolve_config()
            return True
        except RemoteProviderConfigError:
            return False

    def validate_configuration(self) -> None:
        self._resolve_config()

    def _emit_stage(
        self,
        on_stage: StageCallback | None,
        stage: str,
        message: str,
        request_id: str | None = None,
    ) -> None:
        if on_stage is not None:
            on_stage(RemoteGenerationStage(stage=stage, message=message, request_id=request_id))

    def _raise_for_status(self, response: httpx.Response, api_key: str, context: str) -> None:
        status = response.status_code
        if 200 <= status < 300:
            return
        if status in (401, 403):
            raise RemoteProviderResponseError(
                f"Remote provider authentication failed during {context} (HTTP {status})."
            )
        if status == 429:
            raise RemoteProviderResponseError(
                f"Remote provider rate limit exceeded during {context} (HTTP 429). Please retry later."
            )
        detail = ""
        try:
            payload = response.json()
            if isinstance(payload, dict) and payload.get("detail"):
                detail = str(payload["detail"])
        except Exception:
            detail = response.text[:200]
        detail = redact_secret(detail, api_key).strip()
        suffix = f": {detail}" if detail else ""
        raise RemoteProviderResponseError(
            f"Remote provider error during {context} (HTTP {status}){suffix}"
        )

    def _cancel_best_effort(
        self,
        client: httpx.Client,
        cancel_url: str | None,
        headers: dict[str, str],
        api_key: str,
    ) -> None:
        if not cancel_url:
            return
        try:
            safe_cancel = validate_remote_url(cancel_url, _ALLOWED_QUEUE_HOSTS, label="Cancel URL")
            client.put(safe_cancel, headers=headers, timeout=10.0)
        except Exception as exc:
            logger.warning(
                "Best-effort remote cancel failed: %s",
                redact_secret(str(exc), api_key),
            )

    def _run_queue_job(
        self,
        client: httpx.Client,
        *,
        model_id: str,
        payload: dict[str, Any],
        headers: dict[str, str],
        api_key: str,
        stage_label: str,
        deadline: float,
        poll_interval_s: float,
        on_stage: StageCallback | None,
        should_cancel: CancelCheck | None,
    ) -> tuple[str, dict[str, Any]]:
        submit_url = validate_remote_url(
            f"{FAL_QUEUE_BASE_URL}/{model_id}",
            _ALLOWED_QUEUE_HOSTS,
            label="Submit URL",
        )
        if should_cancel and should_cancel():
            raise RemoteProviderError(f"Remote generation cancelled before {stage_label}.")

        remaining = deadline - self._monotonic()
        if remaining <= 0:
            raise RemoteProviderTimeoutError(
                f"Remote generation timed out before {stage_label}."
            )

        try:
            submit_resp = client.post(
                submit_url,
                headers=headers,
                json=payload,
                timeout=min(30.0, remaining),
            )
        except httpx.TimeoutException as exc:
            raise RemoteProviderTimeoutError(
                f"Remote provider submission timed out during {stage_label}."
            ) from exc
        except httpx.HTTPError as exc:
            raise RemoteProviderResponseError(
                f"Network error submitting {stage_label}: {redact_secret(str(exc), api_key)}"
            ) from exc

        self._raise_for_status(submit_resp, api_key, f"{stage_label} submit")
        try:
            submit_data = submit_resp.json()
        except ValueError as exc:
            raise RemoteProviderResponseError(
                f"Invalid JSON returned from {stage_label} submit."
            ) from exc

        request_id = str(submit_data.get("request_id") or "").strip()
        status_url = submit_data.get("status_url")
        response_url = submit_data.get("response_url")
        cancel_url = submit_data.get("cancel_url")

        if not request_id or not status_url or not response_url:
            raise RemoteProviderResponseError(
                f"Remote provider {stage_label} submit response missing request tracking URLs."
            )

        safe_status_url = validate_remote_url(status_url, _ALLOWED_QUEUE_HOSTS, label="Status URL")
        safe_response_url = validate_remote_url(response_url, _ALLOWED_QUEUE_HOSTS, label="Response URL")
        if cancel_url:
            cancel_url = validate_remote_url(cancel_url, _ALLOWED_QUEUE_HOSTS, label="Cancel URL")

        while True:
            if should_cancel and should_cancel():
                self._cancel_best_effort(client, cancel_url, headers, api_key)
                raise RemoteProviderError(f"Remote generation cancelled during {stage_label}.")

            remaining = deadline - self._monotonic()
            if remaining <= 0:
                self._cancel_best_effort(client, cancel_url, headers, api_key)
                raise RemoteProviderTimeoutError(
                    f"Remote generation timed out during {stage_label}."
                )

            try:
                status_resp = client.get(
                    safe_status_url,
                    headers=headers,
                    timeout=min(20.0, remaining),
                )
            except httpx.TimeoutException as exc:
                self._cancel_best_effort(client, cancel_url, headers, api_key)
                raise RemoteProviderTimeoutError(
                    f"Status polling timed out during {stage_label}."
                ) from exc
            except httpx.HTTPError as exc:
                raise RemoteProviderResponseError(
                    f"Network error polling {stage_label}: {redact_secret(str(exc), api_key)}"
                ) from exc

            self._raise_for_status(status_resp, api_key, f"{stage_label} status")
            try:
                status_data = status_resp.json()
            except ValueError as exc:
                raise RemoteProviderResponseError(
                    f"Invalid JSON returned while polling {stage_label}."
                ) from exc

            remote_status = str(status_data.get("status") or "").upper()
            if remote_status == "COMPLETED":
                break
            if remote_status in {"FAILED", "ERROR", "CANCELLED"}:
                err_detail = redact_secret(str(status_data.get("error") or ""), api_key).strip()
                suffix = f": {err_detail}" if err_detail else ""
                raise RemoteProviderResponseError(
                    f"Remote {stage_label} ended with status {remote_status}{suffix}"
                )
            if remote_status == "IN_QUEUE":
                qpos = status_data.get("queue_position")
                msg = (
                    f"{stage_label}: waiting in queue (position {qpos})"
                    if isinstance(qpos, int)
                    else f"{stage_label}: waiting in queue"
                )
                self._emit_stage(on_stage, stage_label, msg, request_id)
            elif remote_status == "IN_PROGRESS":
                self._emit_stage(on_stage, stage_label, f"{stage_label}: running on remote GPU", request_id)

            sleep_for = min(poll_interval_s, max(0.0, deadline - self._monotonic()))
            if sleep_for > 0:
                self._sleep(sleep_for)

        remaining = deadline - self._monotonic()
        if remaining <= 0:
            raise RemoteProviderTimeoutError(
                f"Remote generation timed out fetching {stage_label} result."
            )

        try:
            result_resp = client.get(
                safe_response_url,
                headers=headers,
                timeout=min(30.0, remaining),
            )
        except httpx.TimeoutException as exc:
            raise RemoteProviderTimeoutError(
                f"Fetching result timed out during {stage_label}."
            ) from exc
        except httpx.HTTPError as exc:
            raise RemoteProviderResponseError(
                f"Network error fetching {stage_label} result: {redact_secret(str(exc), api_key)}"
            ) from exc

        self._raise_for_status(result_resp, api_key, f"{stage_label} result")
        try:
            result_data = result_resp.json()
        except ValueError as exc:
            raise RemoteProviderResponseError(
                f"Invalid JSON result returned from {stage_label}."
            ) from exc
        if not isinstance(result_data, dict):
            raise RemoteProviderResponseError(
                f"Unexpected result format returned from {stage_label}."
            )
        return request_id, result_data

    def _download_glb(
        self,
        client: httpx.Client,
        *,
        url: str,
        output_path: Path,
        max_bytes: int,
        api_key: str,
        deadline: float,
    ) -> int:
        safe_url = validate_remote_url(url, _ALLOWED_MEDIA_HOSTS, label="GLB download URL")
        remaining = deadline - self._monotonic()
        if remaining <= 0:
            raise RemoteProviderTimeoutError("Remote generation timed out before GLB download.")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = output_path.with_suffix(".glb.part")
        total = 0
        header_buf = bytearray()

        try:
            with client.stream("GET", safe_url, timeout=min(60.0, remaining)) as resp:
                self._raise_for_status(resp, api_key, "GLB download")
                content_length = resp.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise RemoteProviderResponseError(
                        "Downloaded GLB file exceeds maximum allowed size."
                    )

                with temp_path.open("wb") as handle:
                    for chunk in resp.iter_bytes():
                        if not chunk:
                            continue
                        total += len(chunk)
                        if total > max_bytes:
                            raise RemoteProviderResponseError(
                                "Downloaded GLB file exceeds maximum allowed size."
                            )
                        if len(header_buf) < 20:
                            need = 20 - len(header_buf)
                            header_buf.extend(chunk[:need])
                        handle.write(chunk)

            _check_glb_header_bytes(bytes(header_buf))
            temp_path.replace(output_path)
            return total
        except httpx.TimeoutException as exc:
            raise RemoteProviderTimeoutError("Timed out downloading generated GLB file.") from exc
        except httpx.HTTPError as exc:
            raise RemoteProviderResponseError(
                f"Network error downloading GLB: {redact_secret(str(exc), api_key)}"
            ) from exc
        finally:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

    def generate_glb(
        self,
        prompt: str,
        output_path: Path,
        *,
        on_stage: StageCallback | None = None,
        should_cancel: CancelCheck | None = None,
    ) -> RemoteGenerationResult:
        cfg = self._resolve_config()
        api_key = cfg["api_key"]
        headers = {
            "Authorization": f"Key {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        deadline = self._monotonic() + cfg["timeout_seconds"]
        stage_timings: dict[str, float] = {}
        request_ids: dict[str, str] = {}

        owns_client = self._http_client is None
        client = self._http_client or httpx.Client(follow_redirects=False)
        try:
            # Stage 1: Text -> Reference Image (FLUX.1 [schnell])
            t0 = self._monotonic()
            self._emit_stage(on_stage, "text_to_image", "Generating studio reference image via fal.ai")
            t2i_payload = {
                "prompt": _build_studio_prompt(prompt),
                "image_size": "square_hd",
                "num_inference_steps": 4,
                "num_images": 1,
            }
            t2i_req_id, t2i_result = self._run_queue_job(
                client,
                model_id=cfg["t2i_model"],
                payload=t2i_payload,
                headers=headers,
                api_key=api_key,
                stage_label="text_to_image",
                deadline=deadline,
                poll_interval_s=cfg["poll_interval_seconds"],
                on_stage=on_stage,
                should_cancel=should_cancel,
            )
            request_ids["text_to_image"] = t2i_req_id
            stage_timings["text_to_image_ms"] = (self._monotonic() - t0) * 1000.0

            images = t2i_result.get("images")
            if not isinstance(images, list) or not images or not isinstance(images[0], dict):
                raise RemoteProviderResponseError(
                    "Reference image generation returned no usable image."
                )
            image_url = validate_remote_url(
                str(images[0].get("url") or ""),
                _ALLOWED_MEDIA_HOSTS,
                label="Reference image URL",
            )

            # Stage 2: Reference Image -> 3D GLB (TRELLIS)
            t1 = self._monotonic()
            self._emit_stage(on_stage, "image_to_3d", "Reconstructing 3D mesh via TRELLIS")
            i23d_payload = {
                "image_url": image_url,
                "ss_guidance_strength": cfg["ss_guidance_strength"],
                "ss_sampling_steps": cfg["ss_sampling_steps"],
                "slat_guidance_strength": cfg["slat_guidance_strength"],
                "slat_sampling_steps": cfg["slat_sampling_steps"],
                "mesh_simplify": cfg["mesh_simplify"],
                "texture_size": cfg["texture_size"],
            }
            i23d_req_id, i23d_result = self._run_queue_job(
                client,
                model_id=cfg["i23d_model"],
                payload=i23d_payload,
                headers=headers,
                api_key=api_key,
                stage_label="image_to_3d",
                deadline=deadline,
                poll_interval_s=cfg["poll_interval_seconds"],
                on_stage=on_stage,
                should_cancel=should_cancel,
            )
            request_ids["image_to_3d"] = i23d_req_id
            stage_timings["image_to_3d_ms"] = (self._monotonic() - t1) * 1000.0

            model_mesh = i23d_result.get("model_mesh")
            if not isinstance(model_mesh, dict) or not model_mesh.get("url"):
                raise RemoteProviderResponseError(
                    "3D reconstruction response did not include a model_mesh GLB URL."
                )

            # Stage 3: Download & persist GLB locally on server
            t2 = self._monotonic()
            self._emit_stage(on_stage, "download_glb", "Downloading and verifying generated GLB")
            size_bytes = self._download_glb(
                client,
                url=str(model_mesh["url"]),
                output_path=Path(output_path),
                max_bytes=cfg["max_glb_bytes"],
                api_key=api_key,
                deadline=deadline,
            )
            stage_timings["download_glb_ms"] = (self._monotonic() - t2) * 1000.0

            return RemoteGenerationResult(
                glb_path=Path(output_path),
                provider=self.provider_name,
                models_used=(cfg["t2i_model"], cfg["i23d_model"]),
                file_size_bytes=size_bytes,
                stage_timings_ms=stage_timings,
                remote_request_ids=request_ids,
            )
        finally:
            if owns_client:
                client.close()
