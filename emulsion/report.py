# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""In-memory execution diagnostics with explicitly opt-in local JSON persistence."""
from __future__ import annotations

import json
import os
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .controls import CONTROL_SCALE_VERSION
from .version import __version__

LCS_REPORT_SCHEMA = "LCS_REPORT@1.3.0"


REPORT_WRITE_ENV = "ZUANFILM_EMULSION_WRITE_REPORTS"
REPORT_DIR_ENV = "ZUANFILM_EMULSION_REPORT_DIR"


def runtime_report_writes_enabled() -> bool:
    """Return True only when the user explicitly opts in with value ``1``."""
    return os.environ.get(REPORT_WRITE_ENV, "").strip() == "1"


def _safe_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _tensor_shape(tensor: Any) -> list[int] | None:
    shape = getattr(tensor, "shape", None)
    if shape is None:
        return None
    try:
        return [int(value) for value in shape]
    except (TypeError, ValueError):
        return None


def describe_spatial_windows(latent_shape: list[int] | tuple[int, ...], patch_size: int, stride: int, *, legacy: bool = False) -> dict[str, Any]:
    """Describe the exact spatial window grid used by the compensation path.

    This mirrors ``patchify_latents`` for the embedded legacy route and
    ``patchify_latents_spatial`` for all geometry-specific routes.
    """
    shape = tuple(int(value) for value in latent_shape)
    if len(shape) == 3:
        batch, channels, height, width, frames = 1, shape[0], shape[1], shape[2], 1
    elif len(shape) == 4:
        batch, channels, height, width = shape
        frames = 1
    elif len(shape) == 5:
        batch, channels, frames, height, width = shape
    else:
        return {"available": False, "reason": f"Unsupported latent rank {len(shape)}", "latent_shape": list(shape)}

    patch_size, stride = int(patch_size), int(stride)
    if legacy:
        grid_h = (height + patch_size - 1) // patch_size
        grid_w = (width + patch_size - 1) // patch_size
        padded_h, padded_w = grid_h * patch_size, grid_w * patch_size
    else:
        if min(height, width) < patch_size:
            return {
                "available": False,
                "reason": "Latent spatial dimensions are smaller than the selected patch size",
                "latent_shape": list(shape),
                "patch_size": patch_size,
                "stride": stride,
            }
        grid_h = ((height - patch_size + stride - 1) // stride) + 1
        grid_w = ((width - patch_size + stride - 1) // stride) + 1
        padded_h = (grid_h - 1) * stride + patch_size
        padded_w = (grid_w - 1) * stride + patch_size

    per_frame = grid_h * grid_w
    return {
        "available": True,
        "latent_shape": list(shape),
        "batch": batch,
        "channels": channels,
        "frames": frames,
        "height": height,
        "width": width,
        "patch_size": patch_size,
        "stride": stride,
        "window_grid": [grid_h, grid_w],
        "windows_per_frame": per_frame,
        "total_windows": batch * frames * per_frame,
        "padded_spatial_shape": [padded_h, padded_w],
        "padding_bottom_right": [padded_h - height, padded_w - width],
        "reconstruction": "legacy_nonoverlap_unpatchify" if legacy else "normalized_overlap_add",
    }


class LCSRuntimeReport:
    """Mutable, JSON-safe report shared by the Zuanfilm Emulsion node and sampler hook."""

    def __init__(self, configuration: dict[str, Any], calibration: dict[str, Any]):
        self._lock = threading.RLock()
        self._artifact_paths: dict[str, Path] = {}
        self._report_id = uuid.uuid4().hex[:12]
        self._data: dict[str, Any] = {
            "schema": LCS_REPORT_SCHEMA,
            "package_version": __version__,
            "status": "configured",
            "configuration": deepcopy(configuration),
            "calibration": deepcopy(calibration),
            "atlas_switch": {
                "used": False,
                "provenance_status": "not_provided",
                "events": [],
            },
            "report_artifacts": {
                "report_id": self._report_id,
                "status": "disabled_by_default",
                "write_enabled": False,
                "write_opt_in_environment_variable": REPORT_WRITE_ENV,
                "write_output_directory_environment_variable": REPORT_DIR_ENV,
                "configuration_snapshot_path": None,
                "final_runtime_report_path": None,
                "configuration_snapshot_status": "disabled_opt_in_required",
                "final_runtime_report_status": "disabled_opt_in_required",
            },
            "runtime": {
                "status": "pending",
                "callback_count": 0,
                "active_step_count": 0,
                "failed_step_count": 0,
                "active_steps": [],
                "skipped_steps": [],
                "latent": {},
                "finite_checks": {},
                "timing_ms": {
                    "process_out": 0.0,
                    "lcs_transform": 0.0,
                    "soft_focus": 0.0,
                    "texture": 0.0,
                    "sharpness": 0.0,
                    "process_in": 0.0,
                    "callback_total": 0.0,
                },
                "errors": [],
            },
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return deepcopy(self._data)

    def to_json(self, *, indent: int = 2) -> str:
        return json.dumps(self.snapshot(), indent=indent, sort_keys=False, ensure_ascii=False, allow_nan=False)

    @staticmethod
    def _default_output_directory() -> Path | None:
        """Resolve the report directory without importing ComfyUI host modules.

        An explicit user path takes precedence. Otherwise use an existing
        ``output`` directory beneath the process working directory, which is
        the normal ComfyUI launch directory. Reporting remains unavailable
        when neither location can be resolved.
        """
        configured = os.environ.get(REPORT_DIR_ENV, "").strip()
        if configured:
            return Path(configured).expanduser()
        candidate = Path.cwd() / "output"
        return candidate if candidate.is_dir() else None

    @staticmethod
    def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporary.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False),
                encoding="utf-8",
            )
            os.replace(temporary, path)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass

    def update_adapter_context(self, name: str, payload: dict[str, Any]) -> None:
        """Merge adapter-specific diagnostics without changing the shared report schema."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Adapter context name must be non-empty text.")
        if not isinstance(payload, dict):
            raise TypeError("Adapter context payload must be a dictionary.")
        with self._lock:
            context = self._data.setdefault("adapter_context", {})
            current = context.setdefault(name, {})
            if not isinstance(current, dict):
                current = {}
                context[name] = current
            current.update(deepcopy(payload))

    def set_atlas_switch_report(self, report: dict[str, Any] | None) -> None:
        """Attach validated switch provenance without altering the LCS_DESC payload."""
        with self._lock:
            if not report:
                self._data["atlas_switch"] = {
                    "used": False,
                    "provenance_status": "not_provided",
                    "events": [],
                }
            else:
                self._data["atlas_switch"] = deepcopy(report)

    def configure_artifacts(self, output_directory: str | Path | None = None) -> dict[str, Any]:
        """Persist report artifacts only after explicit environment opt-in.

        The ComfyUI STRING output remains an in-memory configuration-time
        snapshot. Local JSON files are disabled by default and are written only
        when ``ZUANFILM_EMULSION_WRITE_REPORTS=1`` is set before ComfyUI starts.
        """
        if not runtime_report_writes_enabled():
            with self._lock:
                artifacts = self._data["report_artifacts"]
                artifacts.update({
                    "status": "disabled_by_default",
                    "write_enabled": False,
                    "configuration_snapshot_path": None,
                    "final_runtime_report_path": None,
                    "configuration_snapshot_status": "disabled_opt_in_required",
                    "final_runtime_report_status": "disabled_opt_in_required",
                })
                self._artifact_paths = {}
                return deepcopy(artifacts)

        root = Path(output_directory) if output_directory is not None else self._default_output_directory()
        if root is None:
            with self._lock:
                artifacts = self._data["report_artifacts"]
                artifacts["status"] = "unavailable"
                artifacts["configuration_snapshot_status"] = "unavailable_no_output_directory"
                artifacts["final_runtime_report_status"] = "unavailable_no_output_directory"
                return deepcopy(artifacts)

        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        directory = root / "ZuanfilmEmulsion" / "reports"
        config_path = directory / f"emulsion-{stamp}-{self._report_id}-configuration.json"
        final_path = directory / f"emulsion-{stamp}-{self._report_id}-final.json"
        with self._lock:
            self._artifact_paths = {"configuration": config_path, "final": final_path}
            artifacts = self._data["report_artifacts"]
            artifacts.update({
                "status": "configured",
                "write_enabled": True,
                "configuration_snapshot_path": str(config_path),
                "final_runtime_report_path": str(final_path),
                "configuration_snapshot_status": "writing",
                "final_runtime_report_status": "pending_sampler_callback",
                "finalization_boundary": "terminal_post_cfg_callback",
            })
            payload = deepcopy(self._data)
        try:
            self._atomic_write_json(config_path, payload)
            with self._lock:
                self._data["report_artifacts"]["configuration_snapshot_status"] = "written"
                self._data["report_artifacts"]["status"] = "ready"
                completed_payload = deepcopy(self._data)
            self._atomic_write_json(config_path, completed_payload)
        except Exception as exc:  # Diagnostics must never break image generation.
            with self._lock:
                self._data["report_artifacts"]["configuration_snapshot_status"] = "write_failed"
                self._data["report_artifacts"]["write_error"] = f"{type(exc).__name__}: {exc}"
                self._data["report_artifacts"]["status"] = "partial"
        return self.snapshot()["report_artifacts"]

    def _persist_final_report(self) -> None:
        path = self._artifact_paths.get("final")
        if path is None:
            return
        try:
            with self._lock:
                self._data["report_artifacts"]["final_runtime_report_status"] = "written"
                payload = deepcopy(self._data)
            self._atomic_write_json(path, payload)
        except Exception as exc:  # Diagnostics must never break image generation.
            with self._lock:
                self._data["report_artifacts"]["final_runtime_report_status"] = "write_failed"
                self._data["report_artifacts"]["write_error"] = f"{type(exc).__name__}: {exc}"

    def record_callback(self, step_index: int | None, denoised: Any, *, schedule_length: int | None = None) -> None:
        with self._lock:
            runtime = self._data["runtime"]
            runtime["callback_count"] += 1
            runtime["last_observed_step"] = step_index
            runtime["last_schedule_length"] = schedule_length
            shape = _tensor_shape(denoised)
            if shape is not None:
                runtime["latent"]["denoised_shape"] = shape
                runtime["latent"]["dtype"] = str(getattr(denoised, "dtype", "unknown"))
                runtime["latent"]["device"] = str(getattr(denoised, "device", "unknown"))

    def record_skipped_step(self, step_index: int | None, reason: str) -> None:
        with self._lock:
            runtime = self._data["runtime"]
            if runtime["status"] == "pending":
                runtime["status"] = "observing"
            runtime["skipped_steps"].append({"step": step_index, "reason": str(reason)})

    def record_latent_context(
        self,
        *,
        step_index: int,
        raw_latents: Any,
        active_model: Any,
        latent_format: Any,
        window_layout: dict[str, Any] | None,
    ) -> None:
        """Record the decoded latent geometry before compensation can fail."""
        with self._lock:
            runtime = self._data["runtime"]
            runtime["current_stage"] = "lcs_transform_pending"
            runtime["last_step"] = int(step_index)
            runtime["latent"].update({
                "raw_shape": _tensor_shape(raw_latents),
                "raw_dtype": str(getattr(raw_latents, "dtype", "unknown")),
                "raw_device": str(getattr(raw_latents, "device", "unknown")),
                "latent_format": latent_format.__class__.__name__ if latent_format is not None else None,
                "model_patcher_class": active_model.__class__.__name__ if active_model is not None else None,
                "model_class": getattr(getattr(active_model, "model", None), "__class__", type(None)).__name__,
            })
            if window_layout is not None:
                runtime["window_layout"] = deepcopy(window_layout)

    def record_failed_step(
        self,
        *,
        step_index: int,
        stage: str,
        raw_latents: Any,
        window_layout: dict[str, Any] | None,
        finite_checks: dict[str, bool | None],
        timing_ms: dict[str, float],
    ) -> None:
        """Preserve partial geometry/finite/timing telemetry for a failed step."""
        with self._lock:
            runtime = self._data["runtime"]
            runtime["failed_step_count"] += 1
            runtime["last_step"] = int(step_index)
            runtime["failed_stage"] = str(stage)
            if raw_latents is not None:
                runtime["latent"].update({
                    "raw_shape": _tensor_shape(raw_latents),
                    "raw_dtype": str(getattr(raw_latents, "dtype", "unknown")),
                    "raw_device": str(getattr(raw_latents, "device", "unknown")),
                })
            if window_layout is not None:
                runtime["window_layout"] = deepcopy(window_layout)
            runtime["finite_checks"].update({key: (bool(value) if value is not None else None) for key, value in finite_checks.items()})
            for key, value in timing_ms.items():
                runtime["timing_ms"][key] = float(runtime["timing_ms"].get(key, 0.0)) + float(value)

    def record_active_step(
        self,
        *,
        step_index: int,
        raw_latents: Any,
        active_model: Any,
        latent_format: Any,
        window_layout: dict[str, Any] | None,
        finite_checks: dict[str, bool | None],
        timing_ms: dict[str, float],
    ) -> None:
        with self._lock:
            runtime = self._data["runtime"]
            runtime["status"] = "running"
            runtime["active_step_count"] += 1
            if step_index not in runtime["active_steps"]:
                runtime["active_steps"].append(int(step_index))
            runtime["latent"].update({
                "raw_shape": _tensor_shape(raw_latents),
                "raw_dtype": str(getattr(raw_latents, "dtype", "unknown")),
                "raw_device": str(getattr(raw_latents, "device", "unknown")),
                "latent_format": latent_format.__class__.__name__ if latent_format is not None else None,
                "model_patcher_class": active_model.__class__.__name__ if active_model is not None else None,
                "model_class": getattr(getattr(active_model, "model", None), "__class__", type(None)).__name__,
            })
            if window_layout is not None:
                runtime["window_layout"] = deepcopy(window_layout)
            runtime["finite_checks"].update({key: (bool(value) if value is not None else None) for key, value in finite_checks.items()})
            for key, value in timing_ms.items():
                runtime["timing_ms"][key] = float(runtime["timing_ms"].get(key, 0.0)) + float(value)
            runtime["last_step"] = int(step_index)
            runtime["current_stage"] = "callback_transform_complete"
            self._data["status"] = "running"

    def record_error(self, *, step_index: int | None, stage: str, error: BaseException) -> None:
        with self._lock:
            runtime = self._data["runtime"]
            runtime["status"] = "error"
            runtime["errors"].append({
                "step": step_index,
                "stage": str(stage),
                "type": error.__class__.__name__,
                "message": str(error),
            })
            self._data["status"] = "error"

    def finalize(self, *, reason: str = "terminal_sampler_callback") -> dict[str, Any]:
        with self._lock:
            runtime = self._data["runtime"]
            if runtime["status"] == "pending":
                runtime["status"] = "not_observed"
            elif runtime["status"] == "observing":
                runtime["status"] = "no_active_steps_observed"
            elif runtime["status"] == "running":
                runtime["status"] = "complete"
            if self._data["status"] not in ("error", "bypassed", "passthrough"):
                self._data["status"] = runtime["status"]
            runtime["finalized"] = True
            runtime["finalized_at_utc"] = datetime.now(timezone.utc).isoformat()
            runtime["finalization_reason"] = str(reason)
            runtime["final_report_boundary"] = "terminal_post_cfg_callback_observed"
            if self._artifact_paths.get("final") is not None:
                self._data["report_artifacts"]["final_runtime_report_status"] = "writing"
            snapshot = deepcopy(self._data)
        self._persist_final_report()
        return self.snapshot()

    def set_status(self, status: str, *, runtime_status: str | None = None) -> None:
        with self._lock:
            self._data["status"] = str(status)
            if runtime_status is not None:
                self._data["runtime"]["status"] = str(runtime_status)


def make_lcs_runtime_report(
    *,
    profile: Any,
    mode: str,
    film_stock: str,
    film_strength: float,
    effective_film_strength: float | None = None,
    film_strength_ceiling: float = 2.0,
    contrast: float,
    exposure: float | None = None,
    saturation: float = 1.0,
    temperature: float = 0.0,
    tint: float = 0.0,
    sharpness: float = 0.0,
    soft_focus: float = 0.0,
    texture: float = 0.0,
    sharpness_profile: Any,
    start_step: int,
    end_step: int,
    geometry: Any,
    anti_ai_lcs_strength: float,
    compensation_active: bool,
    emulsion_active: bool,
    model: Any,
    vae: Any | None = None,
    ui_controls: dict[str, float] | None = None,
    control_scale_version: int = CONTROL_SCALE_VERSION,
    brightness: float | None = None,
    cache_mode: str = "use_cache",
    calibration_metadata: dict[str, Any] | None = None,
    negative_soft_focus_gain_authorized: bool = False,
) -> LCSRuntimeReport:
    if exposure is None:
        exposure = 0.0 if brightness is None else brightness
    bundle = getattr(profile, "compensation_profile", None)
    compensation_subprofiles: dict[str, Any] = {}
    if bundle is not None:
        for patch_size, subprofile in sorted(bundle.profiles.items()):
            compensation_subprofiles[str(int(patch_size))] = {
                "basis_shape": [int(value) for value in subprofile.basis.shape],
                "feature_dimension": int(subprofile.basis.shape[0]),
                "latent_channels": int(subprofile.latent_channels),
                "sample_count": int(subprofile.sample_count),
                "image_size": int(subprofile.image_size),
                "heldout_color_reconstruction_error": float(subprofile.heldout_color_reconstruction_error),
                "heldout_relative_projection_residual": float(subprofile.heldout_color_reconstruction_error),
                "metric_scope": "held_out_3d_lcs_subspace_projection_residual_not_decoded_image_error",
                "orthogonal_residual_policy": "preserved_not_reconstructed",
                "calibration_method": str(subprofile.calibration_method),
            }

    legacy_path = bool(getattr(geometry, "legacy_embedded_path", False))
    if not compensation_active:
        execution_path = "bypassed_strength_zero" if anti_ai_lcs_strength == 0.0 else "not_applicable"
        selected_profile_source = None
    elif legacy_path:
        execution_path = "legacy_embedded_2x2"
        selected_profile_source = "canonical_lcs_profile"
    else:
        execution_path = "spatial_delta_normalized_overlap_add"
        selected_profile_source = "bundled_compensation_subprofile"

    if bundle is not None and not legacy_path:
        selected = bundle.profiles.get(int(geometry.patch_size))
    else:
        selected = profile if legacy_path else None

    configuration = {
        "mode": str(mode),
        "film_stock": str(film_stock),
        "film_strength": float(film_strength),
        "film_response_strength": {
            "requested_multiplier": float(film_strength),
            "applied_multiplier": float(
                film_strength if effective_film_strength is None else effective_film_strength
            ),
            "preset_ceiling_multiplier": float(film_strength_ceiling),
            "limited_by_preset": bool(
                (film_strength if effective_film_strength is None else effective_film_strength)
                < float(film_strength) - 1e-8
            ),
        },
        "cache_mode": str(cache_mode),
        "control_scale_version": int(control_scale_version),
        "ui_controls": {key: float(value) for key, value in (ui_controls or {}).items()},
        "manual_controls": {
            "contrast": float(contrast),
            "exposure": float(exposure),
            "saturation": float(saturation),
            "temperature": float(temperature),
            "tint": float(tint),
            "soft_focus": float(soft_focus),
            "texture": float(texture),
            # Retained as a legacy diagnostic field. New reports use the
            # independent Soft Focus and Texture values above.
            "sharpness": float(sharpness),
        },
        "sampling_window": {"start_step": int(start_step), "end_step": int(end_step)},
        "anti_ai_lcs": {
            "strength": float(anti_ai_lcs_strength),
            "active": bool(compensation_active),
            "execution_path": execution_path,
        },
        "lcs_vae_space": {
            "key": str(geometry.key),
            "label": str(geometry.label),
            "patch_size": int(geometry.patch_size),
            "stride": int(geometry.stride),
            "overlap": int(geometry.stride) < int(geometry.patch_size),
            "legacy_embedded_path": legacy_path,
        },
        "film_transform": {
            "patch_size": int(profile.patch_size),
            "stride": 1,
            "overlap": True,
            "statistics": "coverage_corrected_window_weighted",
            "reconstruction": "normalized_lcs_correction_overlap_add",
            "orthogonal_residual_policy": "source_latent_preserved_not_folded",
            "independent_of_anti_ai_geometry": True,
        },
        "model_patcher_class": model.__class__.__name__ if model is not None else None,
        # Keep the historic field for report compatibility; it now means the
        # internally managed profile is available, not that a cable is connected.
        "sharpness_calibration_connected": sharpness_profile is not None,
        "sharpness_calibration_managed": True,
        "sharpness_profile_available": sharpness_profile is not None,
        "sharpness_calibration_status": (
            (calibration_metadata or {}).get("sharpness_profile", {}).get("status")
            if isinstance((calibration_metadata or {}).get("sharpness_profile", {}), dict)
            else None
        ),
        "sharpness_active": bool(
            (float(soft_focus) != 0.0 or float(texture) != 0.0 or float(sharpness) != 0.0)
            and sharpness_profile is not None
        ),
        "soft_focus_active": bool(float(soft_focus) != 0.0 and sharpness_profile is not None),
        "texture_active": bool(float(texture) != 0.0 and sharpness_profile is not None),
        "soft_focus_strength": float(soft_focus),
        "texture_strength": float(texture),
        "sharpness_profile_schema": getattr(sharpness_profile, "profile_schema", None),
        "sharpness_microdetail_reconstruction": (
            (calibration_metadata or {}).get("sharpness_profile", {}).get("microdetail_reconstruction")
            if isinstance((calibration_metadata or {}).get("sharpness_profile", {}), dict)
            else None
        ),
        "sharpness_tonal_compensation": (
            sharpness_profile.tonal_compensation.summary()
            if sharpness_profile is not None and hasattr(sharpness_profile, "tonal_compensation") else None
        ),
        "emulsion_response_active": bool(emulsion_active),
    }
    if float(soft_focus) > 0.0 and sharpness_profile is not None:
        configured_qwen_gain = 8.0
        tonal_profile = getattr(sharpness_profile, "tonal_compensation", None)
        tonal_strengths = [
            float(value) for value in getattr(tonal_profile, "soft_strengths", ())
        ]
        configuration["negative_soft_focus_runtime"] = {
            "mode": "experimental_vae_gated_gain" if negative_soft_focus_gain_authorized else "original_gain_fallback",
            "qwen_image_2_1": {
                "configured_gain": configured_qwen_gain,
                "runtime_adapter_required": "QwenImage21",
                "vae_fingerprint_required": "720bc47b46da9133",
                "response_record_authorized": bool(negative_soft_focus_gain_authorized),
                "production_accepted": False,
            },
            "all_other_vaes_gain": 1.0,
            "tonal_compensation": {
                "application": "uniform_per_source_frame",
                "lookup_uses_effective_displacement_strength": True,
                "calibrated_internal_strengths": tonal_strengths,
                "lookup_clamps_to_maximum_calibrated_knot": True,
                "full_8x_effective_strength_tonal_calibration": False,
                "coefficient_bound": 0.05,
                "status": "experimental_preview_only",
            },
            "note": (
                "The 8x Qwen-only gain is a host visual-validation experiment. "
                "The existing tonal response table is not extrapolated; its lookup "
                "clamps to the strongest persisted calibrated knot. Full 8x tonal "
                "response and production photographic acceptance remain pending."
            ),
        }
    runtime_vae_identity = None
    if vae is not None:
        bound_check = getattr(profile, "is_bound_to_runtime_vae", None)
        try:
            profile_bound_to_same_object = bool(bound_check(vae)) if callable(bound_check) else None
        except Exception:
            profile_bound_to_same_object = None
        runtime_vae_identity = {
            # Python object ids are intentionally scoped to this process/prompt.
            # They establish object identity across nodes in one ComfyUI graph;
            # they are not persistent hardware or checkpoint identifiers.
            "python_object_id": int(id(vae)),
            "python_object_id_hex": hex(id(vae)),
            "object_class": f"{vae.__class__.__module__}.{vae.__class__.__qualname__}",
            "profile_bound_to_same_object": profile_bound_to_same_object,
            "identity_scope": "same_process_same_prompt_only",
        }

    calibration = {
        "profile_schema": str(profile.profile_schema),
        "vae_fingerprint": str(profile.vae_fingerprint),
        "runtime_vae_identity": runtime_vae_identity, 
        "latent_channels": int(profile.latent_channels),
        "canonical_film_profile": {
            "patch_size": int(profile.patch_size),
            "basis_shape": [int(value) for value in profile.basis.shape],
            "feature_dimension": int(profile.basis.shape[0]),
            "sample_count": int(profile.sample_count),
            "image_size": int(profile.image_size),
            "heldout_color_reconstruction_error": float(profile.heldout_color_reconstruction_error),
            "color_geometry_diagnostics": profile.summary()["color_geometry_diagnostics"],
            "calibration_method": str(profile.calibration_method),
        },
        "compensation_bundle": None if bundle is None else {
            "schema": str(bundle.profile_schema),
            "vae_fingerprint": str(bundle.vae_fingerprint),
            "latent_channels": int(bundle.latent_channels),
            "available_patch_sizes": sorted(int(value) for value in bundle.profiles),
            "subprofiles": compensation_subprofiles,
        },
        "selected_compensation_basis": (
            {
                "source": selected_profile_source,
                "patch_size": int(selected.patch_size),
                "basis_shape": [int(value) for value in selected.basis.shape],
                "feature_dimension": int(selected.basis.shape[0]),
                "sample_count": int(selected.sample_count),
                "heldout_color_reconstruction_error": float(selected.heldout_color_reconstruction_error),
                "heldout_relative_projection_residual": float(selected.heldout_color_reconstruction_error),
                "metric_scope": "held_out_3d_lcs_subspace_projection_residual_not_decoded_image_error",
                "orthogonal_residual_policy": "preserved_not_reconstructed",
            }
            if selected is not None else {
                "source": selected_profile_source,
                "patch_size": int(geometry.patch_size),
                "expected_feature_dimension": int(profile.latent_channels) * int(geometry.patch_size) ** 2,
                "available": False,
            }
        ),
        "sharpness_profile": (
            sharpness_profile.summary()
            if callable(getattr(sharpness_profile, "summary", None)) else None
        ),
    }
    if calibration_metadata is not None:
        calibration["orchestration"] = calibration_metadata
    return LCSRuntimeReport(configuration, calibration)
