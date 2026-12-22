# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""VAE-native sharpness calibration and color-orthogonal latent intervention.

The calibration uses a sinusoidal-grating/PCA strategy with dynamic patch
dimensions and a profile contract tied to the active VAE and color profile.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
import hashlib
import inspect
import math
import logging
import time
from typing import Iterable

import torch
import torch.nn.functional as F

from .contracts import LCSProfile, PATCH_SIZE
from .vae_bridge import (
    decode_latents, encode_images, inspect_vae_capabilities, mean_per_source_sample, pool_latent_windows,
)
from .console_rain import emit_calibration_rain, deduplicate_dynamic_vram_during_calibration
from .patches import (
    patchify_latents,
    patchify_latents_spatial, unpatchify_latents_spatial,
)

SHARPNESS_PROFILE_SCHEMA = "LCS_SHARPNESS_PROFILE@13.0.0"
TONAL_COMPENSATION_SCHEMA = "LCS_TONAL_COMPENSATION@1.3.0"
TONAL_COMPENSATION_TONES = (0.002, 0.005, 0.010, 0.020, 0.035, 0.050, 0.075, 0.100, 0.150, 0.220, 0.350, 0.500, 0.700, 0.850, 0.950, 0.990)
TONAL_COMPENSATION_STRENGTHS = (1.0, 2.5, 5.0, 10.0)
TONAL_COMPENSATION_CANDIDATES = (-0.05, 0.0, 0.05)
TONAL_COMPENSATION_FALLBACK_CANDIDATES = (-0.02, 0.02)
TONAL_COMPENSATION_REFINEMENT_STEPS = 2
TONAL_COMPENSATION_MAX = 0.05
TONAL_GEOMETRY_FALLBACK_MAX = 0.005
TONAL_RUNTIME_LOOKUP_POLICY = "safe_measured_support_envelope_v1"
POSITIVE_DETAIL_GAIN_MAX = 2.60  # 2x the 0.6.16-alpha positive-response ceiling.
POSITIVE_DETAIL_GAIN_EXPONENT = 1.10
SHARPNESS_BAND_NAMES = ("microtexture", "fine_detail", "medium_structure")
SHARPNESS_BAND_FREQUENCIES = ((8.0, 10.0, 12.0), (4.0, 5.0, 6.0), (1.0, 2.0, 3.0))
SHARPNESS_BAND_GAIN_WEIGHTS = (0.30, 0.50, 0.20)
MICRODETAIL_BOOST_MAX = 1.15
MICRODETAIL_BOOST_START = 0.72
MICRODETAIL_RECONSTRUCTION_TARGET_RATIO = 1.10
SOFT_LIGHTNESS_RETENTION_TARGET = 0.97
SOFT_LIGHTNESS_RETENTION_MINIMUM = 0.90
TONAL_COMPENSATION_MIN_RETENTION = SOFT_LIGHTNESS_RETENTION_MINIMUM
SOFT_LIGHTNESS_CALIBRATION_STRENGTH = -10.0
SOFT_LIGHTNESS_PROBE_EPSILON = 0.005
SOFT_LIGHTNESS_COMPENSATION_MAX = 0.05
# Temporary host-visual-validation exception. This exact VAE fingerprint and
# latent-format adapter were observed together on the user's Qwen Image 2.1
# host. All other adapters and VAE identities retain the original 1x path.
QWEN_IMAGE_21_VAE_FINGERPRINT = "720bc47b46da9133"
QWEN_IMAGE_21_RUNTIME_ADAPTER = "QwenImage21"
QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN = 8.0
_POSITIVE_CONSTRAINT_SPAN_CACHE: dict[tuple[str, str], torch.Tensor | None] = {}
_POSITIVE_DETAIL_BASIS_CACHE: dict[tuple[str, str, str], torch.Tensor | None] = {}
log = logging.getLogger("Zuanfilm.Emulsion")


@dataclass(frozen=True)
class AdaptiveCalibrationBudget:
    """Bounded deterministic budgets for synthetic VAE calibration probes.

    The color profile remains the canonical fixed-size 3D LCS fit. Decoder
    measurements use a compact representative set. Tonal compensation adds a
    low-strength anchor at 1.0 (near common Soft Focus settings) and spends
    fallback/refinement measurements only on unresolved tone/strength cells.
    """

    tonal_coarse_coefficients: tuple[float, ...] = TONAL_COMPENSATION_CANDIDATES
    tonal_fallback_coefficients: tuple[float, ...] = TONAL_COMPENSATION_FALLBACK_CANDIDATES
    tonal_refinement_steps: int = TONAL_COMPENSATION_REFINEMENT_STEPS
    decoder_frequency_count: int = 9
    decoder_texture_count: int = 6

    @property
    def tonal_maximum_samples(self) -> int:
        return (
            2 + len(TONAL_COMPENSATION_TONES)
            + len(TONAL_COMPENSATION_TONES) * len(TONAL_COMPENSATION_STRENGTHS)
            * (
                len(self.tonal_coarse_coefficients)
                + len(self.tonal_fallback_coefficients)
                + self.tonal_refinement_steps
            )
        )


ADAPTIVE_CALIBRATION_BUDGET = AdaptiveCalibrationBudget()


@dataclass(frozen=True)
class CalibrationStageDiagnostics:
    """Persisted, machine-readable outcome for one decoder-backed calibration stage."""

    status: str = "not_run"
    reason: str = ""
    error_type: str = ""
    failed_operation: str = ""
    samples_requested: int = 0
    samples_attempted: int = 0
    samples_completed: int = 0
    samples_verified: int = 0
    batches_attempted: int = 0
    batches_completed: int = 0
    encode_calls: int = 0
    decode_calls: int = 0
    elapsed_ms: float = 0.0
    vae_class: str = ""
    vae_mro: str = ""
    vae_device: str = ""
    vae_dtype: str = ""
    vae_offload_device: str = ""
    encode_callable: bool = False
    decode_callable: bool = False
    encode_method: str = ""
    decode_method: str = ""
    encode_attribute_type: str = ""
    decode_attribute_type: str = ""
    encode_attribute_error: str = ""
    decode_attribute_error: str = ""
    encode_signature: str = ""
    decode_signature: str = ""
    decoder_alternatives: str = ""
    vae_latent_dim: int = 0
    vae_not_video: bool | None = None
    vae_latent_channels: int = 0
    declared_encode_input_layout: str = ""
    declared_decode_output_layout: str = ""
    encode_batch_fallbacks: int = 0
    encode_single_retries: int = 0
    encode_batch_mismatch_count: int = 0
    encode_policy_splits: int = 0
    encode_policy_single_encodes: int = 0
    encode_policy_reason: str = ""
    decoder_input_adapter: str = ""
    decoded_frames_per_sample: int = 0
    last_latent_shape: str = ""
    last_latent_dtype: str = ""
    last_latent_device: str = ""
    last_decode_input_shape: str = ""
    last_decode_input_dtype: str = ""
    last_decode_input_device: str = ""
    last_decoded_raw_shape: str = ""
    last_decoded_raw_dtype: str = ""
    last_decoded_raw_device: str = ""
    last_decoded_batch_size: int = 0
    last_decoded_channels: int = 0
    last_decoded_raw_min: float = 0.0
    last_decoded_raw_max: float = 0.0
    last_decoded_layout: str = ""
    last_decoded_min: float = 0.0
    last_decoded_max: float = 0.0

    def validate(self) -> None:
        if not self.status:
            raise ValueError("Calibration diagnostic status cannot be empty.")
        for name in (
            "samples_requested", "samples_attempted", "samples_completed", "samples_verified",
            "batches_attempted", "batches_completed", "encode_calls", "decode_calls",
            "encode_batch_fallbacks", "encode_single_retries", "encode_batch_mismatch_count",
            "encode_policy_splits", "encode_policy_single_encodes",
            "decoded_frames_per_sample", "last_decoded_batch_size", "last_decoded_channels",
        ):
            if int(getattr(self, name)) < 0:
                raise ValueError(f"Calibration diagnostic {name} cannot be negative.")
        if self.samples_completed > self.samples_attempted:
            raise ValueError("Calibration completed samples cannot exceed attempted samples.")
        if self.samples_verified > self.samples_completed:
            raise ValueError("Calibration verified samples cannot exceed completed samples.")
        if not math.isfinite(float(self.elapsed_ms)) or self.elapsed_ms < 0.0:
            raise ValueError("Calibration diagnostic elapsed_ms must be finite and non-negative.")
        finite_ranges = (
            self.last_decoded_raw_min, self.last_decoded_raw_max,
            self.last_decoded_min, self.last_decoded_max,
        )
        if not all(math.isfinite(float(value)) for value in finite_ranges):
            raise ValueError("Calibration decoded range diagnostics must be finite.")

    def summary(self) -> dict:
        return asdict(self)


class _CalibrationStageTracker:
    """Collect exact call/sample counters and safe VAE introspection without changing math."""

    _DECODER_ALTERNATIVES = (
        "decode_tiled", "decode_inner", "decode_batch", "decode_from_latents", "decode_stage_2",
    )

    def __init__(self, stage: str, vae, samples_requested: int):
        self.stage = str(stage)
        self.started = time.perf_counter()
        self.phase = "startup"
        self.samples_requested = int(samples_requested)
        self.samples_attempted = 0
        self.samples_completed = 0
        self.samples_verified = 0
        self.batches_attempted = 0
        self.batches_completed = 0
        self.encode_calls = 0
        self.decode_calls = 0
        self.last_latent_shape = ""
        self.last_latent_dtype = ""
        self.last_latent_device = ""
        self.last_decode_input_shape = ""
        self.last_decode_input_dtype = ""
        self.last_decode_input_device = ""
        self.last_decoded_raw_shape = ""
        self.last_decoded_raw_dtype = ""
        self.last_decoded_raw_device = ""
        self.last_decoded_batch_size = 0
        self.last_decoded_channels = 0
        self.last_decoded_raw_min = 0.0
        self.last_decoded_raw_max = 0.0
        self.last_decoded_layout = ""
        self.last_decoded_min = 0.0
        self.last_decoded_max = 0.0
        self.encode_batch_fallbacks = 0
        self.encode_single_retries = 0
        self.encode_batch_mismatch_count = 0
        self.encode_policy_splits = 0
        self.encode_policy_single_encodes = 0
        self.encode_policy_reason = ""
        self.decoder_input_adapter = ""
        self.decoded_frames_per_sample = 0
        self.capabilities = inspect_vae_capabilities(vae)
        self.vae_latent_dim = int(self.capabilities.latent_dim or 0)
        self.vae_not_video = self.capabilities.not_video
        self.vae_latent_channels = int(self.capabilities.latent_channels or 0)
        self.declared_encode_input_layout = self.capabilities.declared_encode_input_layout
        self.declared_decode_output_layout = self.capabilities.declared_decode_output_layout
        self.vae_class = f"{type(vae).__module__}.{type(vae).__qualname__}"
        self.vae_mro = " -> ".join(
            f"{cls.__module__}.{cls.__qualname__}" for cls in type(vae).__mro__
        )
        self.encode_function, self.encode_attribute_type, self.encode_attribute_error = self._resolve_attribute(vae, "encode")
        self.decode_function, self.decode_attribute_type, self.decode_attribute_error = self._resolve_attribute(vae, "decode")
        self.encode_callable = callable(self.encode_function)
        self.decode_callable = callable(self.decode_function)
        self.encode_method = self._method_name(self.encode_function)
        self.decode_method = self._method_name(self.decode_function)
        self.encode_signature = self._method_signature(self.encode_function)
        self.decode_signature = self._method_signature(self.decode_function)
        aliases = []
        for name in self._DECODER_ALTERNATIVES:
            method, attribute_type, access_error = self._resolve_attribute(vae, name)
            if callable(method):
                aliases.append(f"{name}:{self._method_name(method)}")
            elif access_error and not access_error.startswith("AttributeError:"):
                aliases.append(f"{name}:access_error={access_error}")
            elif attribute_type != "missing":
                aliases.append(f"{name}:non_callable={attribute_type}")
        self.decoder_alternatives = ";".join(aliases) if aliases else "none_detected"
        self.vae_device = self._safe_value(vae, "device")
        self.vae_dtype = self._safe_value(vae, "dtype")
        self.vae_offload_device = self._safe_value(vae, "offload_device")

    @staticmethod
    def _resolve_attribute(obj, name: str):
        try:
            value = getattr(obj, name)
            attribute_type = type(value).__name__ if value is not None else "NoneType"
            return value, attribute_type, ""
        except AttributeError:
            return None, "missing", ""
        except Exception as exc:
            return None, "attribute_access_error", f"{type(exc).__name__}: {exc}"

    @staticmethod
    def _safe_value(obj, name: str) -> str:
        try:
            value = getattr(obj, name, None)
            return "not_exposed" if value is None else str(value)
        except Exception as exc:
            return f"access_error:{type(exc).__name__}:{exc}"

    @staticmethod
    def _method_name(method) -> str:
        if method is None:
            return "missing"
        return str(
            getattr(method, "__qualname__", None)
            or getattr(method, "__name__", None)
            or type(method).__name__
        )

    @staticmethod
    def _method_signature(method) -> str:
        if not callable(method):
            return "not_callable"
        try:
            return str(inspect.signature(method))
        except Exception as exc:
            return f"unavailable:{type(exc).__name__}:{exc}"

    def begin_batch(self, count: int) -> None:
        self.phase = "prepare_probe_batch"
        self.batches_attempted += 1
        self.samples_attempted += int(count)

    def complete_batch(self, count: int) -> None:
        self.batches_completed += 1
        self.samples_completed += int(count)

    def complete_verification(self, count: int) -> None:
        self.samples_verified += int(count)

    def before_encode(self) -> None:
        self.phase = "vae.encode"
        self.encode_calls += 1

    def after_encode(self, latent: torch.Tensor) -> None:
        self.last_latent_shape = str(tuple(int(v) for v in latent.shape))
        self.last_latent_dtype = str(latent.dtype)
        self.last_latent_device = str(latent.device)

    def record_encode_batch_fallback(self, error: Exception) -> None:
        self.encode_batch_fallbacks += 1
        if "batch size" in str(error).lower() or "batch" in str(error).lower():
            self.encode_batch_mismatch_count += 1

    def record_encode_single_retry(self) -> None:
        """Count each single-image retry, including retries that later fail."""
        self.encode_single_retries += 1

    def record_encode_fallback_complete(self, single_count: int, latent: torch.Tensor) -> None:
        # The retry count is incremented per attempt in record_encode_single_retry;
        # this method only records the final combined latent shape after success.
        self.after_encode(latent)

    def record_encode_policy_split(self, single_count: int, reason: str) -> None:
        """Count an intentional per-image dispatch selected from VAE capabilities."""
        self.encode_policy_splits += 1
        self.encode_policy_single_encodes += int(single_count)
        if not self.encode_policy_reason:
            self.encode_policy_reason = str(reason)
        elif str(reason) not in self.encode_policy_reason.split(";"):
            self.encode_policy_reason += ";" + str(reason)

    def record_encode_policy_complete(self, latent: torch.Tensor) -> None:
        self.after_encode(latent)

    def record_decode_contract(self, input_adapter: str, frames_per_sample: int) -> None:
        self.decoder_input_adapter = str(input_adapter)
        self.decoded_frames_per_sample = int(frames_per_sample)

    def before_decode(self, operation: str, latents: torch.Tensor) -> None:
        self.phase = str(operation)
        self.decode_calls += 1
        self.last_decode_input_shape = str(tuple(int(v) for v in latents.shape))
        self.last_decode_input_dtype = str(latents.dtype)
        self.last_decode_input_device = str(latents.device)

    def after_decode(self, raw: torch.Tensor, pixels: torch.Tensor, layout: str) -> None:
        self.last_decoded_raw_shape = str(tuple(int(v) for v in raw.shape))
        self.last_decoded_raw_dtype = str(raw.dtype)
        self.last_decoded_raw_device = str(raw.device)
        self.last_decoded_batch_size = int(raw.shape[0]) if raw.ndim else 0
        if layout.startswith(("BCHW", "BCTHW")) and raw.ndim in (4, 5):
            self.last_decoded_channels = int(raw.shape[1])
        elif layout.startswith(("BHWC", "BTHWC")) and raw.ndim in (4, 5):
            self.last_decoded_channels = int(raw.shape[-1])
        self.last_decoded_raw_min = float(raw.amin().item())
        self.last_decoded_raw_max = float(raw.amax().item())
        self.last_decoded_layout = str(layout)
        self.last_decoded_min = float(pixels.amin().item())
        self.last_decoded_max = float(pixels.amax().item())

    def finish(
        self, status: str, reason: str = "", *, error_type: str = "", failed_operation: str = ""
    ) -> CalibrationStageDiagnostics:
        elapsed_ms = max(0.0, (time.perf_counter() - self.started) * 1000.0)
        result = CalibrationStageDiagnostics(
            status=str(status), reason=str(reason), error_type=str(error_type),
            failed_operation=str(failed_operation or (self.phase if status == "failed" else "")),
            samples_requested=self.samples_requested,
            samples_attempted=self.samples_attempted,
            samples_completed=self.samples_completed,
            samples_verified=self.samples_verified,
            batches_attempted=self.batches_attempted,
            batches_completed=self.batches_completed,
            encode_calls=self.encode_calls,
            decode_calls=self.decode_calls,
            elapsed_ms=round(elapsed_ms, 3),
            vae_class=self.vae_class,
            vae_mro=self.vae_mro,
            vae_device=self.vae_device,
            vae_dtype=self.vae_dtype,
            vae_offload_device=self.vae_offload_device,
            encode_callable=self.encode_callable,
            decode_callable=self.decode_callable,
            encode_method=self.encode_method,
            decode_method=self.decode_method,
            encode_attribute_type=self.encode_attribute_type,
            decode_attribute_type=self.decode_attribute_type,
            encode_attribute_error=self.encode_attribute_error,
            decode_attribute_error=self.decode_attribute_error,
            encode_signature=self.encode_signature,
            decode_signature=self.decode_signature,
            decoder_alternatives=self.decoder_alternatives,
            vae_latent_dim=self.vae_latent_dim,
            vae_not_video=self.vae_not_video,
            vae_latent_channels=self.vae_latent_channels,
            declared_encode_input_layout=self.declared_encode_input_layout,
            declared_decode_output_layout=self.declared_decode_output_layout,
            encode_batch_fallbacks=self.encode_batch_fallbacks,
            encode_single_retries=self.encode_single_retries,
            encode_batch_mismatch_count=self.encode_batch_mismatch_count,
            encode_policy_splits=self.encode_policy_splits,
            encode_policy_single_encodes=self.encode_policy_single_encodes,
            encode_policy_reason=self.encode_policy_reason,
            decoder_input_adapter=self.decoder_input_adapter,
            decoded_frames_per_sample=self.decoded_frames_per_sample,
            last_latent_shape=self.last_latent_shape,
            last_latent_dtype=self.last_latent_dtype,
            last_latent_device=self.last_latent_device,
            last_decode_input_shape=self.last_decode_input_shape,
            last_decode_input_dtype=self.last_decode_input_dtype,
            last_decode_input_device=self.last_decode_input_device,
            last_decoded_raw_shape=self.last_decoded_raw_shape,
            last_decoded_raw_dtype=self.last_decoded_raw_dtype,
            last_decoded_raw_device=self.last_decoded_raw_device,
            last_decoded_batch_size=self.last_decoded_batch_size,
            last_decoded_channels=self.last_decoded_channels,
            last_decoded_raw_min=self.last_decoded_raw_min,
            last_decoded_raw_max=self.last_decoded_raw_max,
            last_decoded_layout=self.last_decoded_layout,
            last_decoded_min=self.last_decoded_min,
            last_decoded_max=self.last_decoded_max,
        )
        result.validate()
        return result


def _log_stage_start(tracker: _CalibrationStageTracker, *, image_size: int, batch_size: int) -> None:
    log.info(
        "[Zuanfilm.Emulsion][calibration][%s] START vae=%s mro=%s vae_device=%s "
        "dtype=%s offload_device=%s latent_dim=%s not_video=%s latent_channels=%s "
        "encode_layout=%s decode_layout=%s encode=%s attr_type=%s signature=%s decode=%s attr_type=%s "
        "signature=%s decode_alternatives=%s requested_samples=%d image_size=%d batch_size=%d.",
        tracker.stage, tracker.vae_class, tracker.vae_mro, tracker.vae_device, tracker.vae_dtype,
        tracker.vae_offload_device, tracker.vae_latent_dim or "not_exposed",
        tracker.vae_not_video if tracker.vae_not_video is not None else "not_exposed",
        tracker.vae_latent_channels or "not_exposed", tracker.declared_encode_input_layout,
        tracker.declared_decode_output_layout, tracker.encode_callable, tracker.encode_attribute_type,
        tracker.encode_signature, tracker.decode_callable, tracker.decode_attribute_type,
        tracker.decode_signature, tracker.decoder_alternatives, tracker.samples_requested,
        image_size, batch_size,
    )
    if tracker.encode_attribute_error or tracker.decode_attribute_error:
        log.warning(
            "[Zuanfilm.Emulsion][calibration][%s] VAE_ATTRIBUTE_ACCESS encode_error=%s decode_error=%s.",
            tracker.stage, tracker.encode_attribute_error or "none", tracker.decode_attribute_error or "none",
        )


def _log_stage_result(tracker: _CalibrationStageTracker, result: CalibrationStageDiagnostics) -> None:
    log.info(
        "[Zuanfilm.Emulsion][calibration][%s] %s reason=%s error_type=%s failed_operation=%s "
        "samples_completed/attempted/requested=%d/%d/%d verified=%d batches_completed/attempted=%d/%d "
        "encode_calls=%d decode_calls=%d encode_batch_fallbacks=%d encode_single_retries=%d "
        "encode_batch_mismatch_count=%d encode_policy_splits=%d encode_policy_single_encodes=%d encode_policy_reason=%s "
        "latent_dim=%s not_video=%s latent_channels=%s encoder_layout=%s decoder_layout=%s "
        "decoder_adapter=%s decoded_frames_per_sample=%d elapsed_ms=%.3f latent_input=%s dtype=%s device=%s "
        "decode_input=%s dtype=%s device=%s decoded_raw=%s dtype=%s device=%s batch=%d channels=%d "
        "layout=%s raw_range=[%.6f, %.6f] normalized_range=[%.6f, %.6f].",
        tracker.stage, result.status.upper(), result.reason or "none", result.error_type or "none",
        result.failed_operation or "none", result.samples_completed, result.samples_attempted,
        result.samples_requested, result.samples_verified, result.batches_completed,
        result.batches_attempted, result.encode_calls, result.decode_calls,
        result.encode_batch_fallbacks, result.encode_single_retries,
        result.encode_batch_mismatch_count, result.encode_policy_splits, result.encode_policy_single_encodes,
        result.encode_policy_reason or "none",
        result.vae_latent_dim or "not_exposed",
        result.vae_not_video if result.vae_not_video is not None else "not_exposed",
        result.vae_latent_channels or "not_exposed",
        result.declared_encode_input_layout or "not_exposed",
        result.declared_decode_output_layout or "auto",
        result.decoder_input_adapter or "unchanged", result.decoded_frames_per_sample, result.elapsed_ms,
        result.last_latent_shape or "n/a", result.last_latent_dtype or "n/a",
        result.last_latent_device or "n/a", result.last_decode_input_shape or "n/a",
        result.last_decode_input_dtype or "n/a", result.last_decode_input_device or "n/a",
        result.last_decoded_raw_shape or "n/a", result.last_decoded_raw_dtype or "n/a",
        result.last_decoded_raw_device or "n/a", result.last_decoded_batch_size,
        result.last_decoded_channels, result.last_decoded_layout or "n/a",
        result.last_decoded_raw_min, result.last_decoded_raw_max,
        result.last_decoded_min, result.last_decoded_max,
    )


@dataclass(frozen=True)
class TonalCompensationProfile:
    """VAE-calibrated shadow-to-highlight compensation response.

    Coefficients are expressed as fractions of the calibrated black-to-white
    LCS anchor span. Rows correspond to absolute Soft strengths and columns to
    normalized tonal positions. The profile keeps decoder-verified curves
    distinct from the geometry-only fallback used when image-space decoding is
    unavailable.
    """

    # Canonical requested tone grid used by the coefficient response surface.
    # Runtime latent coordinates are mapped back onto this grid through the
    # decoder-verified inverse encoder curve stored below.
    tone_positions: tuple[float, ...]
    soft_strengths: tuple[float, ...]
    coefficients: torch.Tensor
    retention: torch.Tensor
    safe_mask: torch.Tensor
    target_mask: torch.Tensor
    state: str = "unavailable"
    sample_count: int = 0
    diagnostics: CalibrationStageDiagnostics = field(default_factory=CalibrationStageDiagnostics)
    profile_schema: str = TONAL_COMPENSATION_SCHEMA
    latent_coordinate_knots: tuple[float, ...] = ()
    latent_tone_knots: tuple[float, ...] = ()
    tone_mapping_fit_rms: float = 0.0
    tone_mapping_fit_max_error: float = 0.0
    # Independently encoded flat neutral anchors in the full spatial-patch
    # feature space. These are deliberately separate from the 3D color PCA
    # basis so tonal lookup is not contaminated by color-subspace truncation.
    neutral_black_anchor: torch.Tensor = field(default_factory=lambda: torch.empty(0, dtype=torch.float32))
    neutral_white_anchor: torch.Tensor = field(default_factory=lambda: torch.empty(0, dtype=torch.float32))
    neutral_axis_color_alignment: float = 0.0

    @property
    def available(self) -> bool:
        return self.state in {"decoder_verified", "bounded_partial", "estimated_geometry_fallback"}

    def validate(self) -> None:
        if self.profile_schema != TONAL_COMPENSATION_SCHEMA:
            raise ValueError(f"Unsupported tonal compensation schema {self.profile_schema!r}.")
        if len(self.tone_positions) != len(TONAL_COMPENSATION_TONES):
            raise ValueError("Tonal compensation profile must retain every canonical tone knot.")
        tone_values = tuple(float(v) for v in self.tone_positions)
        if any(not math.isfinite(v) or not 0.0 <= v <= 1.0 for v in tone_values):
            raise ValueError("Canonical tonal compensation knots must be finite and within [0, 1].")
        if any((right - left) < 1e-5 for left, right in zip(tone_values, tone_values[1:])):
            raise ValueError("Canonical tonal compensation knots must be strictly increasing.")
        if tone_values != tuple(float(value) for value in TONAL_COMPENSATION_TONES):
            raise ValueError("Tonal compensation profile must use the canonical requested tone grid.")
        coordinate_knots = tuple(float(v) for v in self.latent_coordinate_knots)
        mapped_tones = tuple(float(v) for v in self.latent_tone_knots)
        if len(coordinate_knots) != len(mapped_tones):
            raise ValueError("Latent coordinate and mapped tone knot counts must match.")
        if self.state in {"decoder_verified", "bounded_partial"}:
            if len(coordinate_knots) < 10:
                raise ValueError("Decoder-measured tonal mapping requires at least ten identifiable knots.")
            if any(not math.isfinite(v) for v in coordinate_knots):
                raise ValueError("Latent tone coordinates must be finite.")
            if any((right - left) < 1e-7 for left, right in zip(coordinate_knots, coordinate_knots[1:])):
                raise ValueError("Identifiable latent coordinate knots must be strictly increasing.")
            if any(not math.isfinite(v) or not 0.0 <= v <= 1.0 for v in mapped_tones):
                raise ValueError("Mapped canonical tone knots must be finite and within [0, 1].")
            if any((right - left) < 1e-7 for left, right in zip(mapped_tones, mapped_tones[1:])):
                raise ValueError("Mapped canonical tone knots must be strictly increasing.")
            if mapped_tones[0] > TONAL_COMPENSATION_TONES[1] or mapped_tones[-1] < TONAL_COMPENSATION_TONES[-2]:
                raise ValueError("Latent tonal mapping does not cover the calibrated shadow-to-highlight range.")
        elif coordinate_knots or mapped_tones:
            raise ValueError("Non-decoder tonal states cannot persist an unverified latent mapping.")
        mapping_errors = (float(self.tone_mapping_fit_rms), float(self.tone_mapping_fit_max_error))
        if any(not math.isfinite(value) or value < 0.0 for value in mapping_errors):
            raise ValueError("Tone-mapping fit errors must be finite and non-negative.")
        black_anchor = self.neutral_black_anchor
        white_anchor = self.neutral_white_anchor
        if black_anchor.ndim != 1 or white_anchor.ndim != 1:
            raise ValueError("Independent neutral anchors must be one-dimensional patch-feature vectors.")
        if black_anchor.numel() != white_anchor.numel():
            raise ValueError("Independent black and white neutral anchors must have matching feature dimensions.")
        if black_anchor.numel():
            if not torch.isfinite(black_anchor).all().item() or not torch.isfinite(white_anchor).all().item():
                raise ValueError("Independent neutral anchors contain non-finite values.")
            anchor_span = (white_anchor.to(torch.float64) - black_anchor.to(torch.float64)).norm().item()
            if not math.isfinite(anchor_span) or anchor_span <= 1e-8:
                raise ValueError("Independent neutral anchors do not define a usable black-to-white direction.")
        if self.state in {"decoder_verified", "bounded_partial"} and not black_anchor.numel():
            raise ValueError("Decoder-measured tonal calibration requires independent neutral anchors.")
        alignment = float(self.neutral_axis_color_alignment)
        if not math.isfinite(alignment) or not 0.0 <= alignment <= 1.0 + 1e-6:
            raise ValueError("Neutral-axis/color-axis alignment must be finite and within [0, 1].")
        if tuple(float(v) for v in self.soft_strengths) != TONAL_COMPENSATION_STRENGTHS:
            raise ValueError("Tonal compensation strengths do not match the canonical calibrated grid.")
        expected = (len(self.soft_strengths), len(self.tone_positions))
        if tuple(self.coefficients.shape) != expected or tuple(self.retention.shape) != expected:
            raise ValueError(f"Tonal compensation arrays must have shape {expected}.")
        if tuple(self.safe_mask.shape) != expected or tuple(self.target_mask.shape) != expected:
            raise ValueError(f"Tonal compensation masks must have shape {expected}.")
        if not torch.isfinite(self.coefficients).all().item() or not torch.isfinite(self.retention).all().item():
            raise ValueError("Tonal compensation profile contains non-finite values.")
        if float(self.coefficients.abs().max().item()) > TONAL_COMPENSATION_MAX + 1e-8:
            raise ValueError("Tonal compensation exceeds its calibrated per-tone safety bound.")
        if bool(((self.retention < 0.0) | (self.retention > 1.0)).any().item()):
            raise ValueError("Tonal compensation retention must be within [0, 1].")
        nonzero = self.coefficients.abs() > 1e-8
        if bool((nonzero & ~self.safe_mask).any().item()):
            raise ValueError("Nonzero tonal corrections must have passed their per-bin safety checks.")
        if bool((self.safe_mask & (self.retention < TONAL_COMPENSATION_MIN_RETENTION - 1e-6)).any().item()):
            raise ValueError(
                "Tonal safety flags require the minimum decoded-lightness retention floor "
                f"of {TONAL_COMPENSATION_MIN_RETENTION:.4f}."
            )
        if bool((self.target_mask & ~self.safe_mask).any().item()):
            raise ValueError("Tonal target flags must also pass their per-bin safety checks.")
        if bool((self.target_mask & (self.retention < SOFT_LIGHTNESS_RETENTION_TARGET - 1e-6)).any().item()):
            raise ValueError("Tonal target flags must meet the decoded mean-lightness retention target.")
        if self.state not in {"unavailable", "decoder_verified", "bounded_partial", "estimated_geometry_fallback"}:
            raise ValueError(f"Unknown tonal compensation state {self.state!r}.")
        if int(self.sample_count) < 0:
            raise ValueError("Tonal compensation sample_count cannot be negative.")
        self.diagnostics.validate()
        if self.state == "estimated_geometry_fallback" and bool((self.coefficients != 0).any().item()):
            raise ValueError("Geometry fallback must not persist unverified decoder coefficients.")

    def summary(self) -> dict:
        shadow = [i for i, value in enumerate(self.tone_positions) if value <= 0.22]
        midtone = [i for i, value in enumerate(self.tone_positions) if 0.22 < value < 0.70]
        highlight = [i for i, value in enumerate(self.tone_positions) if value >= 0.70]

        def curve(indices):
            return [
                {
                    "tone": float(self.tone_positions[index]),
                    "coefficient": [float(v) for v in self.coefficients[:, index].tolist()],
                    "retention": [float(v) for v in self.retention[:, index].tolist()],
                    "safe": [bool(v) for v in self.safe_mask[:, index].tolist()],
                    "target_met": [bool(v) for v in self.target_mask[:, index].tolist()],
                }
                for index in indices
            ]

        return {
            "schema": self.profile_schema,
            "state": self.state,
            "available": self.available,
            "sample_count": int(self.sample_count),
            "soft_strengths": list(self.soft_strengths),
            "tone_positions": list(self.tone_positions),
            "tone_mapping": {
                "method": (
                    "independent_neutral_anchor_weighted_isotonic_regression"
                    if self.latent_coordinate_knots and self.neutral_black_anchor.numel()
                    else "weighted_isotonic_regression_with_plateau_collapse"
                    if self.latent_coordinate_knots else "not_calibrated"
                ),
                "latent_coordinate_knots": list(self.latent_coordinate_knots),
                "mapped_tone_knots": list(self.latent_tone_knots),
                "identifiable_knot_count": len(self.latent_coordinate_knots),
                "fit_rms": float(self.tone_mapping_fit_rms),
                "fit_max_error": float(self.tone_mapping_fit_max_error),
                "neutral_anchor_feature_count": int(self.neutral_black_anchor.numel()),
                "neutral_anchor_span": float((self.neutral_white_anchor - self.neutral_black_anchor).norm().item())
                    if self.neutral_black_anchor.numel() else 0.0,
                "neutral_axis_color_alignment": float(self.neutral_axis_color_alignment),
            },
            "coefficient_units": "fraction_of_calibrated_black_white_LCS_anchor_span",
            "minimum_retention_floor": TONAL_COMPENSATION_MIN_RETENTION,
            "maximum_absolute_coefficient": TONAL_COMPENSATION_MAX,
            "runtime_lookup_policy": TONAL_RUNTIME_LOOKUP_POLICY,
            "runtime_lookup_safety": (
                "Only decoder-safe tone/strength support with at least the minimum decoded-lightness "
                "retention floor is used. Intervals touching unsupported measurements taper toward "
                "zero; interpolation never bridges two unsupported knots."
            ),
            "coarse_candidate_coefficients": list(TONAL_COMPENSATION_CANDIDATES),
            "refinement_steps": TONAL_COMPENSATION_REFINEMENT_STEPS,
            "geometry_fallback_maximum": TONAL_GEOMETRY_FALLBACK_MAX,
            "target_retention": SOFT_LIGHTNESS_RETENTION_TARGET,
            "shadow_curve": curve(shadow),
            "midtone_stability": curve(midtone),
            "highlight_curve": curve(highlight),
            "diagnostics": self.diagnostics.summary(),
        }


def _empty_tonal_compensation(
    state: str = "unavailable",
    diagnostics: CalibrationStageDiagnostics | None = None,
    *,
    neutral_black_anchor: torch.Tensor | None = None,
    neutral_white_anchor: torch.Tensor | None = None,
    neutral_axis_color_alignment: float = 0.0,
) -> TonalCompensationProfile:
    shape = (len(TONAL_COMPENSATION_STRENGTHS), len(TONAL_COMPENSATION_TONES))
    return TonalCompensationProfile(
        tone_positions=TONAL_COMPENSATION_TONES,
        soft_strengths=TONAL_COMPENSATION_STRENGTHS,
        coefficients=torch.zeros(shape, dtype=torch.float32),
        retention=torch.zeros(shape, dtype=torch.float32),
        safe_mask=torch.zeros(shape, dtype=torch.bool),
        target_mask=torch.zeros(shape, dtype=torch.bool),
        state=state,
        sample_count=0,
        diagnostics=diagnostics or CalibrationStageDiagnostics(status="not_run"),
        latent_coordinate_knots=(),
        latent_tone_knots=(),
        neutral_black_anchor=(neutral_black_anchor.detach().to("cpu", torch.float32).contiguous()
                              if neutral_black_anchor is not None else torch.empty(0, dtype=torch.float32)),
        neutral_white_anchor=(neutral_white_anchor.detach().to("cpu", torch.float32).contiguous()
                              if neutral_white_anchor is not None else torch.empty(0, dtype=torch.float32)),
        neutral_axis_color_alignment=float(neutral_axis_color_alignment),
    )


@dataclass(frozen=True)
class LCSSharpnessProfile:
    direction: torch.Tensor          # [D], DC-free and orthogonal to LCS color basis
    band_directions: torch.Tensor    # [3,D], microtexture / fine / medium calibrated responses
    band_correlations: tuple[float, float, float]
    band_fallbacks: tuple[bool, bool, bool]
    vae_fingerprint: str
    color_profile_fingerprint: str
    latent_channels: int
    patch_size: int
    image_size: int
    frequencies: tuple[float, ...]
    frequency_correlation: float
    stimulus_count: int
    microdetail_baseline_ratio: float
    microdetail_candidate_ratio: float
    microdetail_reconstruction_confidence: float
    microdetail_reconstruction_samples: int
    microdetail_reconstruction_available: bool
    negative_soft_lightness_compensation: float
    negative_soft_lightness_loss: float
    negative_soft_lightness_retention: float
    negative_soft_lightness_samples: int
    negative_soft_lightness_available: bool
    microdetail_diagnostics: CalibrationStageDiagnostics = field(default_factory=CalibrationStageDiagnostics)
    negative_soft_lightness_diagnostics: CalibrationStageDiagnostics = field(default_factory=CalibrationStageDiagnostics)
    decoder_validation_frequencies: tuple[float, ...] = ()
    decoder_validation_orientations: tuple[float, ...] = ()
    decoder_frequency_mtf: tuple[float, ...] = ()
    decoder_texture_retention: tuple[float, ...] = ()
    decoder_validation_confidence: float = 0.0
    decoder_validation_diagnostics: CalibrationStageDiagnostics = field(default_factory=CalibrationStageDiagnostics)
    tonal_compensation: TonalCompensationProfile = field(default_factory=_empty_tonal_compensation)
    profile_schema: str = SHARPNESS_PROFILE_SCHEMA

    def validate(self, color_profile: LCSProfile | None = None) -> None:
        if self.profile_schema != SHARPNESS_PROFILE_SCHEMA:
            raise ValueError(f"Unsupported sharpness profile schema {self.profile_schema!r}.")
        self.microdetail_diagnostics.validate()
        self.negative_soft_lightness_diagnostics.validate()
        self.decoder_validation_diagnostics.validate()
        self.tonal_compensation.validate()
        if self.patch_size != PATCH_SIZE:
            raise ValueError(f"Unsupported sharpness patch size {self.patch_size}; expected {PATCH_SIZE}.")
        expected_dim = int(self.latent_channels) * self.patch_size * self.patch_size
        if self.direction.ndim != 1 or self.direction.shape[0] != expected_dim:
            raise ValueError(f"Sharpness direction must have shape [{expected_dim}].")
        if not torch.isfinite(self.direction).all().item():
            raise ValueError("Sharpness direction contains NaN or infinite values.")
        norm = self.direction.to(torch.float64).norm().item()
        if abs(norm - 1.0) > 1e-3:
            raise ValueError("Sharpness direction must be unit-normalized.")
        if abs(float(self.direction.mean().item())) > 1e-4:
            raise ValueError("Sharpness direction must be DC-free.")
        if self.band_directions.ndim != 2 or tuple(self.band_directions.shape) != (len(SHARPNESS_BAND_NAMES), expected_dim):
            raise ValueError(
                f"Sharpness band directions must have shape [{len(SHARPNESS_BAND_NAMES)},{expected_dim}]."
            )
        if not torch.isfinite(self.band_directions).all().item():
            raise ValueError("Sharpness band directions contain NaN or infinite values.")
        band_norms = self.band_directions.to(torch.float64).norm(dim=1)
        if (band_norms - 1.0).abs().max().item() > 1e-3:
            raise ValueError("Every sharpness band direction must be unit-normalized.")
        if self.band_directions.to(torch.float64).mean(dim=1).abs().max().item() > 1e-4:
            raise ValueError("Every sharpness band direction must be DC-free.")
        if len(self.band_correlations) != len(SHARPNESS_BAND_NAMES):
            raise ValueError("Sharpness profile must contain one frequency correlation per detail band.")
        if len(self.band_fallbacks) != len(SHARPNESS_BAND_NAMES):
            raise ValueError("Sharpness profile must contain one fallback flag per detail band.")
        if any(not math.isfinite(float(v)) or not 0.15 <= float(v) <= 1.0 for v in self.band_correlations):
            raise ValueError("Sharpness band correlations must be finite and within [0.15, 1].")
        if len(self.vae_fingerprint) < 8 or len(self.color_profile_fingerprint) < 8:
            raise ValueError("Sharpness profile fingerprints are missing or invalid.")
        if (not math.isfinite(float(self.frequency_correlation))
                or not 0.15 <= self.frequency_correlation <= 1.0):
            raise ValueError("Frequency correlation must be finite and within the calibrated [0.15, 1] acceptance range.")
        if self.stimulus_count < 8 or len(self.frequencies) < 3:
            raise ValueError("Sharpness profile requires at least eight stimuli and three frequencies.")
        reconstruction_values = (
            self.microdetail_baseline_ratio,
            self.microdetail_candidate_ratio,
            self.microdetail_reconstruction_confidence,
        )
        if any(not math.isfinite(float(value)) or float(value) < 0.0 for value in reconstruction_values):
            raise ValueError("Microdetail reconstruction measurements must be finite and non-negative.")
        if not 0.0 <= float(self.microdetail_reconstruction_confidence) <= 1.0:
            raise ValueError("Microdetail reconstruction confidence must be within [0, 1].")
        if self.microdetail_reconstruction_samples < 0:
            raise ValueError("Microdetail reconstruction sample count cannot be negative.")
        if self.microdetail_reconstruction_available and self.microdetail_reconstruction_samples < 1:
            raise ValueError("Available microdetail reconstruction calibration requires at least one sample.")
        if not self.microdetail_reconstruction_available and self.microdetail_reconstruction_confidence != 0.0:
            raise ValueError("Unavailable microdetail reconstruction calibration must have zero confidence.")
        decoder_confidence = float(self.decoder_validation_confidence)
        if not math.isfinite(decoder_confidence) or not 0.0 <= decoder_confidence <= 1.0:
            raise ValueError("Decoder validation confidence must be finite and within [0, 1].")
        decoder_frequencies = tuple(float(value) for value in self.decoder_validation_frequencies)
        decoder_orientations = tuple(float(value) for value in self.decoder_validation_orientations)
        decoder_mtf = tuple(float(value) for value in self.decoder_frequency_mtf)
        decoder_texture = tuple(float(value) for value in self.decoder_texture_retention)
        if len(decoder_frequencies) != len(decoder_mtf):
            raise ValueError("Decoder MTF frequencies and values must have matching lengths.")
        if len(decoder_orientations) != len(decoder_frequencies):
            raise ValueError("Decoder MTF frequencies and orientations must have matching lengths.")
        if any(not math.isfinite(value) for value in decoder_orientations):
            raise ValueError("Decoder MTF orientations must be finite radians.")
        if any(not math.isfinite(value) or value <= 0.0 for value in decoder_frequencies):
            raise ValueError("Decoder MTF frequencies must be finite and positive.")
        if any(not math.isfinite(value) or value < 0.0 for value in decoder_mtf):
            raise ValueError("Decoder MTF measurements must be finite and non-negative.")
        if decoder_texture and len(decoder_texture) != len(SHARPNESS_BAND_NAMES):
            raise ValueError("Decoder texture retention must contain one value per sharpness band.")
        if any(not math.isfinite(value) or value < 0.0 for value in decoder_texture):
            raise ValueError("Decoder texture retention values must be finite and non-negative.")
        if self.decoder_validation_diagnostics.status == "completed":
            if len(decoder_mtf) != ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count:
                raise ValueError("Completed decoder validation requires all representative frequency MTF probes.")
            if self.decoder_validation_diagnostics.samples_completed != (
                ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count
                + ADAPTIVE_CALIBRATION_BUDGET.decoder_texture_count
            ):
                raise ValueError("Completed decoder validation must complete every requested decoded probe.")
            if len(decoder_texture) != len(SHARPNESS_BAND_NAMES):
                raise ValueError("Completed decoder validation requires all three texture-band measurements.")
            if self.decoder_validation_diagnostics.samples_verified != (
                ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count
                + ADAPTIVE_CALIBRATION_BUDGET.decoder_texture_count
            ):
                raise ValueError("Completed decoder validation must verify every decoded probe.")
        soft_values = (
            self.negative_soft_lightness_compensation,
            self.negative_soft_lightness_loss,
            self.negative_soft_lightness_retention,
        )
        if any(not math.isfinite(float(value)) for value in soft_values):
            raise ValueError("Negative Soft lightness calibration values must be finite.")
        if abs(float(self.negative_soft_lightness_compensation)) > SOFT_LIGHTNESS_COMPENSATION_MAX + 1e-8:
            raise ValueError("Negative Soft lightness compensation exceeds its calibrated safety bound.")
        if float(self.negative_soft_lightness_loss) < 0.0:
            raise ValueError("Negative Soft lightness loss cannot be negative.")
        if not 0.0 <= float(self.negative_soft_lightness_retention) <= 1.0:
            raise ValueError("Negative Soft lightness retention must be within [0, 1].")
        if self.negative_soft_lightness_samples < 0:
            raise ValueError("Negative Soft lightness sample count cannot be negative.")
        if self.negative_soft_lightness_available and self.negative_soft_lightness_samples < 1:
            raise ValueError("Available Negative Soft lightness calibration requires at least one sample.")
        if not self.negative_soft_lightness_available and self.negative_soft_lightness_compensation != 0.0:
            raise ValueError("Unavailable Negative Soft calibration must use a zero compensation coefficient.")
        if self.image_size < 64 or self.image_size % 32:
            raise ValueError("Sharpness profile image_size must be >=64 and divisible by 32.")
        if any(not math.isfinite(float(v)) or float(v) <= 0.0 for v in self.frequencies):
            raise ValueError("Sharpness profile frequencies must be finite and positive.")
        if tuple(sorted(set(float(v) for v in self.frequencies))) != tuple(float(v) for v in self.frequencies):
            raise ValueError("Sharpness profile frequencies must be unique and ascending.")
        if color_profile is not None:
            color_profile.validate()
            if self.vae_fingerprint != color_profile.vae_fingerprint:
                raise ValueError("Sharpness profile VAE fingerprint does not match the LCS color profile.")
            if self.color_profile_fingerprint != lcs_profile_fingerprint(color_profile):
                raise ValueError("Sharpness profile was calibrated against a different LCS color profile.")
            if self.latent_channels != color_profile.latent_channels or self.patch_size != color_profile.patch_size:
                raise ValueError("Sharpness and LCS color profile latent dimensions do not match.")
            basis = color_profile.basis.to(device=self.direction.device, dtype=torch.float64)
            direction = self.direction.to(torch.float64)
            if (basis.T @ direction).abs().max().item() > 1e-3:
                raise ValueError("Sharpness direction is not orthogonal to the LCS color subspace.")
            band_directions = self.band_directions.to(device=basis.device, dtype=torch.float64)
            if (band_directions @ basis).abs().max().item() > 1e-3:
                raise ValueError("A sharpness band direction is not orthogonal to the LCS color subspace.")

    def summary(self) -> dict:
        return {
            "schema": self.profile_schema,
            "vae_fingerprint": self.vae_fingerprint,
            "color_profile_fingerprint": self.color_profile_fingerprint,
            "latent_channels": self.latent_channels,
            "patch_dimension": int(self.direction.numel()),
            "patch_size": self.patch_size,
            "frequency_correlation": float(self.frequency_correlation),
            "frequencies": list(self.frequencies),
            "bands": {
                name: {
                    "frequencies": list(group),
                    "frequency_correlation": float(correlation),
                    "uses_global_fallback": bool(fallback),
                }
                for name, group, correlation, fallback in zip(
                    SHARPNESS_BAND_NAMES, SHARPNESS_BAND_FREQUENCIES,
                    self.band_correlations, self.band_fallbacks,
                )
            },
            "stimulus_count": self.stimulus_count,
            "image_size": self.image_size,
            "microdetail_reconstruction": {
                "available": bool(self.microdetail_reconstruction_available),
                "baseline_detail_ratio": float(self.microdetail_baseline_ratio),
                "candidate_detail_ratio": float(self.microdetail_candidate_ratio),
                "confidence": float(self.microdetail_reconstruction_confidence),
                "boost_enabled": bool(
                    self.microdetail_reconstruction_available
                    and self.microdetail_reconstruction_confidence > 0.0
                ),
                "boost_status": (
                    "unavailable" if not self.microdetail_reconstruction_available else
                    "disabled_target_already_met"
                    if self.microdetail_baseline_ratio >= MICRODETAIL_RECONSTRUCTION_TARGET_RATIO else
                    "enabled_bounded" if self.microdetail_reconstruction_confidence > 0.0 else
                    "disabled_no_headroom"
                ),
                "samples": int(self.microdetail_reconstruction_samples),
                "target_ratio": MICRODETAIL_RECONSTRUCTION_TARGET_RATIO,
                "maximum_runtime_boost": MICRODETAIL_BOOST_MAX,
                "activation_start": MICRODETAIL_BOOST_START,
                "diagnostics": self.microdetail_diagnostics.summary(),
            },
            "decoder_validation": {
                "status": self.decoder_validation_diagnostics.status,
                "confidence": float(self.decoder_validation_confidence),
                "confidence_semantics": "measurement_repeatability_and_probe_coverage_not_reconstruction_fidelity",
                "frequencies": list(self.decoder_validation_frequencies),
                "orientations_rad": list(self.decoder_validation_orientations),
                "frequency_mtf": list(self.decoder_frequency_mtf),
                "mtf_method": "decoded_luminance_least_squares_cosine_sine_amplitude_ratio",
                "texture_method": "decoded_rgb_luminance_radial_fourier_band_energy_ratio",
                "texture_retention_by_band": {
                    name: float(value)
                    for name, value in zip(SHARPNESS_BAND_NAMES, self.decoder_texture_retention)
                },
                "verified_samples": int(self.decoder_validation_diagnostics.samples_verified),
                "diagnostics": self.decoder_validation_diagnostics.summary(),
            },
            "negative_soft_lightness": {
                "available": bool(self.negative_soft_lightness_available),
                "compensation_coefficient_at_minus_100": float(self.negative_soft_lightness_compensation),
                "measured_decoded_lightness_loss": float(self.negative_soft_lightness_loss),
                "retention_after_compensation": float(self.negative_soft_lightness_retention),
                "target_retention": SOFT_LIGHTNESS_RETENTION_TARGET,
                "samples": int(self.negative_soft_lightness_samples),
                "calibration_strength": SOFT_LIGHTNESS_CALIBRATION_STRENGTH,
                "diagnostics": self.negative_soft_lightness_diagnostics.summary(),
            },
            "tonal_compensation": self.tonal_compensation.summary(),
        }


def lcs_profile_fingerprint(profile: LCSProfile) -> str:
    """Fingerprint the color basis and coordinate anchors used by sharpness calibration."""
    profile.validate()
    digest = hashlib.sha256()
    for tensor in (profile.basis, profile.mean, profile.anchor_lcs):
        digest.update(tensor.detach().to(device="cpu", dtype=torch.float32).contiguous().numpy().tobytes())
    digest.update(profile.vae_fingerprint.encode("ascii"))
    # Preserve the historical digest for legacy HSV profiles so existing
    # sharpness caches remain valid. New OKLCH profiles explicitly bind their
    # downstream detail calibration to the promoted color-stimulus protocol.
    if str(profile.calibration_method).startswith("oklch_v2_"):
        digest.update(b"\0")
        digest.update(profile.calibration_method.encode("utf-8"))
        digest.update(b"\0")
        digest.update(str(profile.stimulus_seed).encode("ascii"))
        digest.update(b"\0")
        digest.update(str(profile.holdout_count).encode("ascii"))
        digest.update(b"\0")
        digest.update(profile.stimulus_manifest_sha256.encode("ascii"))
        if profile.vae_sampling_seed is not None and profile.holdout_vae_sampling_seed is not None:
            digest.update(b"\0vae_sampling_seeds\0")
            digest.update(str(profile.vae_sampling_seed).encode("ascii"))
            digest.update(b"\0")
            digest.update(str(profile.holdout_vae_sampling_seed).encode("ascii"))
    # Fingerprint the canonical 2x2 color basis, not the enclosing composite
    # profile envelope. Adding internal compensation subspaces to LCS_PROFILE
    # must not invalidate an otherwise identical sharpness calibration cache.
    digest.update(b"LCS_PROFILE@1.1.0")  # Stable canonical color-basis identity.
    return digest.hexdigest()[:16]


def _iter_grating_batches(image_size: int, batch_size: int):
    """Yield grating batches incrementally to bound CPU memory usage."""
    if image_size < 64 or image_size % 32:
        raise ValueError("Sharpness calibration image_size must be >=64 and divisible by 32.")
    if batch_size < 1:
        raise ValueError("Sharpness calibration batch_size must be at least 1.")
    frequencies = (1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0)
    angles = (0.0, math.pi / 4.0, math.pi / 2.0, 3.0 * math.pi / 4.0)
    phases = (0.0, math.pi / 2.0)
    axis = torch.linspace(-0.5, 0.5, image_size, dtype=torch.float32)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    images: list[torch.Tensor] = []
    labels: list[float] = []
    for frequency in frequencies:
        for angle in angles:
            coordinate = xx * math.cos(angle) + yy * math.sin(angle)
            for phase in phases:
                wave = torch.cos((2.0 * math.pi * frequency * coordinate) + phase)
                luminance = (0.5 + 0.22 * wave).clamp(0.0, 1.0)
                images.append(luminance.unsqueeze(-1).expand(image_size, image_size, 3).contiguous())
                labels.append(frequency)
                if len(images) >= batch_size:
                    yield images, labels
                    images, labels = [], []
    if images:
        yield images, labels


def _encode_grating_batch(
    vae, images: Iterable[torch.Tensor], *, tracker: _CalibrationStageTracker | None = None,
    return_latents: bool = False,
) -> torch.Tensor | tuple[torch.Tensor, torch.Tensor]:
    """Encode grating stimuli through the shared, batch-validating VAE bridge."""
    image_list = list(images)
    pixels = torch.stack(image_list, dim=0).to(device="cpu", dtype=torch.float32)
    latent = encode_images(
        vae, pixels, tracker=tracker, fallback=True,
        operation="sharpness_grating_probe",
    )
    means = pool_latent_windows(latent, PATCH_SIZE)
    if means.shape[0] != len(image_list):
        raise ValueError("VAE bridge did not preserve the grating calibration sample count.")
    return (means, latent) if return_latents else means


def _encode_full_latent_batch(
    vae, images: Iterable[torch.Tensor], *, tracker: _CalibrationStageTracker | None = None
) -> torch.Tensor:
    """Encode image probes while preserving BCHW or BCTHW latent dimensions."""
    image_list = list(images)
    pixels = torch.stack(image_list, dim=0).to(device="cpu", dtype=torch.float32)
    latent = encode_images(
        vae, pixels, tracker=tracker, fallback=True,
        operation="sharpness_decoder_probe",
    )
    if int(latent.shape[0]) != len(image_list):
        raise ValueError("VAE bridge did not preserve the microdetail calibration sample count.")
    return latent


def _iter_texture_probe_batches(image_size: int, batch_size: int):
    """Yield low-contrast multi-frequency texture probes for the three bands.

    These deterministic mixed-frequency charts add 24 encoder observations to
    the original 72 grating stimuli. They test whether a band direction also
    responds to irregular, multi-orientation texture instead of only a clean
    sinusoid. They are calibration inputs, not a runtime noise source.
    """
    if image_size < 64 or image_size % 32:
        raise ValueError("Sharpness calibration image_size must be >=64 and divisible by 32.")
    if batch_size < 1:
        raise ValueError("Sharpness calibration batch_size must be at least 1.")
    axis = torch.linspace(-0.5, 0.5, image_size, dtype=torch.float32)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    contrasts = (0.035, 0.050, 0.075, 0.105, 0.045, 0.065, 0.090, 0.125)
    pending_images: list[torch.Tensor] = []
    pending_bands: list[str] = []
    for band_index, (band_name, frequencies) in enumerate(
        zip(SHARPNESS_BAND_NAMES, SHARPNESS_BAND_FREQUENCIES)
    ):
        generator = torch.Generator(device="cpu").manual_seed(0x4C435300 + band_index * 7919)
        for sample_index in range(8):
            pattern = torch.zeros((image_size, image_size), dtype=torch.float32)
            for component_index in range(5):
                frequency = frequencies[(sample_index + component_index) % len(frequencies)]
                angle = float(torch.rand((), generator=generator).item()) * math.pi
                phase = float(torch.rand((), generator=generator).item()) * (2.0 * math.pi)
                coordinate = xx * math.cos(angle) + yy * math.sin(angle)
                amplitude = (1.0 / math.sqrt(5.0))
                pattern = pattern + amplitude * torch.cos(
                    2.0 * math.pi * frequency * coordinate + phase
                )
            rms = pattern.square().mean().sqrt().clamp_min(1e-6)
            pattern = pattern / rms
            luminance = (0.5 + contrasts[sample_index] * pattern).clamp(0.0, 1.0)
            pending_images.append(
                luminance.unsqueeze(-1).expand(image_size, image_size, 3).contiguous()
            )
            pending_bands.append(band_name)
            if len(pending_images) >= batch_size:
                yield pending_images, pending_bands
                pending_images, pending_bands = [], []
    if pending_images:
        yield pending_images, pending_bands


def _iter_soft_lightness_probe_batches(image_size: int, batch_size: int):
    """Yield deterministic neutral charts at varied mean lightness for Soft calibration."""
    if image_size < 64 or image_size % 32:
        raise ValueError("Soft lightness calibration image_size must be >=64 and divisible by 32.")
    if batch_size < 1:
        raise ValueError("Soft lightness calibration batch_size must be at least 1.")
    axis = torch.linspace(-0.5, 0.5, image_size, dtype=torch.float32)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    means = (0.16, 0.28, 0.40, 0.50, 0.60, 0.72, 0.84)
    pending: list[torch.Tensor] = []
    for index, mean in enumerate(means):
        frequency = 1.0 + float(index % 3)
        phase = index * 0.47
        pattern = (
            torch.cos(2.0 * math.pi * frequency * (xx * 0.83 + yy * 0.31) + phase)
            + 0.45 * torch.sin(2.0 * math.pi * (frequency + 1.0) * (yy * 0.74 - xx * 0.22) - phase)
        )
        pattern = pattern / pattern.square().mean().sqrt().clamp_min(1e-6)
        contrast = 0.055 + 0.005 * (index % 3)
        luminance = (float(mean) + contrast * pattern).clamp(0.0, 1.0)
        pending.append(luminance.unsqueeze(-1).expand(image_size, image_size, 3).contiguous())
        if len(pending) >= batch_size:
            yield pending
            pending = []
    if pending:
        yield pending


def _decoded_mean_luminance(pixels: torch.Tensor) -> torch.Tensor:
    """Return one Rec.709-weighted mean luminance value per decoded image."""
    if pixels.ndim != 4 or pixels.shape[1] not in (1, 3):
        raise ValueError("Decoded lightness calibration requires BCHW grayscale or RGB images.")
    if pixels.shape[1] == 1:
        luminance = pixels
    else:
        weights = pixels.new_tensor((0.2126, 0.7152, 0.0722)).view(1, 3, 1, 1)
        luminance = (pixels * weights).sum(dim=1, keepdim=True)
    return luminance.mean(dim=(-2, -1)).flatten()


def _soft_lightness_channel_axis(color_profile: LCSProfile, *, device: torch.device) -> torch.Tensor:
    """Return the normalized channel-space neutral axis used for compensation."""
    basis = color_profile.basis.to(device=device, dtype=torch.float32)
    anchors = color_profile.anchor_lcs.to(device=device, dtype=torch.float32)
    patch_axis = basis @ (anchors[7] - anchors[6])
    channels = int(color_profile.latent_channels)
    patch_size = int(color_profile.patch_size)
    channel_axis = patch_axis.reshape(channels, patch_size, patch_size).mean(dim=(1, 2))
    norm = channel_axis.norm()
    if not torch.isfinite(norm).item() or norm.item() <= 1e-8:
        raise RuntimeError("The calibrated black-to-white axis cannot define a Soft lightness compensation direction.")
    return channel_axis / norm


def _negative_soft_focus_delta(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    sharpness_profile: "LCSSharpnessProfile",
    strength: float,
) -> torch.Tensor:
    """Return the original calibrated negative Soft displacement, before lightness correction."""
    patches, layout = patchify_latents_spatial(
        latents, patch_size=color_profile.patch_size, stride=1
    )
    if patches.shape[-1] != sharpness_profile.direction.numel():
        raise ValueError("Latent patch width does not match calibrated sharpness profile.")
    direction = sharpness_profile.direction.to(device=patches.device, dtype=torch.float32)
    delta_patches = float(strength) * direction.view(1, 1, -1).expand(
        patches.shape[0], patches.shape[1], -1
    )
    delta = unpatchify_latents_spatial(delta_patches, layout)
    return _project_sharpness_delta(delta, color_profile)


def resolve_negative_soft_focus_runtime_gain(
    color_profile: LCSProfile,
    sharpness_profile: "LCSSharpnessProfile",
    runtime_adapter_name: str | None,
    *,
    response_record_authorized: bool = False,
) -> tuple[float, str]:
    """Resolve the temporary Qwen-only negative Soft gain from exact identities.

    The adapter and both calibrated profile fingerprints must match. A shape,
    channel-count or model-family resemblance is never sufficient. The
    function intentionally returns the original 1x gain for every generic,
    future or mismatched VAE path.
    """
    if str(runtime_adapter_name or "") != QWEN_IMAGE_21_RUNTIME_ADAPTER:
        return 1.0, "runtime_adapter_not_qwen_image_21"
    color_fingerprint = str(getattr(color_profile, "vae_fingerprint", ""))
    sharpness_fingerprint = str(getattr(sharpness_profile, "vae_fingerprint", ""))
    if (
        color_fingerprint != QWEN_IMAGE_21_VAE_FINGERPRINT
        or sharpness_fingerprint != QWEN_IMAGE_21_VAE_FINGERPRINT
    ):
        return 1.0, "calibrated_vae_fingerprint_mismatch"
    if not bool(response_record_authorized):
        return 1.0, "valid_qwen_8x_response_record_missing"
    return QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN, "qwen_image_2_1_experimental_visual_validation"


def _negative_soft_latent_compensation(
    latents: torch.Tensor, color_profile: LCSProfile, coefficient: float
) -> torch.Tensor:
    """Create one spatially constant, frame-consistent neutral-axis correction."""
    axis = _soft_lightness_channel_axis(color_profile, device=latents.device)
    amount = float(coefficient)
    if latents.ndim == 4:
        return amount * axis.view(1, -1, 1, 1)
    if latents.ndim == 5:
        return amount * axis.view(1, -1, 1, 1, 1)
    raise ValueError("Soft lightness compensation supports image [B,C,H,W] and video [B,C,T,H,W] latents.")


def _soft_lightness_patch_axis(color_profile: LCSProfile, *, device: torch.device) -> torch.Tensor:
    """Return the full 2x2 patch-space black-to-white direction."""
    basis = color_profile.basis.to(device=device, dtype=torch.float32)
    anchors = color_profile.anchor_lcs.to(device=device, dtype=torch.float32)
    axis = basis @ (anchors[7] - anchors[6])
    norm = axis.norm()
    if not torch.isfinite(norm).item() or norm.item() <= 1e-8:
        raise RuntimeError("The calibrated black-to-white LCS patch axis is degenerate.")
    return axis


def _latent_tone_coordinates(
    latents: torch.Tensor, color_profile: LCSProfile,
) -> tuple[torch.Tensor, object]:
    """Project overlapping latent patches onto the raw black-white LCS axis.

    Do not clamp here. Clamping hides encoder overshoot and creates artificial
    plateaus at the ends of the tonal chart, which makes VAE-specific mapping
    diagnostics impossible. Runtime lookup clamps only after applying the
    calibrated inverse encoder mapping.
    """
    patches, layout = patchify_latents_spatial(
        latents, patch_size=color_profile.patch_size, stride=1
    )
    basis = color_profile.basis.to(device=patches.device, dtype=torch.float32)
    mean = color_profile.mean.to(device=patches.device, dtype=torch.float32)
    anchors = color_profile.anchor_lcs.to(device=patches.device, dtype=torch.float32)
    axis = anchors[7] - anchors[6]
    axis_norm_sq = axis.square().sum().clamp_min(1e-8)
    lcs = (patches - mean.view(1, 1, -1)) @ basis
    tone = ((lcs - anchors[6].view(1, 1, 3)) * axis.view(1, 1, 3)).sum(dim=-1) / axis_norm_sq
    return tone, layout


def _neutral_anchor_vectors(
    encoded_anchor_latents: torch.Tensor, color_profile: LCSProfile,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Measure black/white reference vectors directly in full patch-feature space.

    Each endpoint is a flat achromatic image encoded by the active VAE. The
    median across overlapping spatial patches suppresses boundary/padding
    outliers while retaining the full latent feature vector. No 3D color PCA
    projection is used here.
    """
    patches, _layout = patchify_latents_spatial(
        encoded_anchor_latents, patch_size=color_profile.patch_size, stride=1
    )
    if patches.ndim != 3 or patches.shape[0] != 2:
        raise ValueError(
            "Independent neutral-anchor discovery requires exactly two encoded endpoint images."
        )
    if patches.shape[-1] != color_profile.basis.shape[0]:
        raise ValueError(
            "Neutral-anchor feature width does not match the active LCS patch dimension: "
            f"anchors={patches.shape[-1]}, color_profile={color_profile.basis.shape[0]}."
        )
    vectors = patches.to(torch.float32).median(dim=1).values
    black, white = vectors[0].contiguous(), vectors[1].contiguous()
    span = (white.to(torch.float64) - black.to(torch.float64)).norm().item()
    if not math.isfinite(span) or span <= 1e-8:
        raise RuntimeError(
            f"The VAE encoder did not produce a separable neutral black/white anchor span (norm={span:.6g})."
        )
    return black, white


def _neutral_anchor_tone_coordinates(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    neutral_black_anchor: torch.Tensor,
    neutral_white_anchor: torch.Tensor,
) -> tuple[torch.Tensor, object]:
    """Project latent patches onto an independently encoded neutral endpoint axis.

    Coordinates are normalized so the measured flat black and white anchors
    are exactly 0 and 1. This separates tonal lookup from the truncated 3D LCS
    color basis; a later monotone fit accounts for the VAE's nonlinear response.
    """
    patches, layout = patchify_latents_spatial(
        latents, patch_size=color_profile.patch_size, stride=1
    )
    black = neutral_black_anchor.to(device=patches.device, dtype=torch.float32)
    white = neutral_white_anchor.to(device=patches.device, dtype=torch.float32)
    if patches.shape[-1] != black.numel() or black.shape != white.shape:
        raise ValueError(
            "Latent patches do not match the independent neutral-anchor feature dimension."
        )
    axis = white - black
    span_squared = axis.to(torch.float64).square().sum()
    if not torch.isfinite(span_squared).item() or span_squared.item() <= 1e-16:
        raise RuntimeError("Independent neutral anchors cannot define a finite tonal coordinate.")
    coordinates = ((patches.to(torch.float32) - black.view(1, 1, -1)) * axis.view(1, 1, -1)).sum(dim=-1)
    coordinates = coordinates / float(span_squared.item())
    return coordinates, layout


def _map_latent_coordinates_to_tones(
    coordinates: torch.Tensor, tonal_profile: TonalCompensationProfile,
) -> torch.Tensor:
    """Map raw latent-axis coordinates back to canonical input luminance.

    The fitted inverse mapping is monotonic and VAE-specific. This avoids
    assuming that a unit distance in the LCS projection equals a unit change
    in decoded image luminance.
    """
    if len(tonal_profile.latent_coordinate_knots) < 2:
        raise ValueError("A decoder-measured latent-to-tone mapping is required for tonal interpolation.")
    x = torch.tensor(
        tonal_profile.latent_coordinate_knots,
        device=coordinates.device,
        dtype=torch.float32,
    )
    y = torch.tensor(
        tonal_profile.latent_tone_knots,
        device=coordinates.device,
        dtype=torch.float32,
    )
    flat = coordinates.to(torch.float32).reshape(-1).contiguous()
    clipped = flat.clamp(float(x[0].item()), float(x[-1].item()))
    upper = torch.searchsorted(x, clipped, right=True).clamp(1, x.numel() - 1)
    lower = upper - 1
    x0, x1 = x[lower], x[upper]
    y0, y1 = y[lower], y[upper]
    weight = (clipped - x0) / (x1 - x0).clamp_min(1e-8)
    return (y0 + (y1 - y0) * weight).reshape_as(coordinates)


def _apply_uniform_tonal_coefficients(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    coefficients: torch.Tensor,
    *,
    neutral_axis: torch.Tensor | None = None,
) -> torch.Tensor:
    """Apply one bounded calibration coefficient per image/frame in a batch."""
    patches, layout = patchify_latents_spatial(
        latents, patch_size=color_profile.patch_size, stride=1
    )
    axis = (
        neutral_axis.to(device=patches.device, dtype=torch.float32)
        if neutral_axis is not None
        else _soft_lightness_patch_axis(color_profile, device=patches.device)
    )
    if axis.ndim != 1 or axis.numel() != patches.shape[-1] or not torch.isfinite(axis).all().item():
        raise ValueError("Tonal correction axis must be a finite vector matching the latent patch dimension.")
    values = torch.as_tensor(coefficients, device=patches.device, dtype=patches.dtype)
    if values.ndim == 0:
        values = values.expand(layout.batch_for_patches)
    elif values.ndim == 1 and layout.original_ndim == 5 and values.numel() == layout.original_shape[0]:
        values = values.repeat_interleave(layout.frames)
    if values.ndim != 1 or values.numel() != layout.batch_for_patches:
        raise ValueError(
            "Per-sample tonal coefficients must match the patch batch/frame dimension; "
            f"got {tuple(values.shape)} for {layout.batch_for_patches}.")
    corrected = patches + values.view(-1, 1, 1) * axis.view(1, 1, -1)
    return unpatchify_latents_spatial(corrected, layout)


def _apply_uniform_tonal_coefficient(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    coefficient: float,
    *,
    neutral_axis: torch.Tensor | None = None,
) -> torch.Tensor:
    """Apply one scalar calibration candidate along the measured achromatic axis."""
    return _apply_uniform_tonal_coefficients(
        latents, color_profile, torch.tensor(float(coefficient), device=latents.device),
        neutral_axis=neutral_axis,
    )


def _interpolate_curve(values: torch.Tensor, positions: torch.Tensor, knots: tuple[float, ...]) -> torch.Tensor:
    """Piecewise-linear interpolation over a small canonical 1D calibration grid."""
    knot_tensor = torch.tensor(knots, device=positions.device, dtype=positions.dtype)
    flat = positions.reshape(-1).clamp(float(knots[0]), float(knots[-1]))
    upper = torch.searchsorted(knot_tensor, flat.contiguous(), right=True).clamp(1, len(knots) - 1)
    lower = upper - 1
    x0, x1 = knot_tensor[lower], knot_tensor[upper]
    weight = (flat - x0) / (x1 - x0).clamp_min(1e-8)
    values = values.to(device=positions.device, dtype=positions.dtype)
    y0, y1 = values[lower], values[upper]
    return (y0 + (y1 - y0) * weight).reshape_as(positions)


def _interpolate_safe_tonal_curve(
    values: torch.Tensor,
    safe: torch.Tensor,
    positions: torch.Tensor,
    knots: tuple[float, ...],
) -> tuple[torch.Tensor, torch.Tensor]:
    """Interpolate only through decoder-safe tone support.

    Unsafe knots are not treated as measured zero-valued corrections. A safe
    endpoint tapers to a zero-correction boundary when its adjacent knot is
    unsafe; two unsafe endpoints produce no correction. Values outside the
    measured tone range are not extrapolated.
    """
    if values.ndim != 1 or safe.ndim != 1 or values.numel() != len(knots) or safe.numel() != len(knots):
        raise ValueError("Safe tonal interpolation expects one value and safety flag per tone knot.")
    if len(knots) < 2:
        raise ValueError("Safe tonal interpolation requires at least two tone knots.")

    knot_tensor = torch.as_tensor(knots, device=positions.device, dtype=torch.float32)
    flat = positions.reshape(-1).to(torch.float32)
    values = values.to(device=positions.device, dtype=torch.float32)
    safe = safe.to(device=positions.device, dtype=torch.bool)
    output = torch.zeros_like(flat)
    supported = torch.zeros_like(flat, dtype=torch.bool)

    upper = torch.searchsorted(knot_tensor, flat.contiguous(), right=False)
    safe_upper = upper.clamp(0, len(knots) - 1)
    exact = (upper < len(knots)) & ((knot_tensor[safe_upper] - flat).abs() <= 1e-6)
    if bool(exact.any().item()):
        exact_indices = safe_upper[exact]
        exact_safe = safe.index_select(0, exact_indices)
        exact_values = values.index_select(0, exact_indices)
        output[exact] = torch.where(exact_safe, exact_values, torch.zeros_like(exact_values))
        supported[exact] = exact_safe

    interval = (~exact) & (upper > 0) & (upper < len(knots))
    if bool(interval.any().item()):
        interval_upper = upper[interval]
        interval_lower = interval_upper - 1
        x0 = knot_tensor.index_select(0, interval_lower)
        x1 = knot_tensor.index_select(0, interval_upper)
        weight = ((flat[interval] - x0) / (x1 - x0).clamp_min(1e-8)).clamp(0.0, 1.0)
        lower_safe = safe.index_select(0, interval_lower)
        upper_safe = safe.index_select(0, interval_upper)
        lower_values = values.index_select(0, interval_lower)
        upper_values = values.index_select(0, interval_upper)

        both_safe = lower_safe & upper_safe
        lower_only = lower_safe & ~upper_safe
        upper_only = upper_safe & ~lower_safe
        interpolated = lower_values + (upper_values - lower_values) * weight
        tapered_lower = lower_values * (1.0 - weight)
        tapered_upper = upper_values * weight
        interval_values = torch.where(
            both_safe,
            interpolated,
            torch.where(lower_only, tapered_lower, torch.where(upper_only, tapered_upper,
                                                               torch.zeros_like(interpolated))),
        )
        output[interval] = interval_values
        supported[interval] = lower_safe | upper_safe

    return output.reshape_as(positions), supported.reshape_as(positions)


def _tonal_compensation_lookup(
    tone_positions: torch.Tensor,
    strength: float,
    tonal_profile: TonalCompensationProfile,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Return tone-aware coefficients and their decoder-verified support mask.

    Both dimensions honor the persisted safety mask. Between strength rows,
    corrections interpolate only when both rows support that tone. A single
    safe row tapers to zero at the interval midpoint instead of being extended
    through a failed calibration region.
    """
    strengths = tuple(float(value) for value in tonal_profile.soft_strengths)
    table = tonal_profile.coefficients.to(device=tone_positions.device, dtype=torch.float32)
    safe_table = tonal_profile.safe_mask.to(device=tone_positions.device, dtype=torch.bool)
    if table.shape != safe_table.shape or table.shape != (len(strengths), len(tonal_profile.tone_positions)):
        raise ValueError("Tonal response surface and safety mask dimensions do not match their calibration grids.")

    rows: list[torch.Tensor] = []
    row_support: list[torch.Tensor] = []
    for row_index in range(len(strengths)):
        values, support = _interpolate_safe_tonal_curve(
            table[row_index], safe_table[row_index], tone_positions, tonal_profile.tone_positions
        )
        rows.append(values)
        row_support.append(support)

    strength_abs = abs(float(strength))
    if strength_abs <= strengths[0]:
        scale = max(0.0, min(1.0, strength_abs / max(strengths[0], 1e-8)))
        result = rows[0] * scale
        support = row_support[0] & (strength_abs > 0.0)
    elif strength_abs >= strengths[-1]:
        # Preserve the established top-end clamp; never extrapolate beyond the
        # strongest decoder-measured response row.
        result = rows[-1]
        support = row_support[-1]
    else:
        upper_index = next(index for index, value in enumerate(strengths) if value >= strength_abs)
        lower_index = upper_index - 1
        lower_strength = strengths[lower_index]
        upper_strength = strengths[upper_index]
        span = max(upper_strength - lower_strength, 1e-8)
        weight = (strength_abs - lower_strength) / span
        lower_values, upper_values = rows[lower_index], rows[upper_index]
        lower_support, upper_support = row_support[lower_index], row_support[upper_index]
        both = lower_support & upper_support
        lower_only = lower_support & ~upper_support
        upper_only = upper_support & ~lower_support
        midpoint = (lower_strength + upper_strength) * 0.5
        lower_fade = max(0.0, min(1.0, (midpoint - strength_abs) / max(midpoint - lower_strength, 1e-8)))
        upper_fade = max(0.0, min(1.0, (strength_abs - midpoint) / max(upper_strength - midpoint, 1e-8)))
        result = torch.where(
            both,
            lower_values + (upper_values - lower_values) * weight,
            torch.where(lower_only, lower_values * lower_fade,
                        torch.where(upper_only, upper_values * upper_fade, torch.zeros_like(lower_values))),
        )
        support = both | (lower_only & (lower_fade > 0.0)) | (upper_only & (upper_fade > 0.0))

    result = result.clamp(-TONAL_COMPENSATION_MAX, TONAL_COMPENSATION_MAX)
    return result, support


def _tonal_compensation_amounts(
    tone_positions: torch.Tensor,
    strength: float,
    tonal_profile: TonalCompensationProfile,
) -> torch.Tensor:
    """Return a masked, bounded interpolation of the decoder-measured surface."""
    amounts, _support = _tonal_compensation_lookup(tone_positions, strength, tonal_profile)
    return amounts


def _uniform_tonal_coefficients_from_patch_amounts(
    amounts: torch.Tensor,
    *,
    original: torch.Tensor,
) -> torch.Tensor:
    """Collapse local tone-curve requests to one correction per source image.

    The historical negative Soft Focus path used a spatially constant
    neutral-axis correction.  Averaging the decoder-measured local requests
    retains tone-aware calibration while preventing per-patch correction
    differences from rebuilding local contrast or cancelling diffusion.
    For 5D image/video latents, one coefficient is shared across all frames
    of each source sample so the field remains frame-consistent.
    """
    if amounts.ndim != 2:
        raise ValueError(
            "Per-patch tonal amounts must have shape [B*, windows]; "
            f"got {tuple(amounts.shape)}."
        )
    if original.ndim == 5:
        batch, _channels, frames, _height, _width = original.shape
        if amounts.shape[0] != batch * frames:
            raise ValueError(
                "Tonal patch rows do not match the image/video batch and frame dimensions."
            )
        return amounts.reshape(batch, frames, -1).mean(dim=(1, 2))
    if original.ndim == 4:
        if amounts.shape[0] != original.shape[0]:
            raise ValueError("Tonal patch rows do not match the latent batch dimension.")
        return amounts.mean(dim=1)
    if original.ndim == 3:
        if amounts.shape[0] != 1:
            raise ValueError("Single-image tonal patch rows must have a batch dimension of one.")
        return amounts.mean(dim=1)
    raise ValueError("Uniform tonal compensation supports 3D, 4D or 5D latent tensors.")


def _apply_tonal_compensation(
    softened: torch.Tensor,
    original: torch.Tensor,
    color_profile: LCSProfile,
    tonal_profile: TonalCompensationProfile,
    strength: float,
    *,
    runtime_adapter_name: str | None = None,
) -> tuple[torch.Tensor, str]:
    """Apply decoder-measured tonal compensation as a spatially uniform field.

    Tone coordinates are measured on the pre-Soft latent, matching the
    calibration charts. Per-patch response-curve values are aggregated into
    one coefficient per source image (shared across video frames), then
    applied uniformly through the measured neutral axis. This intentionally
    restores the pre-0.8.8 spatially constant compensation behavior: tonal
    recovery must not undo the diffusion produced by negative Soft Focus.
    """
    has_neutral_anchors = (
        tonal_profile.neutral_black_anchor.numel() > 0
        and tonal_profile.neutral_white_anchor.numel() > 0
    )
    if has_neutral_anchors:
        neutral_black = tonal_profile.neutral_black_anchor.to(
            device=original.device, dtype=torch.float32
        )
        neutral_white = tonal_profile.neutral_white_anchor.to(
            device=original.device, dtype=torch.float32
        )
        axis = neutral_white - neutral_black
        coordinates, _layout = _neutral_anchor_tone_coordinates(
            original, color_profile, neutral_black, neutral_white
        )
    else:
        axis = _soft_lightness_patch_axis(color_profile, device=original.device)
        coordinates, _layout = _latent_tone_coordinates(original, color_profile)

    if tonal_profile.state == "estimated_geometry_fallback":
        if has_neutral_anchors:
            softened_coordinates, _ = _neutral_anchor_tone_coordinates(
                softened, color_profile, neutral_black, neutral_white
            )
        else:
            softened_coordinates, _ = _latent_tone_coordinates(softened, color_profile)
        # Keep the fallback bounded, but use one global coefficient rather
        # than a local patch field so the established soft-focus diffusion
        # remains intact.
        local_amounts = (coordinates - softened_coordinates).clamp(
            -TONAL_GEOMETRY_FALLBACK_MAX, TONAL_GEOMETRY_FALLBACK_MAX
        )
        coefficients = _uniform_tonal_coefficients_from_patch_amounts(
            local_amounts, original=original
        )
        corrected = _apply_uniform_tonal_coefficients(
            softened, color_profile, coefficients, neutral_axis=axis
        )
        return corrected, "estimated_geometry_fallback_uniform"

    if not tonal_profile.available:
        return softened, "unavailable"

    # Use source coordinates rather than softened coordinates. Calibration
    # charts are indexed by the original input tone; measuring after Soft
    # would shift the lookup domain and select a different response bin.
    tones = _map_latent_coordinates_to_tones(coordinates, tonal_profile)
    local_amounts, lookup_support = _tonal_compensation_lookup(tones, strength, tonal_profile)
    coefficients = _uniform_tonal_coefficients_from_patch_amounts(
        local_amounts, original=original
    )
    coefficients = coefficients.clamp(-TONAL_COMPENSATION_MAX, TONAL_COMPENSATION_MAX)
    if tonal_profile.state in {"decoder_verified", "bounded_partial"}:
        patch_count = int(lookup_support.numel())
        support_count = int(lookup_support.sum().item())
        nonzero_request_count = int((local_amounts.abs() > 1e-8).sum().item())
        log.info(
            "[Zuanfilm.Emulsion][runtime][tonal_compensation] LOOKUP adapter=%s policy=%s "
            "strength=%.4f supported_patches=%d/%d nonzero_request_patches=%d/%d "
            "source_coefficients=%d mean_abs=%.7f max_abs=%.7f.",
            runtime_adapter_name or "unknown",
            TONAL_RUNTIME_LOOKUP_POLICY,
            abs(float(strength)),
            support_count,
            patch_count,
            nonzero_request_count,
            patch_count,
            int(coefficients.numel()),
            float(coefficients.abs().mean().item()) if coefficients.numel() else 0.0,
            float(coefficients.abs().max().item()) if coefficients.numel() else 0.0,
        )
    corrected = _apply_uniform_tonal_coefficients(
        softened, color_profile, coefficients, neutral_axis=axis
    )
    return corrected, f"{tonal_profile.state}_uniform_{TONAL_RUNTIME_LOOKUP_POLICY}"


def _luminance_statistics(pixels: torch.Tensor) -> dict[str, torch.Tensor]:
    """Measure mean, tails, texture contrast and clipping for decoded calibration charts."""
    if pixels.ndim != 4 or pixels.shape[1] not in (1, 3):
        raise ValueError("Tonal calibration requires decoded BCHW grayscale or RGB images.")
    if pixels.shape[1] == 1:
        luminance = pixels[:, 0]
    else:
        weights = pixels.new_tensor((0.2126, 0.7152, 0.0722)).view(1, 3, 1, 1)
        luminance = (pixels * weights).sum(dim=1)
    flat = luminance.flatten(1)
    return {
        "mean": flat.mean(dim=1),
        "p02": torch.quantile(flat, 0.02, dim=1),
        "p98": torch.quantile(flat, 0.98, dim=1),
        "std": flat.std(dim=1, unbiased=False),
        "clip_high": (flat >= 0.995).to(torch.float32).mean(dim=1),
        "clip_low": (flat <= 0.005).to(torch.float32).mean(dim=1),
    }


def _iter_tonal_compensation_probe_batches(image_size: int, batch_size: int):
    """Yield matched low-contrast achromatic charts across shadows to near-white.

    Every tone uses the exact same spatial pattern, frequency, orientation and
    phase. Only the mean luminance and its safe contrast envelope vary. This
    prevents spatial-frequency changes from contaminating the measured
    black-to-white latent-coordinate response.
    """
    if image_size < 64 or image_size % 32:
        raise ValueError("Tonal compensation image_size must be >=64 and divisible by 32.")
    if batch_size < 1:
        raise ValueError("Tonal compensation batch_size must be at least 1.")
    axis = torch.linspace(-0.5, 0.5, image_size, dtype=torch.float32)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    pending_images: list[torch.Tensor] = []
    pending_tones: list[float] = []
    frequency = 2.0
    phase = 0.37
    pattern = (
        torch.cos(2.0 * math.pi * frequency * (xx * 0.81 + yy * 0.29) + phase)
        + 0.35 * torch.sin(2.0 * math.pi * (frequency + 1.0) * (yy * 0.67 - xx * 0.23) - phase)
    )
    pattern = pattern / pattern.square().mean().sqrt().clamp_min(1e-6)
    for tone in TONAL_COMPENSATION_TONES:
        contrast = min(0.012, max(0.00015, float(tone) * 0.22), max(0.00015, (1.0 - float(tone)) * 0.18))
        luminance = (float(tone) + contrast * pattern).clamp(0.0, 1.0)
        pending_images.append(luminance.unsqueeze(-1).expand(image_size, image_size, 3).contiguous())
        pending_tones.append(float(tone))
        if len(pending_images) >= batch_size:
            yield pending_images, pending_tones
            pending_images, pending_tones = [], []
    if pending_images:
        yield pending_images, pending_tones


def _weighted_isotonic_regression(
    values: Iterable[float], weights: Iterable[float] | None = None,
) -> tuple[float, ...]:
    """Fit a non-decreasing sequence with weighted pool-adjacent-violators.

    This is intentionally a small CPU-side calibration helper (a few dozen samples),
    not a general optimization dependency. It removes local measurement noise
    without reordering the chart or inventing a descending response.
    """
    measurements = tuple(float(value) for value in values)
    if not measurements or any(not math.isfinite(value) for value in measurements):
        raise ValueError("Isotonic tone fitting requires a non-empty finite measurement sequence.")
    weight_values = tuple(float(value) for value in weights) if weights is not None else (1.0,) * len(measurements)
    if len(weight_values) != len(measurements) or any(
        not math.isfinite(value) or value <= 0.0 for value in weight_values
    ):
        raise ValueError("Isotonic tone-fitting weights must be finite, positive and match the measurements.")

    blocks: list[list[float | int]] = []
    for index, (value, weight) in enumerate(zip(measurements, weight_values)):
        blocks.append([index, index + 1, weight, value * weight])
        while len(blocks) >= 2:
            left, right = blocks[-2], blocks[-1]
            left_mean = float(left[3]) / float(left[2])
            right_mean = float(right[3]) / float(right[2])
            if left_mean <= right_mean:
                break
            blocks[-2:] = [[
                int(left[0]), int(right[1]),
                float(left[2]) + float(right[2]),
                float(left[3]) + float(right[3]),
            ]]

    fitted = [0.0] * len(measurements)
    for start, end, weight, weighted_sum in blocks:
        mean = float(weighted_sum) / float(weight)
        for index in range(int(start), int(end)):
            fitted[index] = mean
    return tuple(fitted)


def _fit_tonal_coordinate_mapping(
    latent_coordinates: Iterable[float],
    tone_positions: Iterable[float] = TONAL_COMPENSATION_TONES,
    weights: Iterable[float] | None = None,
) -> tuple[tuple[float, ...], tuple[float, ...], float, float]:
    """Fit and validate a robust inverse mapping from latent axis to image tone.

    Small local reversals are repaired by isotonic regression. Numerically
    indistinguishable adjacent coordinates are collapsed into weighted
    representative knots. A mapping is rejected only when the remaining
    information is insufficient to identify shadows, midtones and highlights.
    """
    raw = tuple(float(value) for value in latent_coordinates)
    tones = tuple(float(value) for value in tone_positions)
    if len(raw) != len(tones) or len(raw) < 3:
        raise ValueError("Tonal mapping requires matching coordinate/tone arrays with at least three probes.")
    if any(right <= left for left, right in zip(tones, tones[1:])):
        raise ValueError("Tonal mapping input positions must be strictly increasing.")
    if any(not math.isfinite(value) for value in raw):
        raise ValueError("Tonal mapping contains a non-finite latent coordinate.")
    if any(not math.isfinite(value) or not 0.0 <= value <= 1.0 for value in tones):
        raise ValueError("Tonal mapping input tones must be finite values within [0, 1].")
    weight_values = tuple(float(value) for value in weights) if weights is not None else (1.0,) * len(raw)
    if len(weight_values) != len(raw) or any(
        not math.isfinite(value) or value <= 0.0 for value in weight_values
    ):
        raise ValueError("Tonal mapping weights must be finite, positive and match the coordinate grid.")
    raw_span = max(raw) - min(raw)
    if raw_span < 0.05 or raw[-1] <= raw[0]:
        raise ValueError(
            f"Latent black-to-white response is not identifiable (raw_span={raw_span:.6g}, "
            f"first={raw[0]:.6g}, last={raw[-1]:.6g})."
        )

    # When independent neutral endpoints are supplied, they are coordinate
    # definitions, not ordinary noisy observations. Fit only the interior
    # probes, constrain them to the measured [black, white] interval, and pin
    # the two endpoint knots exactly. Including endpoint samples in PAVA and
    # later averaging a boundary plateau can move the stored 0/1 tone labels
    # away from their actual anchors (the failure observed with Qwen 2.1).
    anchored_endpoints = (
        abs(tones[0]) <= 1e-12 and abs(tones[-1] - 1.0) <= 1e-12
    )
    if anchored_endpoints:
        if len(raw) < 5:
            raise ValueError("Anchored tonal fitting requires at least three interior tone probes.")
        interior_fit = _weighted_isotonic_regression(raw[1:-1], weight_values[1:-1])
        fitted = (0.0, *tuple(min(1.0, max(0.0, value)) for value in interior_fit), 1.0)
    else:
        fitted_unbounded = _weighted_isotonic_regression(raw, weight_values)
        fitted = tuple(min(1.0, max(0.0, value)) for value in fitted_unbounded)
    residuals = tuple(fit - measured for fit, measured in zip(fitted, raw))
    fit_rms = math.sqrt(
        sum(weight * value * value for weight, value in zip(weight_values, residuals))
        / sum(weight_values)
    )
    fit_max = max(abs(value) for value in residuals)
    if fit_rms > raw_span * 0.10 or fit_max > raw_span * 0.25:
        raise ValueError(
            "Latent tonal response is too non-monotonic for a trustworthy inverse mapping "
            f"(fit_rms={fit_rms:.6g}, fit_max={fit_max:.6g}, raw_span={raw_span:.6g})."
        )

    collapse_tolerance = max(1e-6, raw_span * 0.001)
    coordinate_knots: list[float] = []
    tone_knots: list[float] = []
    group_coordinates: list[float] = []
    group_tones: list[float] = []
    group_weights: list[float] = []

    def flush_group() -> None:
        if not group_coordinates:
            return
        total_weight = sum(group_weights)
        coordinate_knots.append(
            sum(value * weight for value, weight in zip(group_coordinates, group_weights)) / total_weight
        )
        tone_knots.append(
            sum(value * weight for value, weight in zip(group_tones, group_weights)) / total_weight
        )
        group_coordinates.clear()
        group_tones.clear()
        group_weights.clear()

    if anchored_endpoints:
        # Keep the independently measured endpoint anchors exact. Interior
        # probes that collapse onto an endpoint are not separately identifiable
        # along this scalar axis, so they are absorbed by that endpoint rather
        # than shifting its canonical tone label through a weighted average.
        coordinate_knots.append(0.0)
        tone_knots.append(0.0)
        for coordinate, tone, weight in zip(fitted[1:-1], tones[1:-1], weight_values[1:-1]):
            if coordinate <= collapse_tolerance or coordinate >= 1.0 - collapse_tolerance:
                continue
            # Compare against the first member of the open group, not the
            # previous member. This bounds the total plateau span.
            if group_coordinates and coordinate - group_coordinates[0] > collapse_tolerance:
                flush_group()
            group_coordinates.append(float(coordinate))
            group_tones.append(float(tone))
            group_weights.append(float(weight))
        flush_group()
        coordinate_knots.append(1.0)
        tone_knots.append(1.0)
    else:
        for coordinate, tone, weight in zip(fitted, tones, weight_values):
            # Compare against the first member of the open group, not the previous
            # member, so a long chain cannot exceed the plateau span tolerance.
            if group_coordinates and coordinate - group_coordinates[0] > collapse_tolerance:
                flush_group()
            group_coordinates.append(float(coordinate))
            group_tones.append(float(tone))
            group_weights.append(float(weight))
        flush_group()

    shadow_count = sum(tone <= 0.22 for tone in tone_knots)
    midtone_count = sum(0.22 < tone < 0.70 for tone in tone_knots)
    highlight_count = sum(tone >= 0.70 for tone in tone_knots)
    if tone_knots and (tone_knots[0] > TONAL_COMPENSATION_TONES[1]
                       or tone_knots[-1] < TONAL_COMPENSATION_TONES[-2]):
        raise ValueError(
            "Latent tonal mapping does not cover the required near-black through near-white range "
            f"(first_tone={tone_knots[0]:.6g}, last_tone={tone_knots[-1]:.6g})."
        )
    if len(coordinate_knots) < 10 or shadow_count < 5 or midtone_count < 2 or highlight_count < 3:
        raise ValueError(
            "Latent tonal mapping has insufficient distinct tonal resolution "
            f"(unique={len(coordinate_knots)}/16, shadows={shadow_count}, "
            f"midtones={midtone_count}, highlights={highlight_count}, "
            f"collapse_tolerance={collapse_tolerance:.6g})."
        )
    if any(right - left < 1e-7 for left, right in zip(coordinate_knots, coordinate_knots[1:])):
        raise ValueError("Collapsed latent coordinate knots are not strictly increasing.")
    return tuple(coordinate_knots), tuple(tone_knots), fit_rms, fit_max


def _calibrate_tonal_compensation(
    vae,
    color_profile: LCSProfile,
    sharpness_profile: "LCSSharpnessProfile",
    *,
    image_size: int,
    batch_size: int,
) -> TonalCompensationProfile:
    """Measure tone- and strength-dependent correction candidates through the VAE decoder."""
    requested = ADAPTIVE_CALIBRATION_BUDGET.tonal_maximum_samples
    emit_calibration_rain(log, "SHADOW + HIGHLIGHT RESPONSE", seed=getattr(color_profile, "vae_fingerprint", ""))
    tracker = _CalibrationStageTracker("tonal_compensation", vae, samples_requested=requested)
    _log_stage_start(tracker, image_size=int(image_size), batch_size=int(batch_size))
    neutral_black_anchor: torch.Tensor | None = None
    neutral_white_anchor: torch.Tensor | None = None
    neutral_axis_color_alignment = 0.0

    def geometry_fallback(status: str, reason: str) -> TonalCompensationProfile:
        diagnostic = tracker.finish(status, reason)
        log.warning(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] GEOMETRY_FALLBACK reason=%s; "
            "runtime will use only a clipped measured neutral-axis tone-coordinate restoration "
            "(maximum=%0.5f, neutral_anchors=%s).",
            reason, TONAL_GEOMETRY_FALLBACK_MAX,
            bool(neutral_black_anchor is not None and neutral_white_anchor is not None),
        )
        _log_stage_result(tracker, diagnostic)
        return _empty_tonal_compensation(
            "estimated_geometry_fallback", diagnostic,
            neutral_black_anchor=neutral_black_anchor,
            neutral_white_anchor=neutral_white_anchor,
            neutral_axis_color_alignment=neutral_axis_color_alignment,
        )

    if not tracker.encode_callable:
        return geometry_fallback(
            "skipped_encoder_unavailable",
            f"VAE encode is unavailable ({tracker.vae_class}, {tracker.encode_attribute_type}).",
        )
    if not tracker.decode_callable:
        return geometry_fallback(
            "skipped_decoder_unavailable",
            f"Public VAE.decode() is unavailable; discovered alternatives={tracker.decoder_alternatives}.",
        )

    try:
        # Discover the neutral direction directly from the connected encoder.
        # Flat endpoint probes are kept outside the 3D LCS PCA projection, so
        # the tonal mapping does not inherit the held-out color-subspace error.
        tracker.phase = "encode_independent_neutral_anchors"
        anchor_images = [
            torch.zeros((int(image_size), int(image_size), 3), dtype=torch.float32),
            torch.ones((int(image_size), int(image_size), 3), dtype=torch.float32),
        ]
        tracker.begin_batch(len(anchor_images))
        encoded_anchor_latents = _encode_full_latent_batch(vae, anchor_images, tracker=tracker)
        neutral_black_anchor, neutral_white_anchor = _neutral_anchor_vectors(
            encoded_anchor_latents, color_profile
        )
        direct_neutral_axis = neutral_white_anchor - neutral_black_anchor
        color_neutral_axis = _soft_lightness_patch_axis(color_profile, device=direct_neutral_axis.device)
        neutral_axis_color_alignment = float(
            (torch.dot(direct_neutral_axis, color_neutral_axis).abs()
             / (direct_neutral_axis.norm() * color_neutral_axis.norm()).clamp_min(1e-8)).item()
        )
        log.info(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] NEUTRAL_ANCHORS method=independent_encoder_endpoints "
            "feature_count=%d anchor_span=%.7f color_axis_alignment=%.5f endpoint_coordinates=(0.0,1.0).",
            neutral_black_anchor.numel(), direct_neutral_axis.norm().item(), neutral_axis_color_alignment,
        )
        if neutral_axis_color_alignment < 0.50:
            log.warning(
                "[Zuanfilm.Emulsion][calibration][tonal_compensation] NEUTRAL_AXIS_DIVERGENCE color_axis_alignment=%.5f; "
                "decoder-measured compensation will use the independently measured neutral axis.",
                neutral_axis_color_alignment,
            )
        tracker.complete_batch(len(anchor_images))

        encoded_batches: list[tuple[torch.Tensor, dict[str, torch.Tensor]]] = []
        raw_latent_coordinates: list[float] = []
        coordinate_weights: list[float] = []
        tracker.phase = "encode_tonal_probe_charts"
        for images, tones in _iter_tonal_compensation_probe_batches(int(image_size), int(batch_size)):
            tracker.begin_batch(len(images))
            encoded = _encode_full_latent_batch(vae, images, tracker=tracker)
            source_pixels = _decode_calibration_batch(
                vae, encoded, tracker=tracker, operation="decode_tonal_source"
            )
            source_stats = {key: value.detach().cpu() for key, value in _luminance_statistics(source_pixels).items()}
            encoded_coordinates, _ = _neutral_anchor_tone_coordinates(
                encoded, color_profile, neutral_black_anchor, neutral_white_anchor
            )
            # Median across overlapping patches is less sensitive than a mean
            # to localized VAE texture channels and isolated edge responses.
            coordinate_medians = encoded_coordinates.median(dim=1).values
            coordinate_mads = (encoded_coordinates - coordinate_medians[:, None]).abs().median(dim=1).values
            batch_mad_reference = coordinate_mads.median().clamp_min(1e-4)
            batch_weights = (batch_mad_reference / (coordinate_mads + 1e-4)).square().clamp(0.25, 4.0)
            raw_latent_coordinates.extend(
                float(value) for value in coordinate_medians.detach().cpu().tolist()
            )
            coordinate_weights.extend(float(value) for value in batch_weights.detach().cpu().tolist())
            encoded_batches.append((encoded.detach(), source_stats))
            tracker.complete_batch(len(images))

        coefficient_table = torch.zeros(
            (len(TONAL_COMPENSATION_STRENGTHS), len(TONAL_COMPENSATION_TONES)), dtype=torch.float32
        )
        retention_table = torch.zeros_like(coefficient_table)
        safe_table = torch.zeros_like(coefficient_table, dtype=torch.bool)
        target_table = torch.zeros_like(coefficient_table, dtype=torch.bool)
        candidate_values = tuple(float(v) for v in ADAPTIVE_CALIBRATION_BUDGET.tonal_coarse_coefficients)
        fallback_values = tuple(float(v) for v in ADAPTIVE_CALIBRATION_BUDGET.tonal_fallback_coefficients)
        if len(raw_latent_coordinates) != len(TONAL_COMPENSATION_TONES):
            raise RuntimeError("Tonal calibration did not measure every encoded chart's LCS tone coordinate.")
        log.info(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] RAW_PROBE_GRID requested_tones=%s "
            "raw_lcs_coordinates=%s coordinate_weights=%s.",
            tuple(round(value, 6) for value in TONAL_COMPENSATION_TONES),
            tuple(round(value, 6) for value in raw_latent_coordinates),
            tuple(round(value, 4) for value in coordinate_weights),
        )
        # The independently encoded flat endpoints define the coordinate
        # system exactly. The fitter pins them as hard boundary conditions;
        # interior reliability weights cannot shift black or white when a VAE
        # produces a quantized plateau at either end.
        mapped_coordinates = (0.0, *raw_latent_coordinates, 1.0)
        mapped_tones = (0.0, *TONAL_COMPENSATION_TONES, 1.0)
        mapped_weights = (1.0, *coordinate_weights, 1.0)
        (
            latent_coordinate_knots, latent_tone_knots,
            mapping_fit_rms, mapping_fit_max_error,
        ) = _fit_tonal_coordinate_mapping(
            mapped_coordinates, mapped_tones, weights=mapped_weights
        )
        tracker.complete_verification(len(TONAL_COMPENSATION_TONES))
        log.info(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] TONE_MAPPING_FIT "
            "method=independent_neutral_anchors+weighted_pava endpoint_policy=hard_pinned(0.0,1.0) "
            "raw_knots=%d identifiable_knots=%d fit_rms=%.7f fit_max_error=%.7f "
            "latent_coordinate_knots=%s mapped_tone_knots=%s.",
            len(mapped_coordinates), len(latent_coordinate_knots), mapping_fit_rms,
            mapping_fit_max_error,
            tuple(round(value, 6) for value in latent_coordinate_knots),
            tuple(round(value, 6) for value in latent_tone_knots),
        )
        log.info(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] PROBE_GRID tones=%d strengths=%s "
            "coarse_coefficients=%s adaptive_fallback_coefficients=%s refinement_steps=%d "
            "maximum_samples=%d coefficient_units=fraction_of_black_white_anchor_span "
            "tone_grid=canonical measured_mapping=latent_coordinate_to_requested_tone.",
            len(TONAL_COMPENSATION_TONES), TONAL_COMPENSATION_STRENGTHS, candidate_values,
            fallback_values, ADAPTIVE_CALIBRATION_BUDGET.tonal_refinement_steps,
            ADAPTIVE_CALIBRATION_BUDGET.tonal_maximum_samples,
        )

        def evaluate_tonal_candidate(
            local_index: int,
            stats: dict[str, torch.Tensor],
            tone_offset: int,
            *,
            stats_index: int | None = None,
        ) -> tuple[float, float, bool, bool]:
            """Return score, retention, safety and target status for one measured probe."""
            measured_index = local_index if stats_index is None else int(stats_index)
            tone_coordinate = float(TONAL_COMPENSATION_TONES[tone_offset + local_index])
            source_mean = source_stats["mean"][local_index]
            soft_mean = soft_stats["mean"][local_index]
            source_std = source_stats["std"][local_index]
            source_p02 = source_stats["p02"][local_index]
            source_p98 = source_stats["p98"][local_index]
            measured_mean = stats["mean"][measured_index]
            measured_p02 = stats["p02"][measured_index]
            measured_p98 = stats["p98"][measured_index]
            measured_std = stats["std"][measured_index]
            mean_error = (source_mean - measured_mean).abs()
            p02_error = (source_p02 - measured_p02).abs()
            p98_error = (source_p98 - measured_p98).abs()
            soft_loss = (source_mean - soft_mean).abs()
            if soft_loss.item() <= 1e-5:
                retention = 1.0 if mean_error.item() <= 0.001 else 0.0
            else:
                retention = float((1.0 - mean_error / soft_loss).clamp(0.0, 1.0).item())
            detail_ratio = measured_std / source_std.clamp_min(1e-5)
            detail_safe = (detail_ratio >= 0.75) & (detail_ratio <= 1.25)
            if tone_coordinate <= 0.22:
                tail_safe = p02_error <= torch.maximum(
                    source_p02.new_tensor(0.0005), source_p02.abs() * 0.12
                )
                clip_safe = stats["clip_low"][measured_index] <= source_stats["clip_low"][local_index] + 0.01
            elif tone_coordinate >= 0.70:
                tail_safe = p98_error <= torch.maximum(
                    source_p98.new_tensor(0.004), (1.0 - source_p98).abs() * 0.10
                )
                clip_safe = stats["clip_high"][measured_index] <= source_stats["clip_high"][local_index] + 0.002
            else:
                tail_safe = (p02_error <= 0.008) & (p98_error <= 0.008)
                clip_safe = torch.tensor(True, device=measured_mean.device)
            retention_floor_met = retention >= TONAL_COMPENSATION_MIN_RETENTION
            candidate_safe = bool((detail_safe & tail_safe & clip_safe).item()) and retention_floor_met
            score = float(mean_error.item())
            if tone_coordinate <= 0.22:
                score += 0.35 * float(p02_error.item())
            elif tone_coordinate >= 0.70:
                score += 0.35 * float(p98_error.item())
            target_met = candidate_safe and retention >= SOFT_LIGHTNESS_RETENTION_TARGET
            return score, retention, candidate_safe, target_met

        for strength_index, soft_strength in enumerate(TONAL_COMPENSATION_STRENGTHS):
            tone_offset = 0
            for encoded, source_stats_cpu in encoded_batches:
                count = int(encoded.shape[0])
                tracker.begin_batch(count * len(candidate_values))
                softened = encoded + _negative_soft_focus_delta(
                    encoded, color_profile, sharpness_profile, -float(soft_strength)
                )
                soft_pixels = _decode_calibration_batch(
                    vae, softened, tracker=tracker,
                    operation=f"decode_soft_strength_{soft_strength:g}",
                )
                soft_stats = _luminance_statistics(soft_pixels)
                source_stats = {
                    key: value.to(device=soft_stats["mean"].device, dtype=torch.float32)
                    for key, value in source_stats_cpu.items()
                }
                candidate_stats: dict[float, dict[str, torch.Tensor]] = {0.0: soft_stats}
                for coefficient in candidate_values:
                    if coefficient == 0.0:
                        continue
                    candidate_latents = _apply_uniform_tonal_coefficient(
                        softened, color_profile, coefficient, neutral_axis=direct_neutral_axis
                    )
                    candidate_pixels = _decode_calibration_batch(
                        vae, candidate_latents, tracker=tracker,
                        operation=f"decode_tonal_candidate_{coefficient:+.3f}",
                    )
                    candidate_stats[coefficient] = _luminance_statistics(candidate_pixels)

                best_coefficients = torch.zeros(count, device=softened.device, dtype=torch.float32)
                best_retentions = torch.zeros(count, device=softened.device, dtype=torch.float32)
                best_scores = torch.full((count,), float("inf"), device=softened.device, dtype=torch.float32)
                best_safe = torch.zeros(count, device=softened.device, dtype=torch.bool)
                best_target = torch.zeros(count, device=softened.device, dtype=torch.bool)
                for local_index in range(count):
                    for coefficient in candidate_values:
                        score, retention, candidate_safe, target_met = evaluate_tonal_candidate(
                            local_index, candidate_stats[coefficient], tone_offset
                        )
                        should_select = candidate_safe and (
                            (target_met and not bool(best_target[local_index].item()))
                            or (
                                target_met == bool(best_target[local_index].item())
                                and score + 1e-8 < float(best_scores[local_index].item())
                            )
                        )
                        if should_select:
                            best_coefficients[local_index] = coefficient
                            best_retentions[local_index] = retention
                            best_scores[local_index] = score
                            best_safe[local_index] = True
                            best_target[local_index] = target_met

                tracker.complete_batch(count * len(candidate_values))
                tracker.complete_verification(count * len(candidate_values))

                # Spend the two intermediate coefficients only on samples whose
                # coarse measurements did not meet the 97% target. The subset is
                # decoded as a compact batch; already-passing tone cells incur no
                # fallback cost.
                fallback_indices = torch.where(~best_target)[0]
                if fallback_indices.numel():
                    fallback_latents = softened.index_select(0, fallback_indices)
                    tracker.begin_batch(int(fallback_indices.numel()) * len(fallback_values))
                    for coefficient in fallback_values:
                        candidate_latents = _apply_uniform_tonal_coefficient(
                            fallback_latents, color_profile, coefficient, neutral_axis=direct_neutral_axis
                        )
                        candidate_pixels = _decode_calibration_batch(
                            vae, candidate_latents, tracker=tracker,
                            operation=f"decode_tonal_adaptive_fallback_{coefficient:+.3f}",
                        )
                        measured = _luminance_statistics(candidate_pixels)
                        # Expand only the small selected subset into the local
                        # batch index space. Values outside fallback_indices are
                        # never considered when selecting a candidate.
                        expanded = {key: value.clone() for key, value in soft_stats.items()}
                        for key, value in measured.items():
                            expanded[key].index_copy_(0, fallback_indices, value)
                        candidate_stats[coefficient] = expanded
                    tracker.complete_batch(int(fallback_indices.numel()) * len(fallback_values))
                    tracker.complete_verification(int(fallback_indices.numel()) * len(fallback_values))
                    for local_tensor in fallback_indices:
                        local_index = int(local_tensor.item())
                        for coefficient in fallback_values:
                            score, retention, candidate_safe, target_met = evaluate_tonal_candidate(
                                local_index, candidate_stats[coefficient], tone_offset
                            )
                            should_select = candidate_safe and (
                                (target_met and not bool(best_target[local_index].item()))
                                or (
                                    target_met == bool(best_target[local_index].item())
                                    and score + 1e-8 < float(best_scores[local_index].item())
                                )
                            )
                            if should_select:
                                best_coefficients[local_index] = coefficient
                                best_retentions[local_index] = retention
                                best_scores[local_index] = score
                                best_safe[local_index] = True
                                best_target[local_index] = target_met

                start_index = tone_offset
                end_index = tone_offset + count
                refine_mask = torch.zeros(count, device=softened.device, dtype=torch.bool)
                lower = torch.zeros(count, device=softened.device, dtype=torch.float32)
                upper = torch.zeros_like(lower)
                lower_residual = torch.zeros_like(lower)
                sorted_candidates = sorted(candidate_stats)
                fallback_set = set(int(value) for value in fallback_indices.detach().cpu().tolist())
                for local_index in range(count):
                    # A safe candidate already meeting the retention target is
                    # final; no refinement decode is needed for that cell.
                    if bool(best_target[local_index].item()):
                        continue
                    measured_candidates = [
                        value for value in sorted_candidates
                        if value not in fallback_values or local_index in fallback_set
                    ]
                    residuals = {
                        coefficient: float((
                            source_stats["mean"][local_index]
                            - candidate_stats[coefficient]["mean"][local_index]
                        ).item())
                        for coefficient in measured_candidates
                    }
                    brackets = []
                    for left_coefficient, right_coefficient in zip(
                        measured_candidates, measured_candidates[1:]
                    ):
                        left_residual = residuals[left_coefficient]
                        right_residual = residuals[right_coefficient]
                        if abs(left_residual) <= 1e-7 or abs(right_residual) <= 1e-7:
                            continue
                        if (left_residual < 0.0) != (right_residual < 0.0):
                            selected = float(best_coefficients[local_index].item())
                            distance = abs((left_coefficient + right_coefficient) * 0.5 - selected)
                            brackets.append((distance, abs(right_coefficient - left_coefficient),
                                             left_coefficient, right_coefficient, left_residual))
                    if brackets:
                        _, _, left_coefficient, right_coefficient, left_residual = min(brackets)
                        lower[local_index] = left_coefficient
                        upper[local_index] = right_coefficient
                        lower_residual[local_index] = left_residual
                        refine_mask[local_index] = True

                if bool(refine_mask.any().item()):
                    for refinement_index in range(ADAPTIVE_CALIBRATION_BUDGET.tonal_refinement_steps):
                        selected_indices = torch.where(refine_mask)[0]
                        midpoint = (lower.index_select(0, selected_indices) + upper.index_select(0, selected_indices)) * 0.5
                        selected_softened = softened.index_select(0, selected_indices)
                        refined_latents = _apply_uniform_tonal_coefficients(
                            selected_softened, color_profile, midpoint, neutral_axis=direct_neutral_axis
                        )
                        tracker.begin_batch(int(selected_indices.numel()))
                        refined_pixels = _decode_calibration_batch(
                            vae, refined_latents, tracker=tracker,
                            operation=f"decode_tonal_refinement_{refinement_index + 1}",
                        )
                        refined_stats = _luminance_statistics(refined_pixels)
                        for measured_index, local_tensor in enumerate(selected_indices):
                            local_index = int(local_tensor.item())
                            score, retention, candidate_safe, target_met = evaluate_tonal_candidate(
                                local_index, refined_stats, tone_offset, stats_index=measured_index
                            )
                            if candidate_safe and score + 1e-8 < float(best_scores[local_index].item()):
                                best_coefficients[local_index] = midpoint[measured_index]
                                best_retentions[local_index] = retention
                                best_scores[local_index] = score
                                best_safe[local_index] = True
                                best_target[local_index] = target_met
                            mid_residual = float((
                                source_stats["mean"][local_index] - refined_stats["mean"][measured_index]
                            ).item())
                            if (mid_residual < 0.0) == (float(lower_residual[local_index].item()) < 0.0):
                                lower[local_index] = midpoint[measured_index]
                                lower_residual[local_index] = mid_residual
                            else:
                                upper[local_index] = midpoint[measured_index]
                            if best_target[local_index]:
                                refine_mask[local_index] = False
                        tracker.complete_batch(int(selected_indices.numel()))
                        tracker.complete_verification(int(selected_indices.numel()))
                        if not bool(refine_mask.any().item()):
                            break

                coefficient_table[strength_index, start_index:end_index] = best_coefficients.detach().cpu()
                retention_table[strength_index, start_index:end_index] = best_retentions.detach().cpu()
                safe_table[strength_index, start_index:end_index] = best_safe.detach().cpu()
                target_table[strength_index, start_index:end_index] = best_target.detach().cpu()
                tone_offset += count

        # Keep each response curve bounded and retain all per-tone decoder
        # measurements. Interpolation at runtime is continuous between knots.
        target_fraction = float(target_table.to(torch.float32).mean().item())
        selected_fraction = float((coefficient_table.abs() > 0).to(torch.float32).mean().item())
        state = "decoder_verified" if target_fraction >= 0.95 else "bounded_partial"
        sample_count = len(TONAL_COMPENSATION_TONES) * len(TONAL_COMPENSATION_STRENGTHS)
        reason = (
            f"Decoder-tested tonal response surface completed; target_bins={int(target_table.sum())}/"
            f"{target_table.numel()}, nonzero_safe_bins={int((coefficient_table.abs() > 0).sum())}/"
            f"{coefficient_table.numel()}, target_fraction={target_fraction:.4f}, "
            f"nonzero_fraction={selected_fraction:.4f}."
        )
        diagnostic = tracker.finish(state, reason)
        _log_stage_result(tracker, diagnostic)
        log.info(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] CURVE_READY state=%s tones=%d strengths=%d "
            "target_bins=%d/%d nonzero_bins=%d shadow_bins=%d highlight_bins=%d.",
            state, len(TONAL_COMPENSATION_TONES), len(TONAL_COMPENSATION_STRENGTHS),
            int(target_table.sum().item()), target_table.numel(),
            int((coefficient_table.abs() > 0).sum().item()),
            sum(value <= 0.22 for value in TONAL_COMPENSATION_TONES),
            sum(value >= 0.70 for value in TONAL_COMPENSATION_TONES),
        )
        result = TonalCompensationProfile(
            tone_positions=TONAL_COMPENSATION_TONES,
            soft_strengths=TONAL_COMPENSATION_STRENGTHS,
            coefficients=coefficient_table,
            retention=retention_table,
            safe_mask=safe_table,
            target_mask=target_table,
            state=state,
            sample_count=sample_count,
            diagnostics=diagnostic,
            latent_coordinate_knots=latent_coordinate_knots,
            latent_tone_knots=latent_tone_knots,
            tone_mapping_fit_rms=mapping_fit_rms,
            tone_mapping_fit_max_error=mapping_fit_max_error,
            neutral_black_anchor=neutral_black_anchor.detach().to("cpu", torch.float32).contiguous(),
            neutral_white_anchor=neutral_white_anchor.detach().to("cpu", torch.float32).contiguous(),
            neutral_axis_color_alignment=neutral_axis_color_alignment,
        )
        result.validate()
        return result
    except Exception as exc:
        diagnostic = tracker.finish(
            "failed", str(exc), error_type=type(exc).__name__, failed_operation=tracker.phase
        )
        log.exception(
            "[Zuanfilm.Emulsion][calibration][tonal_compensation] FAILED operation=%s samples_completed=%d/%d; "
            "switching to bounded geometry fallback.",
            diagnostic.failed_operation, diagnostic.samples_completed, diagnostic.samples_requested,
        )
        _log_stage_result(tracker, diagnostic)
        return _empty_tonal_compensation(
            "estimated_geometry_fallback", diagnostic,
            neutral_black_anchor=neutral_black_anchor,
            neutral_white_anchor=neutral_white_anchor,
            neutral_axis_color_alignment=neutral_axis_color_alignment,
        )


def _calibrate_negative_soft_lightness_compensation(
    vae,
    color_profile: LCSProfile,
    sharpness_profile: "LCSSharpnessProfile",
    *,
    image_size: int,
    batch_size: int,
) -> tuple[float, float, float, int, bool, CalibrationStageDiagnostics]:
    """Legacy scalar-calibration regression reference; not used by production.

    The 0.8.8-alpha runtime and calibration lifecycle use
    :func:`_calibrate_tonal_compensation` instead. This retained helper exists
    only so the historical bounded scalar behavior and its failure diagnostics
    remain covered by regression tests; do not wire it into active calibration.
    """
    tracker = _CalibrationStageTracker("negative_soft_lightness", vae, samples_requested=7)
    _log_stage_start(tracker, image_size=int(image_size), batch_size=int(batch_size))
    if not tracker.encode_callable:
        reason = (
            f"VAE encode method is unavailable or not callable (vae_class={tracker.vae_class}, "
            f"encode_attribute_type={tracker.encode_attribute_type}, "
            f"encode_attribute_error={tracker.encode_attribute_error or 'none'})."
        )
        diagnostic = tracker.finish("skipped_encoder_unavailable", reason)
        _log_stage_result(tracker, diagnostic)
        return 0.0, 0.0, 0.0, 0, False, diagnostic
    if not tracker.decode_callable:
        reason = (
            "Public VAE.decode() is unavailable or not callable; decoder-based compensation requires an image-space measurement. "
            f"vae_class={tracker.vae_class}, decode_attribute_type={tracker.decode_attribute_type}, "
            f"decode_attribute_error={tracker.decode_attribute_error or 'none'}, "
            f"callable_decode_alternatives={tracker.decoder_alternatives}."
        )
        status = (
            "decoder_attribute_access_failed"
            if tracker.decode_attribute_error and not tracker.decode_attribute_error.startswith("AttributeError:")
            else "skipped_decoder_unavailable"
        )
        diagnostic = tracker.finish(status, reason)
        log.warning("[Zuanfilm.Emulsion][calibration][negative_soft_lightness] SKIPPED: %s", reason)
        _log_stage_result(tracker, diagnostic)
        return 0.0, 0.0, 0.0, 0, False, diagnostic

    epsilon = float(SOFT_LIGHTNESS_PROBE_EPSILON)
    coefficient_candidates: list[torch.Tensor] = []
    loss_values: list[torch.Tensor] = []
    retained_latents: list[torch.Tensor] = []
    retained_source_means: list[torch.Tensor] = []
    retained_soft_means: list[torch.Tensor] = []
    measured_loss = 0.0
    retention = 0.0
    axis = None

    try:
        tracker.phase = "derive_neutral_lightness_axis"
        axis = _soft_lightness_channel_axis(color_profile, device=torch.device("cpu"))
        log.info(
            "[Zuanfilm.Emulsion][calibration][negative_soft_lightness] NEUTRAL_AXIS_READY shape=%s norm=%.7f "
            "epsilon=%.6f target_retention=%.4f max_coefficient=%.5f.",
            tuple(axis.shape), float(axis.norm().item()), epsilon,
            SOFT_LIGHTNESS_RETENTION_TARGET, SOFT_LIGHTNESS_COMPENSATION_MAX,
        )
        for images in _iter_soft_lightness_probe_batches(int(image_size), int(batch_size)):
            tracker.begin_batch(len(images))
            encoded = _encode_full_latent_batch(vae, images, tracker=tracker)
            delta = _negative_soft_focus_delta(
                encoded, color_profile, sharpness_profile, SOFT_LIGHTNESS_CALIBRATION_STRENGTH
            )
            softened = encoded + delta
            axis_on_device = axis.to(device=softened.device, dtype=torch.float32)
            axis_broadcast = axis_on_device.view((1, -1) + (1,) * (softened.ndim - 2))
            plus_epsilon = softened + epsilon * axis_broadcast

            source_pixels = _decode_calibration_batch(
                vae, encoded, tracker=tracker, operation="decode_source"
            )
            soft_pixels = _decode_calibration_batch(
                vae, softened, tracker=tracker, operation="decode_negative_soft"
            )
            epsilon_pixels = _decode_calibration_batch(
                vae, plus_epsilon, tracker=tracker, operation="decode_neutral_axis_epsilon_probe"
            )
            source_mean = mean_per_source_sample(
                _decoded_mean_luminance(source_pixels), int(encoded.shape[0])
            )
            soft_mean = mean_per_source_sample(
                _decoded_mean_luminance(soft_pixels), int(encoded.shape[0])
            )
            epsilon_mean = mean_per_source_sample(
                _decoded_mean_luminance(epsilon_pixels), int(encoded.shape[0])
            )
            sensitivity = (epsilon_mean - soft_mean) / epsilon
            loss = source_mean - soft_mean
            valid = sensitivity.abs() > 1e-5
            if valid.any().item():
                candidates = (SOFT_LIGHTNESS_RETENTION_TARGET * loss[valid]) / sensitivity[valid]
                finite = torch.isfinite(candidates)
                if finite.any().item():
                    coefficient_candidates.append(candidates[finite].detach().cpu())
            loss_values.append(loss.detach().cpu())
            retained_latents.append(softened.detach())
            retained_source_means.append(source_mean.detach().cpu())
            retained_soft_means.append(soft_mean.detach().cpu())
            tracker.complete_batch(len(images))

        samples = tracker.samples_completed
        measured_loss = float(torch.cat(loss_values).abs().mean().item()) if loss_values else 0.0
        if samples < 4 or not coefficient_candidates:
            reason = (
                f"Insufficient valid decoder sensitivity measurements: completed_samples={samples}, "
                f"valid_coefficient_batches={len(coefficient_candidates)}."
            )
            diagnostic = tracker.finish("insufficient_sensitivity", reason)
            log.warning("[Zuanfilm.Emulsion][calibration][negative_soft_lightness] %s", reason)
            _log_stage_result(tracker, diagnostic)
            return 0.0, measured_loss, 0.0, samples, False, diagnostic

        coefficient = float(torch.cat(coefficient_candidates).median().item())
        if not math.isfinite(coefficient) or abs(coefficient) > SOFT_LIGHTNESS_COMPENSATION_MAX:
            reason = (
                f"Estimated coefficient {coefficient:.6f} exceeds safety bound "
                f"+/-{SOFT_LIGHTNESS_COMPENSATION_MAX:.6f}."
            )
            diagnostic = tracker.finish("rejected_safety_bound", reason)
            log.warning("[Zuanfilm.Emulsion][calibration][negative_soft_lightness] %s", reason)
            _log_stage_result(tracker, diagnostic)
            return 0.0, measured_loss, 0.0, samples, False, diagnostic

        # Verify the robust median coefficient against all probes before storing it.
        residuals: list[torch.Tensor] = []
        total_losses: list[torch.Tensor] = []
        for softened, source_mean, soft_mean in zip(
            retained_latents, retained_source_means, retained_soft_means
        ):
            corrected = softened + _negative_soft_latent_compensation(
                softened, color_profile, coefficient
            )
            corrected_pixels = _decode_calibration_batch(
                vae, corrected, tracker=tracker, operation="decode_soft_plus_compensation"
            )
            corrected_mean = _decoded_mean_luminance(corrected_pixels).detach().cpu()
            residuals.append((source_mean - corrected_mean).abs())
            total_losses.append((source_mean - soft_mean).abs())
            tracker.complete_verification(int(source_mean.numel()))

        mean_loss = float(torch.cat(total_losses).mean().item())
        if mean_loss <= 1e-5:
            retention = 1.0
        else:
            retention = 1.0 - float(torch.cat(residuals).mean().item()) / mean_loss
        retention = max(0.0, min(1.0, retention))
        measured_loss = float(torch.cat(loss_values).abs().mean().item())
        if not all(math.isfinite(value) for value in (coefficient, measured_loss, retention)):
            raise ValueError("Negative Soft lightness calibration produced non-finite measurements.")
        if retention < SOFT_LIGHTNESS_RETENTION_MINIMUM:
            reason = (
                f"Decoded lightness retention {retention:.4f} is below the "
                f"{SOFT_LIGHTNESS_RETENTION_MINIMUM:.4f} acceptance floor."
            )
            diagnostic = tracker.finish("rejected_retention_floor", reason)
            log.warning("[Zuanfilm.Emulsion][calibration][negative_soft_lightness] %s", reason)
            _log_stage_result(tracker, diagnostic)
            return 0.0, measured_loss, retention, samples, False, diagnostic

        diagnostic = tracker.finish("completed", "Decoder-based lightness compensation accepted.")
        _log_stage_result(tracker, diagnostic)
        log.info(
            "[Zuanfilm.Emulsion][calibration][negative_soft_lightness] ACCEPTED coefficient=%.7f "
            "decoded_loss=%.7f retention=%.4f target=%.4f verified_samples=%d.",
            coefficient, measured_loss, retention, SOFT_LIGHTNESS_RETENTION_TARGET,
            diagnostic.samples_verified,
        )
        return coefficient, measured_loss, retention, samples, True, diagnostic
    except Exception as exc:
        partial_loss = (
            float(torch.cat(loss_values).abs().mean().item()) if loss_values else measured_loss
        )
        diagnostic = tracker.finish(
            "failed", str(exc), error_type=type(exc).__name__, failed_operation=tracker.phase
        )
        log.exception(
            "[Zuanfilm.Emulsion][calibration][negative_soft_lightness] FAILED operation=%s "
            "completed_samples=%d attempted_samples=%d encode_calls=%d decode_calls=%d. "
            "Original negative Soft behavior remains active; no compensation will be applied.",
            diagnostic.failed_operation, diagnostic.samples_completed, diagnostic.samples_attempted,
            diagnostic.encode_calls, diagnostic.decode_calls,
        )
        _log_stage_result(tracker, diagnostic)
        return 0.0, partial_loss, retention, diagnostic.samples_completed, False, diagnostic

def _prepare_calibration_decoder_input(vae, latents: torch.Tensor) -> tuple[torch.Tensor, str]:
    """Backward-compatible alias for the shared VAE decoder input adapter."""
    from .vae_bridge import prepare_decoder_latents
    return prepare_decoder_latents(vae, latents)


def _decode_calibration_batch(
    vae,
    latents: torch.Tensor,
    *,
    tracker: _CalibrationStageTracker | None = None,
    operation: str = "vae.decode",
) -> torch.Tensor:
    """Decode and normalize BCHW/BCTHW latents to frame-flattened BCHW pixels."""
    decoded = decode_latents(vae, latents, tracker=tracker, operation=operation)
    return decoded.pixels


def _image_microdetail_energy(pixels: torch.Tensor, latent_shape: tuple[int, ...]) -> torch.Tensor:
    """Measure image-space energy at the scale corresponding to latent sigma 0.60."""
    if pixels.ndim != 4 or pixels.shape[1] not in (1, 3):
        raise ValueError("Microdetail image measurements require BCHW grayscale or RGB pixels.")
    if pixels.shape[1] == 1:
        luminance = pixels
    else:
        weights = pixels.new_tensor((0.2126, 0.7152, 0.0722)).view(1, 3, 1, 1)
        luminance = (pixels * weights).sum(dim=1, keepdim=True)
    latent_height, latent_width = int(latent_shape[-2]), int(latent_shape[-1])
    scale_y = float(pixels.shape[-2]) / max(1, latent_height)
    scale_x = float(pixels.shape[-1]) / max(1, latent_width)
    sigma = max(0.75, 0.60 * math.sqrt(scale_x * scale_y))
    high_band = luminance - _gaussian_blur_detail(luminance, sigma=sigma)
    high_band = high_band - high_band.mean(dim=(-2, -1), keepdim=True)
    return high_band.square().mean(dim=(-2, -1)).sqrt().flatten()


def _frequency_band_energy(
    pixels: torch.Tensor, *, frequency_low: float, frequency_high: float,
) -> torch.Tensor:
    """Return per-image RMS energy inside a radial spatial-frequency band.

    Frequencies are cycles across the full image, matching the synthetic chart
    generator. This keeps microtexture, fine-detail and medium-structure
    measurements independent instead of using one generic high-pass energy
    measure for all three bands.
    """
    if pixels.ndim != 4 or pixels.shape[1] not in (1, 3):
        raise ValueError("Frequency-band measurements require BCHW grayscale or RGB pixels.")
    low, high = float(frequency_low), float(frequency_high)
    if not (math.isfinite(low) and math.isfinite(high) and 0.0 <= low < high):
        raise ValueError("Frequency-band bounds must be finite and satisfy 0 <= low < high.")
    if pixels.shape[1] == 1:
        luminance = pixels[:, 0]
    else:
        weights = pixels.new_tensor((0.2126, 0.7152, 0.0722)).view(1, 3, 1, 1)
        luminance = (pixels * weights).sum(dim=1)
    luminance = luminance - luminance.mean(dim=(-2, -1), keepdim=True)
    height, width = int(luminance.shape[-2]), int(luminance.shape[-1])
    fy = torch.fft.fftfreq(height, d=1.0 / height, device=pixels.device)
    fx = torch.fft.fftfreq(width, d=1.0 / width, device=pixels.device)
    radial = torch.sqrt(fy[:, None].square() + fx[None, :].square())
    mask = (radial >= low) & (radial <= high)
    if int(mask.sum().item()) < 2:
        raise ValueError(
            f"Frequency band [{low:g},{high:g}] has insufficient Fourier support for {height}x{width} images."
        )
    spectrum = torch.fft.fft2(luminance, norm="ortho")
    power = spectrum.abs().square()
    energy = power[:, mask].sum(dim=-1) / float(mask.sum().item())
    return energy.clamp_min(0.0).sqrt()


def _calibrate_microdetail_reconstruction(
    vae,
    color_profile: LCSProfile,
    sharpness_profile: "LCSSharpnessProfile",
    *,
    image_size: int,
    batch_size: int,
    encoded_microdetail_latents: list[torch.Tensor] | None = None,
    encoded_microdetail_inputs: list[torch.Tensor] | None = None,
) -> tuple[float, float, float, int, bool, CalibrationStageDiagnostics]:
    """Measure decoded microtexture response and persist the exact stage outcome."""
    tracker = _CalibrationStageTracker("microdetail_reconstruction", vae, samples_requested=8)
    _log_stage_start(tracker, image_size=int(image_size), batch_size=int(batch_size))
    has_reused_latents = encoded_microdetail_latents is not None or encoded_microdetail_inputs is not None
    if has_reused_latents and (
        encoded_microdetail_latents is None or encoded_microdetail_inputs is None
        or len(encoded_microdetail_latents) != len(encoded_microdetail_inputs)
    ):
        diagnostic = tracker.finish(
            "invalid_reused_probes", "Pre-encoded microdetail latents and source images must be paired."
        )
        _log_stage_result(tracker, diagnostic)
        return 0.0, 0.0, 0.0, 0, False, diagnostic
    if not has_reused_latents and not tracker.encode_callable:
        reason = (
            f"VAE encode method is unavailable or not callable (vae_class={tracker.vae_class}, "
            f"encode_attribute_type={tracker.encode_attribute_type}, "
            f"encode_attribute_error={tracker.encode_attribute_error or 'none'})."
        )
        diagnostic = tracker.finish("skipped_encoder_unavailable", reason)
        _log_stage_result(tracker, diagnostic)
        return 0.0, 0.0, 0.0, 0, False, diagnostic
    if not tracker.decode_callable:
        reason = (
            "Public VAE.decode() is unavailable or not callable; image-space microdetail validation requires decoded probes. "
            f"vae_class={tracker.vae_class}, decode_attribute_type={tracker.decode_attribute_type}, "
            f"decode_attribute_error={tracker.decode_attribute_error or 'none'}, "
            f"callable_decode_alternatives={tracker.decoder_alternatives}."
        )
        status = (
            "decoder_attribute_access_failed"
            if tracker.decode_attribute_error and not tracker.decode_attribute_error.startswith("AttributeError:")
            else "skipped_decoder_unavailable"
        )
        diagnostic = tracker.finish(status, reason)
        log.warning("[Zuanfilm.Emulsion][calibration][microdetail_reconstruction] SKIPPED: %s", reason)
        _log_stage_result(tracker, diagnostic)
        return 0.0, 0.0, 0.0, 0, False, diagnostic

    baseline_profile = replace(sharpness_profile, microdetail_reconstruction_confidence=0.0)
    candidate_profile = replace(sharpness_profile, microdetail_reconstruction_confidence=1.0)
    baseline_ratios: list[torch.Tensor] = []
    candidate_ratios: list[torch.Tensor] = []

    try:
        if has_reused_latents:
            assert encoded_microdetail_latents is not None and encoded_microdetail_inputs is not None
            if len(encoded_microdetail_latents) < 4:
                raise ValueError("At least four pre-encoded microtexture probes are required.")
            probe_batches = []
            for start in range(0, len(encoded_microdetail_latents), max(1, int(batch_size))):
                end = min(len(encoded_microdetail_latents), start + max(1, int(batch_size)))
                probe_batches.append((
                    encoded_microdetail_inputs[start:end],
                    torch.cat(encoded_microdetail_latents[start:end], dim=0),
                ))
        else:
            generated_batches = []
            for images, band_names in _iter_texture_probe_batches(int(image_size), int(batch_size)):
                selected_images = [
                    image for image, band_name in zip(images, band_names)
                    if band_name == "microtexture"
                ]
                if selected_images:
                    generated_batches.append((selected_images, None))
            probe_batches = generated_batches

        for selected_images, reused_latent in probe_batches:
            tracker.begin_batch(len(selected_images))
            latent = (
                reused_latent.to(device="cpu", dtype=torch.float32)
                if reused_latent is not None
                else _encode_full_latent_batch(vae, selected_images, tracker=tracker)
            )
            baseline_latent = apply_sharpness_to_latents(
                latent, color_profile, baseline_profile, strength=5.0
            )
            candidate_latent = apply_sharpness_to_latents(
                latent, color_profile, candidate_profile, strength=5.0
            )
            baseline_pixels = _decode_calibration_batch(
                vae, baseline_latent, tracker=tracker, operation="decode_baseline_microdetail"
            )
            candidate_pixels = _decode_calibration_batch(
                vae, candidate_latent, tracker=tracker, operation="decode_candidate_microdetail"
            )

            source_pixels = torch.stack(selected_images, dim=0).permute(0, 3, 1, 2).to(
                device=baseline_pixels.device, dtype=torch.float32
            )
            if tuple(source_pixels.shape[-2:]) != tuple(baseline_pixels.shape[-2:]):
                source_pixels = F.interpolate(
                    source_pixels, size=baseline_pixels.shape[-2:], mode="bilinear", align_corners=False
                )
            if tuple(candidate_pixels.shape[-2:]) != tuple(baseline_pixels.shape[-2:]):
                candidate_pixels = F.interpolate(
                    candidate_pixels, size=baseline_pixels.shape[-2:], mode="bilinear", align_corners=False
                )

            source_energy = _image_microdetail_energy(source_pixels, tuple(latent.shape)).clamp_min(1e-7)
            baseline_energy = mean_per_source_sample(
                _image_microdetail_energy(baseline_pixels, tuple(latent.shape)), int(latent.shape[0])
            )
            candidate_energy = mean_per_source_sample(
                _image_microdetail_energy(candidate_pixels, tuple(latent.shape)), int(latent.shape[0])
            )
            baseline_ratios.append(baseline_energy / source_energy)
            candidate_ratios.append(candidate_energy / source_energy)
            tracker.complete_batch(len(selected_images))
            # A microdetail sample is verified only after both decoder outputs
            # have been normalized and its source/baseline/candidate energies
            # have been measured. Earlier releases completed the decoder calls
            # but left this counter at zero, making the report look unverified.
            tracker.complete_verification(len(selected_images))

        sample_count = tracker.samples_completed
        if sample_count < 4 or not baseline_ratios or not candidate_ratios:
            reason = (
                f"Insufficient completed microdetail probes: samples={sample_count}/"
                f"{tracker.samples_requested}."
            )
            diagnostic = tracker.finish("insufficient_samples", reason)
            log.warning("[Zuanfilm.Emulsion][calibration][microdetail_reconstruction] %s", reason)
            _log_stage_result(tracker, diagnostic)
            return 0.0, 0.0, 0.0, sample_count, False, diagnostic

        baseline_ratio = float(torch.cat(baseline_ratios).mean().item())
        candidate_ratio = float(torch.cat(candidate_ratios).mean().item())
        incremental_response = candidate_ratio - baseline_ratio
        remaining_headroom = max(MICRODETAIL_RECONSTRUCTION_TARGET_RATIO - baseline_ratio, 0.0)
        confidence = (
            max(0.0, min(1.0, remaining_headroom / incremental_response))
            if incremental_response > 1e-6 else 0.0
        )
        if not all(math.isfinite(value) for value in (baseline_ratio, candidate_ratio, confidence)):
            raise ValueError("Microdetail reconstruction measurement produced a non-finite ratio.")
        if baseline_ratio >= MICRODETAIL_RECONSTRUCTION_TARGET_RATIO:
            reason = (
                f"Decoded baseline microdetail ratio {baseline_ratio:.4f} already meets/exceeds "
                f"the {MICRODETAIL_RECONSTRUCTION_TARGET_RATIO:.4f} target; additional top-end boost is disabled."
            )
        elif incremental_response <= 1e-6:
            reason = "The measured candidate did not provide positive incremental microdetail response; boost is disabled."
        elif confidence <= 0.0:
            reason = "No safe microdetail boost headroom was measured; boost is disabled."
        else:
            reason = (
                f"Decoded microdetail response measured; bounded top-end boost headroom={confidence:.4f}."
            )
        diagnostic = tracker.finish("completed", reason)
        log.info(
            "[Zuanfilm.Emulsion][calibration][microdetail_reconstruction] COMPLETE baseline_ratio=%.6f "
            "candidate_ratio=%.6f incremental_response=%.6f confidence=%.4f target_ratio=%.4f "
            "boost_status=%s reason=%s.",
            baseline_ratio, candidate_ratio, incremental_response, confidence,
            MICRODETAIL_RECONSTRUCTION_TARGET_RATIO,
            "disabled_target_already_met" if baseline_ratio >= MICRODETAIL_RECONSTRUCTION_TARGET_RATIO
            else "enabled_bounded" if confidence > 0.0 else "disabled_no_headroom",
            reason,
        )
        _log_stage_result(tracker, diagnostic)
        return baseline_ratio, candidate_ratio, confidence, sample_count, True, diagnostic
    except Exception as exc:
        baseline_ratio = float(torch.cat(baseline_ratios).mean().item()) if baseline_ratios else 0.0
        candidate_ratio = float(torch.cat(candidate_ratios).mean().item()) if candidate_ratios else 0.0
        diagnostic = tracker.finish(
            "failed", str(exc), error_type=type(exc).__name__, failed_operation=tracker.phase
        )
        log.exception(
            "[Zuanfilm.Emulsion][calibration][microdetail_reconstruction] FAILED operation=%s "
            "completed_samples=%d attempted_samples=%d encode_calls=%d decode_calls=%d. "
            "Additional top-end microdetail boost will remain disabled.",
            diagnostic.failed_operation, diagnostic.samples_completed, diagnostic.samples_attempted,
            diagnostic.encode_calls, diagnostic.decode_calls,
        )
        _log_stage_result(tracker, diagnostic)
        return baseline_ratio, candidate_ratio, 0.0, diagnostic.samples_completed, False, diagnostic


def _measure_grating_modulation(
    pixels: torch.Tensor, *, frequency: float, angle: float, input_amplitude: float = 0.22,
) -> float:
    """Fit decoded luminance to the known cosine/sine grating pair.

    The returned value is a decoder-side modulation-transfer ratio, not the
    encoder latent PCA correlation. A two-column least-squares fit makes the
    estimate insensitive to phase shifts introduced by the VAE decoder.
    """
    if pixels.ndim != 3 or pixels.shape[0] not in (1, 3):
        raise ValueError("Grating modulation measurement requires one decoded BCHW image.")
    if pixels.shape[0] == 1:
        luminance = pixels[0].to(torch.float64)
    else:
        weights = pixels.new_tensor((0.2126, 0.7152, 0.0722), dtype=torch.float64)
        luminance = (pixels.to(torch.float64) * weights[:, None, None]).sum(dim=0)
    height, width = int(luminance.shape[-2]), int(luminance.shape[-1])
    axis_y = torch.linspace(-0.5, 0.5, height, device=luminance.device, dtype=torch.float64)
    axis_x = torch.linspace(-0.5, 0.5, width, device=luminance.device, dtype=torch.float64)
    yy, xx = torch.meshgrid(axis_y, axis_x, indexing="ij")
    coordinate = xx * math.cos(float(angle)) + yy * math.sin(float(angle))
    phase = 2.0 * math.pi * float(frequency) * coordinate
    cosine = torch.cos(phase).reshape(-1)
    sine = torch.sin(phase).reshape(-1)
    signal = luminance.reshape(-1)
    cosine = cosine - cosine.mean()
    sine = sine - sine.mean()
    signal = signal - signal.mean()
    design = torch.stack((cosine, sine), dim=1)
    gram = design.T @ design
    if not torch.isfinite(gram).all().item() or float(torch.linalg.det(gram).abs().item()) <= 1e-12:
        raise ValueError("Decoded grating basis is degenerate at the requested frequency/orientation.")
    coefficients = torch.linalg.solve(gram, design.T @ signal)
    amplitude = float(coefficients.norm().item())
    measured = amplitude / max(float(input_amplitude), 1e-8)
    if not math.isfinite(measured):
        raise ValueError("Decoded grating modulation measurement is non-finite.")
    return max(0.0, measured)


def _calibrate_decoder_sharpness_validation(
    vae,
    *,
    frequency_latents: list[torch.Tensor],
    frequency_inputs: list[torch.Tensor],
    frequency_labels: list[tuple[float, float]],
    texture_latents: list[torch.Tensor],
    texture_inputs: list[torch.Tensor],
    texture_bands: list[str],
    image_size: int,
    batch_size: int,
) -> tuple[tuple[float, ...], tuple[float, ...], float, CalibrationStageDiagnostics]:
    """Decode a compact representative subset of already-encoded stimuli.

    This deliberately reuses latents produced by the encoder-calibration pass.
    Nine gratings cover low/mid/high frequency at three orientations; six mixed
    textures cover two independent examples per detail band. No additional
    user-generated images or redundant VAE encodes are required.
    """
    frequency_count = len(frequency_latents)
    texture_count = len(texture_latents)
    requested = frequency_count + texture_count
    tracker = _CalibrationStageTracker("sharpness_decoder_validation", vae, samples_requested=requested)
    _log_stage_start(tracker, image_size=int(image_size), batch_size=int(batch_size))
    log.info(
        "[Zuanfilm.Emulsion][calibration][sharpness_decoder_validation] PROBE_BUDGET "
        "frequency_probes=%d texture_probes=%d decode_reuses=%d.",
        frequency_count, texture_count, requested,
    )
    if not tracker.decode_callable:
        reason = (
            "Public VAE.decode() is unavailable or not callable; decoder-side MTF and texture measurements "
            "cannot be claimed. "
            f"vae_class={tracker.vae_class}, decode_attribute_type={tracker.decode_attribute_type}, "
            f"decode_attribute_error={tracker.decode_attribute_error or 'none'}."
        )
        status = (
            "decoder_attribute_access_failed"
            if tracker.decode_attribute_error and not tracker.decode_attribute_error.startswith("AttributeError:")
            else "skipped_decoder_unavailable"
        )
        diagnostic = tracker.finish(status, reason)
        log.warning("[Zuanfilm.Emulsion][calibration][sharpness_decoder_validation] SKIPPED: %s", reason)
        _log_stage_result(tracker, diagnostic)
        return (), (), 0.0, diagnostic
    if frequency_count != ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count or texture_count != ADAPTIVE_CALIBRATION_BUDGET.decoder_texture_count:
        reason = (
            "The representative decoder probe set is incomplete; "
            f"frequency={frequency_count}/{ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count}, "
            f"texture={texture_count}/{ADAPTIVE_CALIBRATION_BUDGET.decoder_texture_count}."
        )
        diagnostic = tracker.finish("insufficient_samples", reason)
        log.warning("[Zuanfilm.Emulsion][calibration][sharpness_decoder_validation] %s", reason)
        _log_stage_result(tracker, diagnostic)
        return (), (), 0.0, diagnostic

    all_latents = frequency_latents + texture_latents
    all_inputs = frequency_inputs + texture_inputs
    if not all_latents or len(all_latents) != len(all_inputs):
        diagnostic = tracker.finish("insufficient_samples", "No paired encoded/decoded sharpness validation probes.")
        _log_stage_result(tracker, diagnostic)
        return (), (), 0.0, diagnostic

    mtf_values: list[float] = []
    texture_ratios: dict[str, list[float]] = {name: [] for name in SHARPNESS_BAND_NAMES}
    mtf_metadata = frequency_labels
    try:
        for start in range(0, len(all_latents), max(1, int(batch_size))):
            end = min(len(all_latents), start + max(1, int(batch_size)))
            latent_batch = torch.cat(all_latents[start:end], dim=0)
            count = end - start
            tracker.begin_batch(count)
            decoded_result = decode_latents(
                vae, latent_batch, tracker=tracker, operation="decode_sharpness_validation"
            )
            decoded = decoded_result.pixels
            if int(decoded_result.frames_per_sample) != 1 or int(decoded.shape[0]) != count:
                raise ValueError(
                    "Sharpness still-image decoder validation expected exactly one decoded frame per probe; "
                    f"got frames_per_sample={decoded_result.frames_per_sample}, decoded_batch={decoded.shape[0]}, "
                    f"source_batch={count}."
                )
            source = torch.stack(all_inputs[start:end], dim=0).permute(0, 3, 1, 2).to(
                device=decoded.device, dtype=torch.float32
            )
            if tuple(source.shape[-2:]) != tuple(decoded.shape[-2:]):
                source = F.interpolate(source, size=decoded.shape[-2:], mode="bilinear", align_corners=False)
            for local_index, global_index in enumerate(range(start, end)):
                if global_index < frequency_count:
                    frequency, angle = mtf_metadata[global_index]
                    mtf_values.append(
                        _measure_grating_modulation(
                            decoded[local_index], frequency=frequency, angle=angle
                        )
                    )
                else:
                    texture_index = global_index - frequency_count
                    band_name = texture_bands[texture_index]
                    band_frequencies = {
                        "medium_structure": SHARPNESS_BAND_FREQUENCIES[2],
                        "fine_detail": SHARPNESS_BAND_FREQUENCIES[1],
                        "microtexture": SHARPNESS_BAND_FREQUENCIES[0],
                    }[band_name]
                    low_frequency, high_frequency = min(band_frequencies), max(band_frequencies)
                    source_energy = _frequency_band_energy(
                        source[local_index:local_index + 1],
                        frequency_low=low_frequency, frequency_high=high_frequency,
                    ).clamp_min(1e-7)
                    decoded_energy = _frequency_band_energy(
                        decoded[local_index:local_index + 1],
                        frequency_low=low_frequency, frequency_high=high_frequency,
                    )
                    ratio = float((decoded_energy / source_energy).mean().item())
                    if not math.isfinite(ratio) or ratio < 0.0:
                        raise ValueError("Decoded texture-band retention measurement is invalid.")
                    texture_ratios[band_name].append(ratio)
            tracker.complete_batch(count)
            tracker.complete_verification(count)

        texture_retention = tuple(
            float(torch.tensor(texture_ratios[name], dtype=torch.float64).mean().item())
            for name in SHARPNESS_BAND_NAMES
        )
        if len(mtf_values) != frequency_count or any(len(texture_ratios[name]) != 2 for name in SHARPNESS_BAND_NAMES):
            raise ValueError("Decoder-side sharpness measurements did not cover every frequency and texture band.")

        # Confidence is a repeatability/coverage score, not a claim that an MTF
        # ratio near 1.0 is artistically ideal. It is deliberately independent
        # from microdetail boost headroom.
        mtf_consistency = []
        for start in range(0, frequency_count, 3):
            values = torch.tensor(mtf_values[start:start + 3], dtype=torch.float64)
            mean = float(values.mean().item())
            cv = float(values.std(unbiased=False).item()) / max(abs(mean), 1e-6)
            mtf_consistency.append(max(0.0, min(1.0, 1.0 - cv)))
        texture_consistency = []
        for name in SHARPNESS_BAND_NAMES:
            values = torch.tensor(texture_ratios[name], dtype=torch.float64)
            mean = float(values.mean().item())
            cv = float(values.std(unbiased=False).item()) / max(abs(mean), 1e-6)
            texture_consistency.append(max(0.0, min(1.0, 1.0 - cv)))
        confidence = float(
            (sum(mtf_consistency) / max(1, len(mtf_consistency))
             + sum(texture_consistency) / max(1, len(texture_consistency))) * 0.5
        )
        diagnostic = tracker.finish(
            "completed",
            "All representative frequency gratings and multi-scale textures were decoded and measured; "
            f"decoder repeatability confidence={confidence:.4f}.",
        )
        log.info(
            "[Zuanfilm.Emulsion][calibration][sharpness_decoder_validation] COMPLETE "
            "frequencies=%s mtf=%s texture_retention=%s confidence=%.4f.",
            (1.0, 4.0, 8.0), tuple(round(value, 5) for value in mtf_values),
            tuple(round(value, 5) for value in texture_retention), confidence,
        )
        _log_stage_result(tracker, diagnostic)
        return tuple(mtf_values), texture_retention, confidence, diagnostic
    except Exception as exc:
        diagnostic = tracker.finish(
            "failed", str(exc), error_type=type(exc).__name__, failed_operation=tracker.phase
        )
        log.exception(
            "[Zuanfilm.Emulsion][calibration][sharpness_decoder_validation] FAILED operation=%s "
            "verified=%d/%d; decoder confidence remains unavailable.",
            diagnostic.failed_operation, diagnostic.samples_verified, diagnostic.samples_requested,
        )
        _log_stage_result(tracker, diagnostic)
        return tuple(mtf_values), (), 0.0, diagnostic


def _remove_color_and_dc_components(vector: torch.Tensor, color_basis: torch.Tensor) -> torch.Tensor:
    """Project one patch vector into the LCS color/DC-safe calibration space."""
    vector = vector.to(torch.float64)
    basis = color_basis.to(device=vector.device, dtype=torch.float64)
    dc_axis = torch.ones((vector.numel(), 1), device=vector.device, dtype=torch.float64)
    dc_axis = dc_axis / math.sqrt(vector.numel())
    constraints = torch.cat([basis, dc_axis], dim=1)
    q, _ = torch.linalg.qr(constraints, mode="reduced")
    projected = vector - q @ (q.T @ vector)
    norm = projected.norm()
    if not torch.isfinite(norm).item() or norm.item() <= 1e-10:
        raise RuntimeError("A calibrated sharpness band collapsed after removing color and DC components.")
    return projected / norm


def _derive_band_directions(
    frequency_vectors: torch.Tensor,
    frequencies: tuple[float, ...],
    texture_vectors: dict[str, torch.Tensor],
    color_basis: torch.Tensor,
    global_direction: torch.Tensor,
    global_correlation: float,
) -> tuple[torch.Tensor, tuple[float, float, float], tuple[bool, bool, bool]]:
    """Derive three VAE-specific directions from spectral slopes and texture probes.

    The grating response supplies a within-band frequency slope. The low-contrast
    mixed-frequency texture probes add a second measurement of the same band's
    response to irregular spatial content. If a VAE cannot produce a reliable
    band-specific slope, the calibrated global direction is retained for that
    band and the fallback is recorded in the profile.
    """
    frequency_index = {float(value): index for index, value in enumerate(frequencies)}
    all_texture = torch.cat([texture_vectors[name] for name in SHARPNESS_BAND_NAMES], dim=0)
    texture_global_mean = all_texture.mean(dim=0)
    directions: list[torch.Tensor] = []
    correlations: list[float] = []
    fallbacks: list[bool] = []
    global_direction64 = global_direction.to(torch.float64)

    for band_name, band_frequencies in zip(SHARPNESS_BAND_NAMES, SHARPNESS_BAND_FREQUENCIES):
        try:
            indices = [frequency_index[value] for value in band_frequencies]
        except KeyError as exc:
            raise RuntimeError(f"Missing grating frequencies for {band_name}: {exc}.") from exc

        band_gratings = frequency_vectors[indices].to(torch.float64)
        centered = band_gratings - band_gratings.mean(dim=0, keepdim=True)
        log_frequency = torch.tensor(band_frequencies, dtype=torch.float64).log2()
        log_centered = log_frequency - log_frequency.mean()
        spectral_slope = (centered * log_centered[:, None]).sum(dim=0)

        texture_mean = texture_vectors[band_name].to(torch.float64).mean(dim=0)
        texture_contrast = texture_mean - texture_global_mean
        slope_norm = spectral_slope.norm()
        texture_norm = texture_contrast.norm()
        if slope_norm.item() <= 1e-10:
            candidate = global_direction64.clone()
        else:
            candidate = spectral_slope / slope_norm
            if texture_norm.item() > 1e-10:
                candidate = candidate + 0.35 * (texture_contrast / texture_norm)
            candidate = _remove_color_and_dc_components(candidate, color_basis)

        # Re-measure the spectral relationship after combining the grating and
        # texture observations and after the color/DC projection.
        candidate_scores = centered @ candidate
        score_centered = candidate_scores - candidate_scores.mean()
        denominator = score_centered.norm() * log_centered.norm()
        measured_correlation = (
            float((score_centered @ log_centered / denominator).item())
            if denominator.item() > 1e-12 else 0.0
        )
        if measured_correlation < 0.0:
            candidate = -candidate
            measured_correlation = -measured_correlation

        use_fallback = (
            not math.isfinite(measured_correlation)
            or measured_correlation < 0.15
            or not torch.isfinite(candidate).all().item()
        )
        if use_fallback:
            candidate = global_direction64.clone()
            measured_correlation = float(global_correlation)
        else:
            candidate = _remove_color_and_dc_components(candidate, color_basis)

        # Re-orthogonalize one final time after sign selection and normalize.
        if candidate.mean().abs().item() > 1e-8:
            candidate = _remove_color_and_dc_components(candidate, color_basis)
        candidate = candidate / candidate.norm().clamp_min(1e-10)
        directions.append(candidate.to(torch.float32).contiguous())
        correlations.append(float(max(0.15, min(1.0, measured_correlation))))
        fallbacks.append(bool(use_fallback))

    return torch.stack(directions, dim=0), tuple(correlations), tuple(fallbacks)


@deduplicate_dynamic_vram_during_calibration
def calibrate_sharpness(
    vae,
    color_profile: LCSProfile,
    vae_fingerprint: str,
    image_size: int = 256,
    batch_size: int = 4,
) -> LCSSharpnessProfile:
    """Calibrate global soft-focus and three scale-specific detail directions."""
    color_profile.validate()
    if vae_fingerprint != color_profile.vae_fingerprint:
        raise ValueError("The sharpness VAE must be the same VAE used for LCS color calibration.")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1.")

    emit_calibration_rain(log, "SHARPNESS / FREQUENCY GRATINGS", seed=vae_fingerprint)
    log.info(
        "[Zuanfilm.Emulsion][calibration][sharpness] START vae=%s fingerprint=%s image_size=%d batch_size=%d "
        "grating_stimuli=72 texture_stimuli=24 decoder_reuse_frequency=%d decoder_reuse_texture=%d.",
        f"{type(vae).__module__}.{type(vae).__qualname__}", vae_fingerprint, image_size, batch_size,
        ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count,
        ADAPTIVE_CALIBRATION_BUDGET.decoder_texture_count,
    )
    grating_tracker = _CalibrationStageTracker("sharpness_frequency_gratings", vae, samples_requested=72)
    _log_stage_start(grating_tracker, image_size=int(image_size), batch_size=int(batch_size))
    encoded = []
    labels: list[float] = []
    frequency_probe_latents: list[torch.Tensor] = []
    frequency_probe_inputs: list[torch.Tensor] = []
    frequency_probe_labels: list[tuple[float, float]] = []
    grating_global_offset = 0
    try:
        for chunk, chunk_labels in _iter_grating_batches(int(image_size), int(batch_size)):
            grating_tracker.begin_batch(len(chunk))
            try:
                chunk_vectors, chunk_latents = _encode_grating_batch(
                    vae, chunk, tracker=grating_tracker, return_latents=True
                )
                encoded.append(chunk_vectors)
            except Exception as batch_error:
                log.warning(
                    "[Zuanfilm.Emulsion][calibration][sharpness_frequency_gratings] batch encode failed; "
                    "retrying %d images individually. Reason: %s", len(chunk), batch_error,
                )
                singles = []
                for image in chunk:
                    single_vectors, single_latents = _encode_grating_batch(
                        vae, [image], tracker=grating_tracker, return_latents=True
                    )
                    singles.append(single_vectors)
                    local_index = len(singles) - 1
                    global_index = grating_global_offset + local_index
                    local_position = global_index % 8
                    frequency = float(chunk_labels[local_index])
                    angle_slot = local_position // 2
                    phase_slot = local_position % 2
                    if frequency in (1.0, 4.0, 8.0) and angle_slot in (0, 1, 2) and phase_slot == 0:
                        frequency_probe_latents.append(single_latents.detach().to("cpu"))
                        frequency_probe_inputs.append(image.detach().to("cpu"))
                        frequency_probe_labels.append((frequency, angle_slot * math.pi / 4.0))
                encoded.append(torch.cat(singles, dim=0))
            else:
                for local_index, (image, frequency_value) in enumerate(zip(chunk, chunk_labels)):
                    global_index = grating_global_offset + local_index
                    local_position = global_index % 8
                    frequency = float(frequency_value)
                    angle_slot = local_position // 2
                    phase_slot = local_position % 2
                    if frequency in (1.0, 4.0, 8.0) and angle_slot in (0, 1, 2) and phase_slot == 0:
                        frequency_probe_latents.append(chunk_latents[local_index:local_index + 1].detach().to("cpu"))
                        frequency_probe_inputs.append(image.detach().to("cpu"))
                        frequency_probe_labels.append((frequency, angle_slot * math.pi / 4.0))
            grating_tracker.complete_batch(len(chunk))
            labels.extend(chunk_labels)
            grating_global_offset += len(chunk)
        grating_diagnostic = grating_tracker.finish("completed", "All sinusoidal grating stimuli encoded.")
        _log_stage_result(grating_tracker, grating_diagnostic)
    except Exception as exc:
        diagnostic = grating_tracker.finish(
            "failed", str(exc), error_type=type(exc).__name__, failed_operation=grating_tracker.phase
        )
        log.exception(
            "[Zuanfilm.Emulsion][calibration][sharpness_frequency_gratings] FAILED operation=%s completed=%d/%d.",
            diagnostic.failed_operation, diagnostic.samples_completed, diagnostic.samples_requested,
        )
        _log_stage_result(grating_tracker, diagnostic)
        raise
    vectors = torch.cat(encoded, dim=0).to(torch.float64)
    if vectors.shape[0] != len(labels):
        raise RuntimeError("Sharpness calibration stimulus count mismatch.")
    if vectors.shape[1] != color_profile.basis.shape[0]:
        raise ValueError(
            f"Grating patch width {vectors.shape[1]} does not match LCS color profile width "
            f"{color_profile.basis.shape[0]}."
        )

    basis = color_profile.basis.to(torch.float64)
    mean = color_profile.mean.to(torch.float64)
    # Remove the measured color-subspace component first, then remove per-vector
    # DC. This follows the reference method's separation order.
    vectors = vectors - ((vectors - mean) @ basis) @ basis.T
    vectors = vectors - vectors.mean(dim=-1, keepdim=True)

    # Orientations and phases are nuisance variables for a global sharpness
    # control. Average them at each spatial frequency before PCA so the first
    # component tracks the frequency response rather than grating orientation.
    unique_frequencies = tuple(sorted(set(float(v) for v in labels)))
    frequency_values = torch.tensor(labels, dtype=torch.float64)
    frequency_means = torch.stack([
        vectors[frequency_values == frequency].mean(dim=0)
        for frequency in unique_frequencies
    ])
    frequency_vectors = frequency_means - frequency_means.mean(dim=0, keepdim=True)

    _, singular_values, vh = torch.linalg.svd(frequency_vectors, full_matrices=False)
    if vh.shape[0] == 0 or singular_values[0].item() <= 1e-10:
        raise RuntimeError("Grating calibration did not produce a measurable frequency-dependent latent response.")
    direction = vh[0]
    scores = frequency_vectors @ direction
    log_frequencies = torch.tensor(unique_frequencies, dtype=torch.float64).log2()
    score_centered = scores - scores.mean()
    frequency_centered = log_frequencies - log_frequencies.mean()
    denominator = score_centered.norm() * frequency_centered.norm()
    if denominator.item() <= 1e-12:
        raise RuntimeError("Grating calibration produced a degenerate frequency correlation.")
    correlation = float((score_centered @ frequency_centered / denominator).item())
    if correlation < 0.0:
        direction = -direction
        correlation = -correlation
    correlation = max(0.0, min(1.0, correlation))

    # Numerical re-orthogonalization protects the color and DC nullspaces.
    dc_axis = torch.ones((direction.numel(), 1), dtype=torch.float64) / math.sqrt(direction.numel())
    constraints = torch.cat([basis, dc_axis], dim=1)
    constraint_basis, _ = torch.linalg.qr(constraints, mode="reduced")
    direction = direction - constraint_basis @ (constraint_basis.T @ direction)
    norm = direction.norm()
    if norm.item() <= 1e-10:
        raise RuntimeError("Sharpness direction collapsed after removing color and DC components.")
    direction = direction / norm

    # Report the frequency relationship of the *final constrained direction*,
    # not the unconstrained PCA vector. Orthogonalization can rotate the PC.
    constrained_scores = frequency_vectors @ direction
    constrained_centered = constrained_scores - constrained_scores.mean()
    constrained_denominator = constrained_centered.norm() * frequency_centered.norm()
    if constrained_denominator.item() <= 1e-12:
        raise RuntimeError("Color/DC constraints removed the measurable frequency response.")
    correlation = float((constrained_centered @ frequency_centered / constrained_denominator).item())
    if correlation < 0.0:
        direction = -direction
        correlation = -correlation
    correlation = max(0.0, min(1.0, correlation))
    direction = direction.to(torch.float32).contiguous()

    # Add low-contrast mixed-frequency texture charts. The original 72-grating
    # global direction above is deliberately unchanged, preserving the signed
    # negative Soft response. The additional charts only derive the new
    # positive multi-band response profile.
    emit_calibration_rain(log, "SHARPNESS / MULTI-SCALE TEXTURE", seed=vae_fingerprint)
    texture_tracker = _CalibrationStageTracker("sharpness_multiscale_texture_probes", vae, samples_requested=24)
    _log_stage_start(texture_tracker, image_size=int(image_size), batch_size=int(batch_size))
    texture_chunks: dict[str, list[torch.Tensor]] = {
        name: [] for name in SHARPNESS_BAND_NAMES
    }
    texture_stimulus_count = 0
    texture_probe_latents: list[torch.Tensor] = []
    texture_probe_inputs: list[torch.Tensor] = []
    texture_probe_bands: list[str] = []
    microdetail_probe_latents: list[torch.Tensor] = []
    microdetail_probe_inputs: list[torch.Tensor] = []
    texture_probe_counts = {name: 0 for name in SHARPNESS_BAND_NAMES}
    try:
        for chunk, chunk_bands in _iter_texture_probe_batches(int(image_size), int(batch_size)):
            texture_tracker.begin_batch(len(chunk))
            try:
                chunk_vectors, chunk_latents = _encode_grating_batch(
                    vae, chunk, tracker=texture_tracker, return_latents=True
                )
            except Exception as batch_error:
                log.warning(
                    "[Zuanfilm.Emulsion][calibration][sharpness_multiscale_texture_probes] batch encode failed; "
                    "retrying %d images individually. Reason: %s", len(chunk), batch_error,
                )
                singles = []
                single_latents = []
                for image in chunk:
                    single_vectors, latent_value = _encode_grating_batch(
                        vae, [image], tracker=texture_tracker, return_latents=True
                    )
                    singles.append(single_vectors)
                    single_latents.append(latent_value)
                chunk_vectors = torch.cat(singles, dim=0)
                chunk_latents = torch.cat(single_latents, dim=0)
            texture_tracker.complete_batch(len(chunk))
            for local_index, band_name in enumerate(chunk_bands):
                if band_name == "microtexture":
                    microdetail_probe_latents.append(
                        chunk_latents[local_index:local_index + 1].detach().to("cpu")
                    )
                    microdetail_probe_inputs.append(chunk[local_index].detach().to("cpu"))
            chunk_vectors = chunk_vectors.to(torch.float64)
            chunk_vectors = chunk_vectors - ((chunk_vectors - mean) @ basis) @ basis.T
            chunk_vectors = chunk_vectors - chunk_vectors.mean(dim=-1, keepdim=True)
            for local_index, band_name in enumerate(chunk_bands):
                if texture_probe_counts[band_name] < 2:
                    texture_probe_latents.append(chunk_latents[local_index:local_index + 1].detach().to("cpu"))
                    texture_probe_inputs.append(chunk[local_index].detach().to("cpu"))
                    texture_probe_bands.append(band_name)
                    texture_probe_counts[band_name] += 1
            for band_name in SHARPNESS_BAND_NAMES:
                selected = [index for index, value in enumerate(chunk_bands) if value == band_name]
                if selected:
                    texture_chunks[band_name].append(chunk_vectors[selected])
            texture_stimulus_count += len(chunk_bands)
        texture_diagnostic = texture_tracker.finish("completed", "All multi-scale texture stimuli encoded.")
        _log_stage_result(texture_tracker, texture_diagnostic)
    except Exception as exc:
        diagnostic = texture_tracker.finish(
            "failed", str(exc), error_type=type(exc).__name__, failed_operation=texture_tracker.phase
        )
        log.exception(
            "[Zuanfilm.Emulsion][calibration][sharpness_multiscale_texture_probes] FAILED operation=%s completed=%d/%d.",
            diagnostic.failed_operation, diagnostic.samples_completed, diagnostic.samples_requested,
        )
        _log_stage_result(texture_tracker, diagnostic)
        raise
    texture_vectors = {
        name: torch.cat(chunks, dim=0)
        for name, chunks in texture_chunks.items()
    }
    if texture_stimulus_count != 24 or any(value.shape[0] != 8 for value in texture_vectors.values()):
        raise RuntimeError("Multi-scale texture calibration stimulus count mismatch.")
    if (
        len(frequency_probe_latents) != ADAPTIVE_CALIBRATION_BUDGET.decoder_frequency_count
        or len(texture_probe_latents) != ADAPTIVE_CALIBRATION_BUDGET.decoder_texture_count
    ):
        raise RuntimeError(
            "Adaptive decoder probe selection mismatch: "
            f"frequency={len(frequency_probe_latents)}, texture={len(texture_probe_latents)}."
        )
    band_directions, band_correlations, band_fallbacks = _derive_band_directions(
        frequency_vectors=frequency_vectors,
        frequencies=unique_frequencies,
        texture_vectors=texture_vectors,
        color_basis=basis,
        global_direction=direction,
        global_correlation=correlation,
    )

    decoder_mtf, decoder_texture, decoder_confidence, decoder_diagnostics = (
        _calibrate_decoder_sharpness_validation(
            vae,
            frequency_latents=frequency_probe_latents,
            frequency_inputs=frequency_probe_inputs,
            frequency_labels=frequency_probe_labels,
            texture_latents=texture_probe_latents,
            texture_inputs=texture_probe_inputs,
            texture_bands=texture_probe_bands,
            image_size=int(image_size),
            batch_size=int(batch_size),
        )
    )

    profile = LCSSharpnessProfile(
        direction=direction,
        band_directions=band_directions,
        band_correlations=band_correlations,
        band_fallbacks=band_fallbacks,
        vae_fingerprint=vae_fingerprint,
        color_profile_fingerprint=lcs_profile_fingerprint(color_profile),
        latent_channels=color_profile.latent_channels,
        patch_size=color_profile.patch_size,
        image_size=int(image_size),
        frequencies=unique_frequencies,
        frequency_correlation=correlation,
        stimulus_count=len(labels) + texture_stimulus_count,
        # Temporary measured-profile envelope: the decoder pass below tests
        # confidence=0 and confidence=1 before the final confidence is stored.
        microdetail_baseline_ratio=0.0,
        microdetail_candidate_ratio=0.0,
        microdetail_reconstruction_confidence=0.0,
        microdetail_reconstruction_samples=8,
        microdetail_reconstruction_available=True,
        negative_soft_lightness_compensation=0.0,
        negative_soft_lightness_loss=0.0,
        negative_soft_lightness_retention=0.0,
        negative_soft_lightness_samples=0,
        negative_soft_lightness_available=False,
        microdetail_diagnostics=CalibrationStageDiagnostics(status="not_run"),
        negative_soft_lightness_diagnostics=CalibrationStageDiagnostics(status="not_run"),
        decoder_validation_frequencies=tuple(value[0] for value in frequency_probe_labels[:len(decoder_mtf)]),
        decoder_validation_orientations=tuple(value[1] for value in frequency_probe_labels[:len(decoder_mtf)]),
        decoder_frequency_mtf=decoder_mtf,
        decoder_texture_retention=decoder_texture,
        decoder_validation_confidence=decoder_confidence,
        decoder_validation_diagnostics=decoder_diagnostics,
    )
    profile.validate(color_profile)
    if correlation < 0.15:
        raise RuntimeError(
            f"VAE grating response has weak frequency correlation ({correlation:.3f}); "
            "a reliable sharpness direction could not be calibrated."
        )
    emit_calibration_rain(log, "SHARPNESS / MICRODETAIL VALIDATION", seed=vae_fingerprint)
    (
        baseline_ratio, candidate_ratio, confidence, reconstruction_samples,
        reconstruction_available, microdetail_diagnostics,
    ) = (
        _calibrate_microdetail_reconstruction(
            vae,
            color_profile,
            profile,
            image_size=int(image_size),
            batch_size=int(batch_size),
            encoded_microdetail_latents=microdetail_probe_latents,
            encoded_microdetail_inputs=microdetail_probe_inputs,
        )
    )
    profile = replace(
        profile,
        microdetail_baseline_ratio=baseline_ratio,
        microdetail_candidate_ratio=candidate_ratio,
        microdetail_reconstruction_confidence=confidence,
        microdetail_reconstruction_samples=reconstruction_samples,
        microdetail_reconstruction_available=reconstruction_available,
        microdetail_diagnostics=microdetail_diagnostics,
    )
    profile.validate(color_profile)
    tonal_compensation = _calibrate_tonal_compensation(
        vae,
        color_profile,
        profile,
        image_size=int(image_size),
        batch_size=int(batch_size),
    )
    profile = replace(
        profile,
        # The v8 global scalar remains in the envelope as a zeroed migration
        # field. Runtime compensation is exclusively driven by the v1 tonal
        # response surface below.
        negative_soft_lightness_compensation=0.0,
        negative_soft_lightness_loss=0.0,
        negative_soft_lightness_retention=0.0,
        negative_soft_lightness_samples=0,
        negative_soft_lightness_available=False,
        negative_soft_lightness_diagnostics=CalibrationStageDiagnostics(
            status="superseded_by_tonal_curve",
            reason="Global finite-difference correction retired; see tonal_compensation.",
        ),
        tonal_compensation=tonal_compensation,
    )
    profile.validate(color_profile)
    emit_calibration_rain(log, "CALIBRATION / COMPLETE", seed=vae_fingerprint)
    log.info(
        "[Zuanfilm.Emulsion][calibration][sharpness] COMPLETE schema=%s stimuli=%d frequency_correlation=%.4f "
        "microdetail_status=%s tonal_compensation_status=%s.",
        profile.profile_schema, profile.stimulus_count, profile.frequency_correlation,
        profile.microdetail_diagnostics.status, profile.tonal_compensation.state,
    )
    return profile


def _gaussian_kernel1d(sigma: float, *, device: torch.device) -> torch.Tensor:
    """Return a normalized 1D Gaussian kernel for latent-grid filtering."""
    sigma = max(float(sigma), 0.35)
    radius = max(1, int(math.ceil(2.5 * sigma)))
    axis = torch.arange(-radius, radius + 1, device=device, dtype=torch.float32)
    kernel = torch.exp(-0.5 * (axis / sigma).square())
    return kernel / kernel.sum().clamp_min(1e-8)


def _gaussian_blur_detail(field: torch.Tensor, sigma: float) -> torch.Tensor:
    """Separable Gaussian blur for BxRxHW or BxRxTxHxW detail fields."""
    if field.ndim not in (4, 5):
        raise ValueError("Sharpness detail fields must have shape [B,R,H,W] or [B,R,T,H,W].")
    work = field.to(torch.float32)
    channels = int(work.shape[1])
    kernel = _gaussian_kernel1d(sigma, device=work.device)
    radius = (kernel.numel() - 1) // 2

    if work.ndim == 4:
        work = F.pad(work, (radius, radius, 0, 0), mode="replicate")
        horizontal = kernel.view(1, 1, 1, -1).expand(channels, 1, 1, -1).contiguous()
        work = F.conv2d(work, horizontal, groups=channels)
        work = F.pad(work, (0, 0, radius, radius), mode="replicate")
        vertical = kernel.view(1, 1, -1, 1).expand(channels, 1, -1, 1).contiguous()
        return F.conv2d(work, vertical, groups=channels)

    # A slightly narrower temporal kernel keeps moving detail continuous while
    # avoiding the frame-independent noise injection that causes flicker.
    temporal_kernel = _gaussian_kernel1d(max(0.55, sigma * 0.38), device=work.device)
    temporal_radius = (temporal_kernel.numel() - 1) // 2
    work = F.pad(work, (0, 0, 0, 0, temporal_radius, temporal_radius), mode="replicate")
    temporal = temporal_kernel.view(1, 1, -1, 1, 1).expand(channels, 1, -1, 1, 1).contiguous()
    work = F.conv3d(work, temporal, groups=channels)
    work = F.pad(work, (radius, radius, 0, 0, 0, 0), mode="replicate")
    horizontal = kernel.view(1, 1, 1, 1, -1).expand(channels, 1, 1, 1, -1).contiguous()
    work = F.conv3d(work, horizontal, groups=channels)
    work = F.pad(work, (0, 0, radius, radius, 0, 0), mode="replicate")
    vertical = kernel.view(1, 1, 1, -1, 1).expand(channels, 1, 1, -1, 1).contiguous()
    return F.conv3d(work, vertical, groups=channels)


def _upsampled_noise_octave(
    batch: int,
    channels: int,
    target_shape: tuple[int, ...],
    divisor: float,
    *,
    device: torch.device,
    generator: torch.Generator,
) -> torch.Tensor:
    """Sample one smooth noise octave on a bounded coarse lattice."""
    coarse_shape = tuple(
        max(2 if len(target_shape) == 3 and axis == 0 and int(length) > 1 else 1,
            min(int(length), int(math.ceil(float(length) / divisor))))
        for axis, length in enumerate(target_shape)
    )
    coarse = torch.rand(
        (batch, channels, *coarse_shape),
        device=device,
        dtype=torch.float32,
        generator=generator,
    ).mul_(2.0).sub_(1.0)
    if len(target_shape) == 2:
        return F.interpolate(coarse, size=target_shape, mode="bicubic", align_corners=False)
    return F.interpolate(coarse, size=target_shape, mode="trilinear", align_corners=False)


def _domain_warped_fbm_field(
    batch: int,
    target_shape: tuple[int, ...],
    *,
    device: torch.device,
    generator: torch.Generator,
) -> torch.Tensor:
    """Create deterministic, band-limited 2D/3D domain-warped fBm.

    The returned field is a smooth modulation mask, never an additive latent
    noise source. Separate low/mid/fine octaves and a low-frequency warp avoid
    a fixed lattice or obvious repeated patch motif.
    """
    dimensions = len(target_shape)
    if dimensions not in (2, 3):
        raise ValueError("Organic sharpness noise supports 2D or 3D grids.")
    octave_specs = ((20.0, 0.52), (9.0, 0.31), (4.0, 0.17))
    field = torch.zeros((batch, 1, *target_shape), device=device, dtype=torch.float32)
    for divisor, weight in octave_specs:
        field = field + weight * _upsampled_noise_octave(
            batch, 1, target_shape, divisor, device=device, generator=generator
        )

    # Warp the fBm sample coordinates with a smooth vector field. The temporal
    # component is intentionally lower amplitude than x/y so 3D video fields
    # evolve continuously rather than changing their texture from frame to frame.
    warp = _upsampled_noise_octave(
        batch, dimensions, target_shape, 18.0, device=device, generator=generator
    )
    warp = warp / warp.square().mean(dim=tuple(range(2, warp.ndim)), keepdim=True).sqrt().clamp_min(1e-6)

    if dimensions == 2:
        height, width = target_shape
        y = torch.linspace(-1.0, 1.0, height, device=device, dtype=torch.float32)
        x = torch.linspace(-1.0, 1.0, width, device=device, dtype=torch.float32)
        yy, xx = torch.meshgrid(y, x, indexing="ij")
        base_grid = torch.stack((xx, yy), dim=-1).unsqueeze(0).expand(batch, -1, -1, -1)
        # warp channels are [y, x], grid_sample expects [x, y].
        displacement = torch.stack((warp[:, 1], warp[:, 0]), dim=-1)
        grid = base_grid + 0.10 * displacement
        field = F.grid_sample(field, grid, mode="bilinear", padding_mode="border", align_corners=True)
        reduction_dims = (-2, -1)
    else:
        frames, height, width = target_shape
        t = torch.linspace(-0.18, 0.18, frames, device=device, dtype=torch.float32)
        y = torch.linspace(-1.0, 1.0, height, device=device, dtype=torch.float32)
        x = torch.linspace(-1.0, 1.0, width, device=device, dtype=torch.float32)
        tt, yy, xx = torch.meshgrid(t, y, x, indexing="ij")
        base_grid = torch.stack((xx, yy, tt), dim=-1).unsqueeze(0).expand(batch, -1, -1, -1, -1)
        # warp channels are [t, y, x], grid_sample expects [x, y, t].
        displacement = torch.stack((warp[:, 2], warp[:, 1], warp[:, 0]), dim=-1)
        displacement[..., 2] *= 0.20
        grid = base_grid + 0.085 * displacement
        field = F.grid_sample(field, grid, mode="bilinear", padding_mode="border", align_corners=True)
        reduction_dims = (-3, -2, -1)

    field = field - field.mean(dim=reduction_dims, keepdim=True)
    rms = field.square().mean(dim=reduction_dims, keepdim=True).sqrt().clamp_min(1e-6)
    return (field / rms).clamp(-2.0, 2.0)




def _project_sharpness_delta(
    delta: torch.Tensor,
    color_profile: LCSProfile,
) -> torch.Tensor:
    """Remove local displacement along the calibrated black-to-white axis.

    The canonical profile stores black/white anchors in calibrated LCS
    coordinates. Mapping their difference back through the basis gives the
    latent-space neutral axis. Averaging its four spatial positions produces
    a channel-space axis that can be projected at every latent cell. This
    compensates the local lightness component introduced by overlap blending
    without flattening the remaining calibrated frequency response.
    """
    basis = color_profile.basis.to(device=delta.device, dtype=torch.float32)
    anchors = color_profile.anchor_lcs.to(device=delta.device, dtype=torch.float32)
    patch_lightness_axis = basis @ (anchors[7] - anchors[6])
    channels = int(color_profile.latent_channels)
    patch_size = int(color_profile.patch_size)
    local_axis = patch_lightness_axis.reshape(channels, patch_size, patch_size).mean(dim=(1, 2))
    norm = local_axis.norm()
    if not torch.isfinite(norm).item() or norm.item() <= 1e-8:
        raise RuntimeError("The calibrated black-to-white axis cannot define a local sharpness compensation direction.")
    local_axis = local_axis / norm

    channel_dim = 0 if delta.ndim == 3 else 1
    work = delta.to(torch.float32).movedim(channel_dim, -1)
    lightness_component = (work @ local_axis).unsqueeze(-1) * local_axis
    compensated = (work - lightness_component).movedim(-1, channel_dim)
    return compensated.to(delta.dtype)


def _positive_detail_constraint_span(
    color_profile: LCSProfile,
    color_profile_fingerprint: str,
    *,
    device: torch.device,
) -> torch.Tensor | None:
    """Cache the channel-space span that must be removed from each cell vector."""
    key = (str(color_profile_fingerprint), str(device))
    if key in _POSITIVE_CONSTRAINT_SPAN_CACHE:
        return _POSITIVE_CONSTRAINT_SPAN_CACHE[key]

    channels = int(color_profile.latent_channels)
    patch_size = int(color_profile.patch_size)
    basis = color_profile.basis.to(device=device, dtype=torch.float32)
    blocks = basis.reshape(channels, patch_size, patch_size, 3)
    constraints = torch.cat(
        [blocks[:, dy, dx, :] for dy in range(patch_size) for dx in range(patch_size)]
        + [torch.ones((channels, 1), device=device, dtype=torch.float32) / math.sqrt(channels)],
        dim=1,
    )
    # SVD handles dependent basis blocks without adding arbitrary QR completion
    # vectors to the projected subspace.
    left, singular_values, _ = torch.linalg.svd(constraints, full_matrices=False)
    if singular_values.numel() == 0:
        nullspace = None
    else:
        tolerance = max(float(singular_values[0].item()) * 1e-6, 1e-8)
        rank = int((singular_values > tolerance).sum().item())
        nullspace = None if rank >= channels else left[:, :rank].contiguous()

    if len(_POSITIVE_CONSTRAINT_SPAN_CACHE) >= 16:
        _POSITIVE_CONSTRAINT_SPAN_CACHE.pop(next(iter(_POSITIVE_CONSTRAINT_SPAN_CACHE)))
    _POSITIVE_CONSTRAINT_SPAN_CACHE[key] = nullspace
    return nullspace


def _positive_detail_basis(
    color_profile: LCSProfile,
    sharpness_direction: torch.Tensor,
    color_profile_fingerprint: str,
    *,
    device: torch.device,
) -> torch.Tensor | None:
    """Derive a VAE-calibrated per-cell detail basis inside the safe nullspace.

    The old positive path reconstructed a 2x2 patch displacement and then
    projected every cell independently. For real 16/24-channel VAEs that
    post-projection can remove most of the calibrated response. Instead,
    project each of the four position-specific channel slices of the calibrated
    frequency direction into the per-cell nullspace first, then retain the
    dominant calibrated directions there. Any spatial scalar field multiplied
    by these vectors remains color-orthogonal and channel-DC-free at every cell.
    """
    direction_digest = hashlib.sha256(
        sharpness_direction.detach().to(device="cpu", dtype=torch.float32).contiguous().numpy().tobytes()
    ).hexdigest()[:12]
    key = (str(color_profile_fingerprint), direction_digest, str(device))
    if key in _POSITIVE_DETAIL_BASIS_CACHE:
        return _POSITIVE_DETAIL_BASIS_CACHE[key]

    constraint_span = _positive_detail_constraint_span(
        color_profile, color_profile_fingerprint, device=device
    )
    if constraint_span is None:
        result = None
    else:
        channels = int(color_profile.latent_channels)
        patch_size = int(color_profile.patch_size)
        direction = sharpness_direction.to(device=device, dtype=torch.float32)
        position_directions = direction.reshape(channels, patch_size * patch_size)
        projected = position_directions - constraint_span @ (
            constraint_span.T @ position_directions
        )
        left, singular_values, _ = torch.linalg.svd(projected, full_matrices=False)
        if singular_values.numel() == 0 or singular_values[0].item() <= 1e-7:
            result = None
        else:
            threshold = max(float(singular_values[0].item()) * 1e-4, 1e-7)
            rank = int((singular_values > threshold).sum().item())
            if rank < 1:
                result = None
            else:
                result = left[:, :rank].contiguous()
                # Re-orthogonalize against the complete position-specific color
                # span and channel-DC axis to keep the profile's numerical
                # tolerance independent of the SVD backend.
                result = result - constraint_span @ (constraint_span.T @ result)
                result, _ = torch.linalg.qr(result, mode="reduced")
                if result.numel() == 0 or not torch.isfinite(result).all().item():
                    result = None

    if len(_POSITIVE_DETAIL_BASIS_CACHE) >= 16:
        _POSITIVE_DETAIL_BASIS_CACHE.pop(next(iter(_POSITIVE_DETAIL_BASIS_CACHE)))
    _POSITIVE_DETAIL_BASIS_CACHE[key] = result
    return result




def _positive_spatial_band_detail(
    latents: torch.Tensor,
    detail_basis: torch.Tensor,
    band_index: int,
) -> tuple[torch.Tensor, bool]:
    """Extract one calibrated spatial-frequency band from existing latent content."""
    if band_index not in (0, 1, 2):
        raise ValueError("Sharpness band index must be 0, 1 or 2.")
    if latents.ndim not in (4, 5):
        raise ValueError("Positive detail enhancement expects BxCxHxW or BxCxTxHxW latents.")
    basis = detail_basis.to(device=latents.device, dtype=torch.float32)
    work = latents.to(torch.float32)
    is_video = latents.ndim == 5 and int(latents.shape[2]) > 1
    if is_video:
        coefficients = torch.einsum("bcthw,cr->brthw", work, basis)
        spatial_dims = (-3, -2, -1)
    else:
        if latents.ndim == 5:
            work = work[:, :, 0]
        coefficients = torch.einsum("bchw,cr->brhw", work, basis)
        spatial_dims = (-2, -1)

    coefficients = coefficients - coefficients.mean(dim=spatial_dims, keepdim=True)
    blur_a = _gaussian_blur_detail(coefficients, sigma=0.60)
    blur_b = _gaussian_blur_detail(coefficients, sigma=1.45)
    blur_c = _gaussian_blur_detail(coefficients, sigma=3.10)
    if band_index == 0:  # Highest spatial frequencies: microtexture.
        detail = coefficients - blur_a
        threshold_fraction, response_limit_fraction = 0.0015, 0.90
    elif band_index == 1:  # Fine structures: hair, whiskers and small edges.
        detail = blur_a - blur_b
        threshold_fraction, response_limit_fraction = 0.0030, 1.20
    else:  # Broader contours and texture groupings.
        detail = blur_b - blur_c
        threshold_fraction, response_limit_fraction = 0.0045, 1.05

    detail = detail - detail.mean(dim=spatial_dims, keepdim=True)
    signal_rms = coefficients.square().mean(dim=spatial_dims, keepdim=True).sqrt()
    threshold = signal_rms * threshold_fraction
    detail = torch.sign(detail) * torch.relu(detail.abs() - threshold)
    response_limit = (signal_rms * response_limit_fraction).clamp_min(1e-7)
    detail = torch.tanh(detail / response_limit) * response_limit
    return detail, is_video




def _normalise_modulation_component(component: torch.Tensor) -> torch.Tensor:
    """Normalize one signed spatial noise layer without adding it to content."""
    reduction_dims = tuple(range(2, component.ndim))
    component = component - component.mean(dim=reduction_dims, keepdim=True)
    rms = component.square().mean(dim=reduction_dims, keepdim=True).sqrt()
    normalized = component / rms.clamp_min(1e-6)
    return torch.where(rms > 1e-6, normalized, torch.zeros_like(normalized)).clamp(-2.0, 2.0)


def _layered_organic_modulation_fields(
    batch: int,
    target_shape: tuple[int, ...],
    color_profile_fingerprint: str,
    *,
    device: torch.device,
    strength_fraction: float,
    seed_tag: str,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Split one coherent domain-warped fBm field into three modulation scales.

    The same procedural field drives all bands. Gaussian decomposition yields
    fine, middle and broad modulation layers, so the branches are correlated
    and organic rather than three unrelated random masks. Each mask only
    multiplies content-derived detail; none is added to latent values.
    """
    strength_fraction = max(0.0, min(1.0, float(strength_fraction)))
    shape_tag = "3d" if len(target_shape) == 3 else "2d"
    seed_material = (
        f"{color_profile_fingerprint}:{shape_tag}:{tuple(target_shape)}:{batch}:"
        f"{seed_tag}:lcs-layered-organic-detail-v1"
    ).encode("ascii")
    seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:8], "big") & 0x7FFFFFFFFFFFFFFF
    generator = torch.Generator(device=device)
    generator.manual_seed(seed)
    base_field = _domain_warped_fbm_field(
        int(batch), tuple(int(v) for v in target_shape), device=device, generator=generator
    )
    blur_fine = _gaussian_blur_detail(base_field, sigma=0.65)
    blur_medium = _gaussian_blur_detail(base_field, sigma=1.70)
    blur_broad = _gaussian_blur_detail(base_field, sigma=3.30)

    components = (
        _normalise_modulation_component(base_field - blur_fine),
        _normalise_modulation_component(blur_fine - blur_medium),
        _normalise_modulation_component(blur_medium - blur_broad),
    )
    amplitude = 0.035 + 0.075 * strength_fraction
    band_amplitudes = (0.55, 1.00, 0.70)
    return tuple(
        (1.0 + amplitude * band_amplitudes[index] * component).clamp(0.84, 1.16)
        for index, component in enumerate(components)
    )


def _layered_latent_modulation(
    latents: torch.Tensor,
    color_profile_fingerprint: str,
    *,
    strength_fraction: float,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Create coherent micro/fine/medium 2D or 3D noise modulation masks."""
    is_video = latents.ndim == 5 and int(latents.shape[2]) > 1
    if is_video:
        batch = int(latents.shape[0])
        target_shape = (int(latents.shape[2]), int(latents.shape[3]), int(latents.shape[4]))
    else:
        batch = int(latents.shape[0])
        target_shape = (int(latents.shape[-2]), int(latents.shape[-1]))
    return _layered_organic_modulation_fields(
        batch,
        target_shape,
        color_profile_fingerprint,
        device=latents.device,
        strength_fraction=strength_fraction,
        seed_tag=f"latent:{tuple(int(v) for v in latents.shape)}",
    )


def _layered_patch_modulation(
    layout,
    color_profile_fingerprint: str,
    *,
    device: torch.device,
    strength_fraction: float,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Create the same three coherent modulation layers on a patch grid."""
    if layout.original_ndim == 5 and int(layout.frames) > 1:
        batch = int(layout.original_shape[0])
        frames = int(layout.frames)
        target_shape = (frames, int(layout.grid_height), int(layout.grid_width))
    else:
        batch = int(layout.batch_for_patches)
        frames = 1
        target_shape = (int(layout.grid_height), int(layout.grid_width))
    fields = _layered_organic_modulation_fields(
        batch,
        target_shape,
        color_profile_fingerprint,
        device=device,
        strength_fraction=strength_fraction,
        seed_tag=f"patch:{layout.height}:{layout.width}:{target_shape}",
    )
    if frames > 1:
        return tuple(
            field[:, 0].reshape(batch * frames, -1, 1)
            for field in fields
        )
    return tuple(field.flatten(2).transpose(1, 2).contiguous() for field in fields)




def _content_detail_band(
    patches: torch.Tensor,
    layout,
    direction: torch.Tensor,
    band_index: int,
) -> torch.Tensor:
    """Extract one band from overlapping patches for narrow-channel VAEs."""
    projected = torch.sum(
        patches.to(torch.float32) * direction.to(device=patches.device, dtype=torch.float32).view(1, 1, -1),
        dim=-1,
    )
    if layout.original_ndim == 5 and int(layout.frames) > 1:
        batch = int(layout.original_shape[0])
        frames = int(layout.frames)
        coefficient_field = projected.reshape(
            batch, 1, frames, int(layout.grid_height), int(layout.grid_width)
        )
        reduction_dims = (-3, -2, -1)
    else:
        coefficient_field = projected.reshape(
            layout.batch_for_patches, 1, int(layout.grid_height), int(layout.grid_width)
        )
        reduction_dims = (-2, -1)

    coefficient_field = coefficient_field - coefficient_field.mean(
        dim=reduction_dims, keepdim=True
    )
    blur_a = _gaussian_blur_detail(coefficient_field, sigma=0.60)
    blur_b = _gaussian_blur_detail(coefficient_field, sigma=1.45)
    blur_c = _gaussian_blur_detail(coefficient_field, sigma=3.10)
    if band_index == 0:
        detail = coefficient_field - blur_a
        threshold_fraction, response_limit_fraction = 0.0015, 0.90
    elif band_index == 1:
        detail = blur_a - blur_b
        threshold_fraction, response_limit_fraction = 0.0030, 1.20
    elif band_index == 2:
        detail = blur_b - blur_c
        threshold_fraction, response_limit_fraction = 0.0045, 1.05
    else:
        raise ValueError("Sharpness band index must be 0, 1 or 2.")

    detail = detail - detail.mean(dim=reduction_dims, keepdim=True)
    signal_rms = coefficient_field.square().mean(dim=reduction_dims, keepdim=True).sqrt()
    detail = torch.sign(detail) * torch.relu(detail.abs() - signal_rms * threshold_fraction)
    limit = (signal_rms * response_limit_fraction).clamp_min(1e-6)
    detail = torch.tanh(detail / limit) * limit
    if layout.original_ndim == 5 and int(layout.frames) > 1:
        batch, _, frames, grid_h, grid_w = detail.shape
        return detail[:, 0].reshape(batch * frames, grid_h * grid_w, 1)
    return detail.flatten(2).transpose(1, 2).contiguous()


def _positive_detail_gain(strength_fraction: float) -> float:
    """Map normalized positive Sharpness to the stronger detail-reinforcement gain.

    The 2.60 endpoint doubles the 0.6.16-alpha maximum (1.30), making +100
    an intentionally extreme positive-detail setting without changing the
    measured detail bands, deterministic modulation field, or negative path.
    """
    amount = max(0.0, min(1.0, float(strength_fraction)))
    return POSITIVE_DETAIL_GAIN_MAX * (amount ** POSITIVE_DETAIL_GAIN_EXPONENT)


def _smoothstep(edge0: float, edge1: float, value: float) -> float:
    """Cubic smooth activation with a flat region below edge0."""
    if edge1 <= edge0:
        raise ValueError("Smoothstep upper edge must be greater than its lower edge.")
    amount = max(0.0, min(1.0, (float(value) - edge0) / (edge1 - edge0)))
    return amount * amount * (3.0 - 2.0 * amount)


def _microdetail_calibration_reliability(sharpness_profile: LCSSharpnessProfile) -> float:
    """Return a conservative reliability weight for the calibrated micro band."""
    if not sharpness_profile.microdetail_reconstruction_available:
        return 0.0
    if sharpness_profile.band_fallbacks[0]:
        return 0.0
    correlation = float(sharpness_profile.band_correlations[0])
    return max(0.0, min(1.0, (correlation - 0.15) / (0.70 - 0.15)))


def _positive_band_gains(
    strength_fraction: float,
    sharpness_profile: LCSSharpnessProfile,
) -> tuple[float, float, float]:
    """Resolve band gains, progressively reserving extra response for microdetail.

    The existing three-band response remains unchanged through +72. Above that
    point, an additional microtexture gain activates smoothly toward +100. Its
    ceiling is scaled by the decoded reconstruction measurement and the VAE's
    measured micro-band correlation; unreliable/fallback profiles do not get
    the extra gain.
    """
    amount = max(0.0, min(1.0, float(strength_fraction)))
    base_gain = _positive_detail_gain(amount)
    gains = [base_gain * float(weight) for weight in SHARPNESS_BAND_GAIN_WEIGHTS]
    activation = _smoothstep(MICRODETAIL_BOOST_START, 1.0, amount)
    reliability = _microdetail_calibration_reliability(sharpness_profile)
    reconstruction_confidence = (
        float(sharpness_profile.microdetail_reconstruction_confidence)
        if sharpness_profile.microdetail_reconstruction_available else 0.0
    )
    extra_micro_gain = (
        MICRODETAIL_BOOST_MAX * activation * reliability * reconstruction_confidence
    )
    gains[0] += extra_micro_gain
    return tuple(float(value) for value in gains)


def apply_sharpness_to_latents(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    sharpness_profile: LCSSharpnessProfile,
    strength: float,
    *,
    runtime_adapter_name: str | None = None,
    negative_soft_focus_gain_authorized: bool = False,
) -> torch.Tensor:
    """Apply the independent negative Soft Focus and positive Sharpness paths.

    Negative values retain the original calibrated soft-focus displacement,
    followed by a separate spatially uniform neutral-axis tonal correction.
    Zero is an exact identity bypass. Positive values extract spatial
    high-frequency content in a VAE-calibrated channel subspace, then combine
    three independently calibrated spatial-frequency bands under one coherent,
    layered domain-warped fBm gain field. Noise is never injected into the
    latent; it only modulates existing detail.
    """
    strength = float(strength)
    if not math.isfinite(strength) or not -10.0 <= strength <= 5.0:
        raise ValueError("Sharpness strength must be finite and within [-10, 5].")
    if strength == 0.0:
        return latents
    sharpness_profile.validate(color_profile)
    if strength < 0.0:
        # Keep the established soft-focus displacement intact. Tone-aware
        # requests are evaluated from the pre-Soft latent, reduced to one
        # coefficient per source image, and applied uniformly across space
        # (and across frames for video). This must not rebuild local contrast
        # or otherwise undo the original diffusion response.
        runtime_gain, _gain_reason = resolve_negative_soft_focus_runtime_gain(
            color_profile,
            sharpness_profile,
            runtime_adapter_name,
            response_record_authorized=negative_soft_focus_gain_authorized,
        )
        delta = _negative_soft_focus_delta(latents, color_profile, sharpness_profile, strength)
        if runtime_gain != 1.0:
            # Keep the original calibrated direction/projection untouched.
            # The gain is applied only after that displacement has been
            # constructed, and only for the exact Qwen 2.1 adapter + VAE pair.
            delta = delta * float(runtime_gain)
        softened = latents + delta.to(dtype=latents.dtype)
        effective_strength = strength * float(runtime_gain)
        corrected, _state = _apply_tonal_compensation(
            softened,
            latents,
            color_profile,
            sharpness_profile.tonal_compensation,
            effective_strength,
            runtime_adapter_name=runtime_adapter_name,
        )
        return corrected.to(dtype=latents.dtype)

    strength_fraction = min(max(strength / 5.0, 0.0), 1.0)
    band_directions = sharpness_profile.band_directions.to(
        device=latents.device, dtype=torch.float32
    )
    detail_bases = [
        _positive_detail_basis(
            color_profile,
            band_directions[index],
            sharpness_profile.color_profile_fingerprint,
            device=latents.device,
        )
        for index in range(len(SHARPNESS_BAND_NAMES))
    ]
    use_cell_basis = all(value is not None for value in detail_bases)
    band_gains = _positive_band_gains(strength_fraction, sharpness_profile)
    band_modulations = _layered_latent_modulation(
        latents,
        sharpness_profile.color_profile_fingerprint,
        strength_fraction=strength_fraction,
    ) if use_cell_basis else None

    if use_cell_basis:
        delta = torch.zeros_like(latents, dtype=torch.float32)
        for band_index, (detail_basis, modulation, band_gain) in enumerate(
            zip(detail_bases, band_modulations, band_gains)
        ):
            detail, is_video = _positive_spatial_band_detail(
                latents, detail_basis, band_index
            )
            detail = detail * modulation
            spatial_dims = (-3, -2, -1) if is_video else (-2, -1)
            detail = detail - detail.mean(dim=spatial_dims, keepdim=True)
            if is_video:
                band_delta = torch.einsum("brthw,cr->bcthw", detail, detail_basis)
            else:
                band_delta = torch.einsum("brhw,cr->bchw", detail, detail_basis)
                if latents.ndim == 5:
                    band_delta = band_delta.unsqueeze(2)
            delta = delta + float(band_gain) * band_delta
    else:
        # Narrow-channel fallback: no per-cell color/DC nullspace is available.
        # Each calibrated band is filtered on the overlapping patch grid and
        # projected through the established local neutral-axis compensation.
        patches, layout = patchify_latents_spatial(
            latents, patch_size=color_profile.patch_size, stride=1
        )
        if patches.shape[-1] != sharpness_profile.direction.numel():
            raise ValueError("Latent patch width does not match calibrated sharpness profile.")
        band_modulations = _layered_patch_modulation(
            layout,
            sharpness_profile.color_profile_fingerprint,
            device=patches.device,
            strength_fraction=strength_fraction,
        )
        delta = torch.zeros_like(latents, dtype=torch.float32)
        for band_index, (direction, modulation, band_gain) in enumerate(
            zip(band_directions, band_modulations, band_gains)
        ):
            detail = _content_detail_band(patches, layout, direction, band_index)
            delta_patches = (
                float(band_gain) * detail * modulation
                * direction.view(1, 1, -1)
            )
            band_delta = unpatchify_latents_spatial(delta_patches, layout)
            delta = delta + _project_sharpness_delta(band_delta, color_profile).to(torch.float32)

    if not torch.isfinite(delta).all().item():
        raise ValueError("Positive sharpness produced NaN or infinite latent values.")
    return latents + delta.to(dtype=latents.dtype)


def apply_soft_focus_to_latents(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    sharpness_profile: LCSSharpnessProfile,
    strength: float,
    *,
    runtime_adapter_name: str | None = None,
    negative_soft_focus_gain_authorized: bool = False,
) -> torch.Tensor:
    """Apply only the calibrated Soft Focus path using a 0..10 strength."""
    strength = float(strength)
    if not math.isfinite(strength) or not 0.0 <= strength <= 10.0:
        raise ValueError("Soft Focus strength must be finite and within [0, 10].")
    if strength == 0.0:
        return latents
    return apply_sharpness_to_latents(
        latents,
        color_profile,
        sharpness_profile,
        -strength,
        runtime_adapter_name=runtime_adapter_name,
        negative_soft_focus_gain_authorized=negative_soft_focus_gain_authorized,
    )


def apply_texture_to_latents(
    latents: torch.Tensor,
    color_profile: LCSProfile,
    sharpness_profile: LCSSharpnessProfile,
    strength: float,
) -> torch.Tensor:
    """Apply only the existing three-band Texture path using a 0..5 strength."""
    strength = float(strength)
    if not math.isfinite(strength) or not 0.0 <= strength <= 5.0:
        raise ValueError("Texture strength must be finite and within [0, 5].")
    if strength == 0.0:
        return latents
    return apply_sharpness_to_latents(
        latents, color_profile, sharpness_profile, strength
    )
