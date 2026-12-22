# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Decoder-measured negative Soft Focus response and Qwen experiment metadata.

The original calibrated negative displacement remains the sole transform. This
module measures its decoded response and, for the exact Qwen Image 2.1 VAE
fingerprint, performs an offline intensity-gain sweep. Runtime activation is
implemented separately in ``lcs.sharpness`` and requires both the exact
QwenImage21 latent adapter and matching profile fingerprints. The selected 8x
runtime path is experimental visual validation only; its tonal lookup clamps
to the strongest existing calibrated knot.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import tempfile
import time
from pathlib import Path
from typing import Any

import torch

from .sharpness import (
    QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN,
    QWEN_IMAGE_21_RUNTIME_ADAPTER,
    QWEN_IMAGE_21_VAE_FINGERPRINT,
    TONAL_COMPENSATION_STRENGTHS,
    _luminance_statistics,
    _measure_grating_modulation,
    _negative_soft_focus_delta,
)
from .vae_bridge import decode_latents, encode_images, inspect_vae_capabilities

log = logging.getLogger("Zuanfilm.Emulsion")

SOFT_FOCUS_RESPONSE_SCHEMA = "LCS_NEGATIVE_SOFT_RESPONSE@1.2.0"
SOFT_FOCUS_RESPONSE_STRENGTHS = (-2.5, -5.0, -7.5, -10.0)
SOFT_FOCUS_RESPONSE_FREQUENCIES = (1.0, 4.0, 8.0)
SOFT_FOCUS_RESPONSE_ORIENTATIONS = (0.0, math.pi / 4.0, math.pi / 2.0)
QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES = (1.0, 2.0, 4.0, 6.0, 8.0)
_INPUT_AMPLITUDE = 0.22
_MIN_BASELINE_MTF = 1e-5


def _direction_fingerprint(sharpness_profile) -> str:
    direction = sharpness_profile.direction.detach().to(
        device="cpu", dtype=torch.float32
    ).contiguous()
    return hashlib.sha256(direction.numpy().tobytes()).hexdigest()[:16]


def _is_exact_qwen_image_21_vae(color_profile, sharpness_profile) -> bool:
    """Require the exact previously host-observed VAE identity on both profiles."""
    return (
        str(getattr(color_profile, "vae_fingerprint", "")) == QWEN_IMAGE_21_VAE_FINGERPRINT
        and str(getattr(sharpness_profile, "vae_fingerprint", "")) == QWEN_IMAGE_21_VAE_FINGERPRINT
    )


def _cache_identity(
    color_profile, sharpness_profile, image_size: int, *, qwen_gain_sweep: bool
) -> tuple[str, dict[str, Any]]:
    from .sharpness import lcs_profile_fingerprint

    identity = {
        "schema": SOFT_FOCUS_RESPONSE_SCHEMA,
        "vae_fingerprint": str(color_profile.vae_fingerprint),
        "color_profile_fingerprint": lcs_profile_fingerprint(color_profile),
        "direction_fingerprint": _direction_fingerprint(sharpness_profile),
        "image_size": int(image_size),
        "strengths": list(SOFT_FOCUS_RESPONSE_STRENGTHS),
        "frequencies": list(SOFT_FOCUS_RESPONSE_FREQUENCIES),
        "orientations_rad": list(SOFT_FOCUS_RESPONSE_ORIENTATIONS),
        "input_amplitude": _INPUT_AMPLITUDE,
        "qwen_gain_sweep": bool(qwen_gain_sweep),
        "gain_candidates": (
            list(QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES) if qwen_gain_sweep else [1.0]
        ),
        "qwen_runtime_gain": (
            float(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN) if qwen_gain_sweep else 1.0
        ),
        "qwen_runtime_adapter": (
            QWEN_IMAGE_21_RUNTIME_ADAPTER if qwen_gain_sweep else None
        ),
    }
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:20]
    return digest, identity


def _make_probe_images(image_size: int) -> tuple[list[torch.Tensor], list[tuple[float, float]]]:
    if image_size < 64 or image_size % 32:
        raise ValueError("Soft Focus response image_size must be >=64 and divisible by 32.")
    axis = torch.linspace(-0.5, 0.5, int(image_size), dtype=torch.float32)
    yy, xx = torch.meshgrid(axis, axis, indexing="ij")
    images: list[torch.Tensor] = []
    labels: list[tuple[float, float]] = []
    for frequency in SOFT_FOCUS_RESPONSE_FREQUENCIES:
        for angle in SOFT_FOCUS_RESPONSE_ORIENTATIONS:
            coordinate = xx * math.cos(angle) + yy * math.sin(angle)
            wave = torch.cos(2.0 * math.pi * frequency * coordinate)
            luminance = (0.5 + _INPUT_AMPLITUDE * wave).clamp(0.0, 1.0)
            images.append(
                luminance.unsqueeze(-1).expand(image_size, image_size, 3).contiguous()
            )
            labels.append((frequency, angle))
    return images, labels


def _encode_probe_images(
    vae, images: list[torch.Tensor], batch_size: int, *, diagnostics: dict | None = None
) -> torch.Tensor:
    chunks: list[torch.Tensor] = []
    for start in range(0, len(images), max(1, int(batch_size))):
        batch = torch.stack(images[start:start + max(1, int(batch_size))], dim=0).to(
            device="cpu", dtype=torch.float32
        )
        latent = encode_images(
            vae, batch, diagnostics=diagnostics, fallback=True,
            operation="negative_soft_focus_response_probe",
        )
        if int(latent.shape[0]) != int(batch.shape[0]):
            raise ValueError("VAE bridge changed the negative Soft Focus response probe count.")
        chunks.append(latent.detach())
    return torch.cat(chunks, dim=0)


def _decode_probe_measurements(
    vae, latents: torch.Tensor, labels: list[tuple[float, float]], batch_size: int
) -> dict[str, Any]:
    """Decode probes once and collect MTF plus basic tonal/clipping diagnostics."""
    mtf_values: list[float] = []
    luminance_means: list[float] = []
    luminance_stds: list[float] = []
    clip_low: list[float] = []
    clip_high: list[float] = []
    all_finite = True
    for start in range(0, len(labels), max(1, int(batch_size))):
        end = min(len(labels), start + max(1, int(batch_size)))
        decoded = decode_latents(
            vae, latents[start:end], operation="decode_negative_soft_focus_response"
        )
        pixels = decoded.pixels
        if int(decoded.frames_per_sample) != 1 or int(pixels.shape[0]) != end - start:
            raise ValueError(
                "Negative Soft Focus response measurement requires one decoded still frame per probe; "
                f"frames_per_sample={decoded.frames_per_sample}, decoded_batch={pixels.shape[0]}, "
                f"source_batch={end - start}."
            )
        finite = bool(torch.isfinite(pixels).all().item())
        all_finite = all_finite and finite
        safe_pixels = torch.nan_to_num(pixels.float(), nan=0.0, posinf=1.0, neginf=0.0)
        stats = _luminance_statistics(safe_pixels)
        for local_index, (frequency, angle) in enumerate(labels[start:end]):
            mtf_values.append(
                _measure_grating_modulation(
                    safe_pixels[local_index], frequency=frequency, angle=angle,
                    input_amplitude=_INPUT_AMPLITUDE,
                )
            )
            luminance_means.append(float(stats["mean"][local_index].item()))
            luminance_stds.append(float(stats["std"][local_index].item()))
            clip_low.append(float(stats["clip_low"][local_index].item()))
            clip_high.append(float(stats["clip_high"][local_index].item()))
    return {
        "mtf": mtf_values,
        "luminance_mean": luminance_means,
        "luminance_std": luminance_stds,
        "clip_low": clip_low,
        "clip_high": clip_high,
        "finite_pixels": all_finite,
    }


def _summarize_response(
    baseline: dict[str, Any], softened: dict[str, Any], labels: list[tuple[float, float]]
) -> dict[str, Any]:
    baseline_mtf = baseline["mtf"]
    softened_mtf = softened["mtf"]
    if len(baseline_mtf) != len(labels) or len(softened_mtf) != len(labels):
        raise ValueError("Negative Soft Focus MTF measurements do not match the probe labels.")
    probes: list[dict[str, Any]] = []
    by_frequency: dict[str, list[float]] = {}
    for index, ((frequency, angle), baseline_value, softened_value) in enumerate(
        zip(labels, baseline_mtf, softened_mtf)
    ):
        valid = (
            math.isfinite(float(baseline_value))
            and math.isfinite(float(softened_value))
            and float(baseline_value) > _MIN_BASELINE_MTF
        )
        ratio = float(softened_value) / float(baseline_value) if valid else None
        probes.append({
            "index": index,
            "frequency_cycles_per_image": float(frequency),
            "orientation_rad": float(angle),
            "baseline_mtf": float(baseline_value),
            "soft_mtf": float(softened_value),
            "attenuation_ratio": ratio,
            "valid": bool(valid),
        })
        if valid:
            by_frequency.setdefault(str(float(frequency)), []).append(float(ratio))
    frequency_summary = {
        key: {
            "median_attenuation_ratio": float(torch.tensor(values, dtype=torch.float64).median().item()),
            "orientation_samples": len(values),
        }
        for key, values in by_frequency.items()
    }
    baseline_means = baseline["luminance_mean"]
    softened_means = softened["luminance_mean"]
    mean_shifts = [
        float(after - before) for before, after in zip(baseline_means, softened_means)
    ]
    baseline_low = baseline["clip_low"]
    baseline_high = baseline["clip_high"]
    safety = {
        "finite_pixels": bool(baseline["finite_pixels"] and softened["finite_pixels"]),
        "maximum_absolute_mean_luminance_shift": max((abs(v) for v in mean_shifts), default=0.0),
        "median_mean_luminance_shift": (
            float(torch.tensor(mean_shifts, dtype=torch.float64).median().item()) if mean_shifts else 0.0
        ),
        "maximum_low_clipping_fraction": max(softened["clip_low"], default=0.0),
        "maximum_high_clipping_fraction": max(softened["clip_high"], default=0.0),
        "maximum_low_clipping_increase": max(
            (after - before for before, after in zip(baseline_low, softened["clip_low"])), default=0.0
        ),
        "maximum_high_clipping_increase": max(
            (after - before for before, after in zip(baseline_high, softened["clip_high"])), default=0.0
        ),
        "maximum_luminance_std_ratio": max(
            (after / max(before, 1e-8) for before, after in zip(baseline["luminance_std"], softened["luminance_std"])),
            default=0.0,
        ),
    }
    return {
        "probes": probes,
        "frequency_summary": frequency_summary,
        "valid_probe_count": sum(1 for value in probes if value["valid"]),
        "probe_count": len(labels),
        "decoder_safety_observations": safety,
    }


def _atomic_json_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def calibrate_or_load_negative_soft_focus_response(
    vae,
    color_profile,
    sharpness_profile,
    *,
    image_size: int = 256,
    batch_size: int = 4,
    cache_dir: str | Path,
    force_recalibrate: bool = False,
) -> dict[str, Any]:
    """Measure the original negative displacement and Qwen-only gain candidates.

    The cache is independent of ``LCS_SHARPNESS_PROFILE``. The exact Qwen VAE
    receives an additional offline 1x/2x/4x/6x/8x sweep. The exact QwenImage21
    adapter + matching color/sharpness profile fingerprints use an experimental
    8x sampler gain for user visual validation. This is not production accepted;
    tonal compensation is clamped to the strongest existing measured knot.
    """
    started = time.perf_counter()
    image_size = int(image_size)
    batch_size = int(batch_size)
    if batch_size < 1:
        raise ValueError("Soft Focus response batch_size must be at least 1.")
    qwen_sweep_enabled = _is_exact_qwen_image_21_vae(color_profile, sharpness_profile)
    digest, identity = _cache_identity(
        color_profile, sharpness_profile, image_size, qwen_gain_sweep=qwen_sweep_enabled
    )
    cache_path = Path(cache_dir) / f"negative_soft_response_{digest}.json"
    if not force_recalibrate and cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cached.get("identity") == identity and cached.get("schema") == SOFT_FOCUS_RESPONSE_SCHEMA:
                result = dict(cached)
                result["status"] = "cache_hit"
                result["cache_file"] = cache_path.name
                result["elapsed_ms"] = round((time.perf_counter() - started) * 1000.0, 3)
                log.info(
                    "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] CACHE_HIT "
                    "file=%s valid_strengths=%d qwen_gain_sweep=%s.",
                    cache_path.name, len(result.get("responses", {})), qwen_sweep_enabled,
                )
                return result
        except Exception as exc:
            log.warning(
                "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] CACHE_INVALID file=%s reason=%s; remeasuring.",
                cache_path.name, exc,
            )

    capabilities = inspect_vae_capabilities(vae)
    if not capabilities.encode_callable or not capabilities.decode_callable:
        reason = "The connected VAE does not expose both callable public encode() and decode() methods."
        log.warning("[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] SKIPPED reason=%s", reason)
        return {
            "schema": SOFT_FOCUS_RESPONSE_SCHEMA,
            "status": "skipped_bridge_capability",
            "diagnostic_only": True,
            "runtime_mapping_applied": False,
            "configured_runtime_gain": (
                float(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN) if qwen_sweep_enabled else 1.0
            ),
            "runtime_gain_applied_during_calibration": False,
            "reason": reason,
            "identity": identity,
            "cache_file": cache_path.name,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }

    images, labels = _make_probe_images(int(image_size))
    try:
        encode_diagnostics = {
            "encode_calls_attempted": 0,
            "encode_calls_returned": 0,
            "encode_calls_failed": 0,
            "encode_policy_splits": 0,
            "encode_policy_single_calls": 0,
            "encode_policy_reason": "",
            "fallback_batches": 0,
            "fallback_single_calls": 0,
        }
        log.info(
            "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] START "
            "schema=%s vae_fingerprint=%s direction_fingerprint=%s probes=%d strengths=%s "
            "qwen_gain_sweep=%s gains=%s image_size=%d batch_size=%d diagnostic_only=true.",
            SOFT_FOCUS_RESPONSE_SCHEMA, identity["vae_fingerprint"],
            identity["direction_fingerprint"], len(labels), SOFT_FOCUS_RESPONSE_STRENGTHS,
            qwen_sweep_enabled,
            QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES if qwen_sweep_enabled else (1.0,),
            image_size, batch_size,
        )
        probe_latents = _encode_probe_images(vae, images, batch_size, diagnostics=encode_diagnostics)
        policy_splits = int(encode_diagnostics["encode_policy_splits"])
        policy_single_calls = int(encode_diagnostics["encode_policy_single_calls"])
        log.info(
            "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] ENCODE_DISPATCH "
            "actual_calls=%d policy_splits=%d policy_single_calls=%d policy_extra_calls=%d "
            "unexpected_fallback_batches=%d unexpected_fallback_single_calls=%d "
            "failed_calls=%d policy_reason=%s.",
            encode_diagnostics["encode_calls_attempted"], policy_splits, policy_single_calls,
            max(0, policy_single_calls - policy_splits), encode_diagnostics["fallback_batches"],
            encode_diagnostics["fallback_single_calls"], encode_diagnostics["encode_calls_failed"],
            encode_diagnostics["encode_policy_reason"] or "none",
        )
        baseline = _decode_probe_measurements(vae, probe_latents, labels, batch_size)
        responses: dict[str, Any] = {}
        for strength in SOFT_FOCUS_RESPONSE_STRENGTHS:
            displacement = _negative_soft_focus_delta(
                probe_latents, color_profile, sharpness_profile, strength
            )
            softened_latents = probe_latents + displacement.to(dtype=probe_latents.dtype)
            softened = _decode_probe_measurements(vae, softened_latents, labels, batch_size)
            measurement = _summarize_response(baseline, softened, labels)
            measurement["runtime_strength"] = float(strength)
            measurement["ui_strength"] = float(strength * 10.0)
            measurement["candidate_gain"] = 1.0
            responses[str(strength)] = measurement

        qwen_gain_sweep: dict[str, Any]
        if qwen_sweep_enabled:
            gain_results: dict[str, Any] = {}
            for gain in QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES:
                if gain == 1.0:
                    gain_results[str(gain)] = responses
                    continue
                strength_results: dict[str, Any] = {}
                for requested_strength in SOFT_FOCUS_RESPONSE_STRENGTHS:
                    effective_strength = float(requested_strength) * float(gain)
                    try:
                        displacement = _negative_soft_focus_delta(
                            probe_latents, color_profile, sharpness_profile, effective_strength
                        )
                        softened_latents = probe_latents + displacement.to(dtype=probe_latents.dtype)
                        softened = _decode_probe_measurements(
                            vae, softened_latents, labels, batch_size
                        )
                        measurement = _summarize_response(baseline, softened, labels)
                        measurement.update({
                            "status": "completed",
                            "requested_runtime_strength": float(requested_strength),
                            "effective_probe_strength": effective_strength,
                            "ui_strength": float(requested_strength * 10.0),
                            "candidate_gain": float(gain),
                            "runtime_gain_applied": False,
                            "runtime_eligible": False,
                            "tonal_calibration_required": True,
                        })
                        strength_results[str(requested_strength)] = measurement
                    except Exception as candidate_exc:
                        # Extreme diagnostic gains must not discard the successful
                        # 1x baseline or abort measurements for other candidate gains.
                        log.warning(
                            "[Zuanfilm.Emulsion][calibration][qwen_negative_soft_intensity_sweep] "
                            "CANDIDATE_FAILED gain=%.2f requested_strength=%.2f reason=%s; "
                            "continuing diagnostic-only.",
                            gain, requested_strength, candidate_exc,
                        )
                        strength_results[str(requested_strength)] = {
                            "status": "failed_non_blocking",
                            "candidate_gain": float(gain),
                            "requested_runtime_strength": float(requested_strength),
                            "effective_probe_strength": effective_strength,
                            "reason": f"{type(candidate_exc).__name__}: {candidate_exc}",
                            "runtime_gain_applied": False,
                            "runtime_eligible": False,
                        }
                gain_results[str(gain)] = strength_results
            candidate_failures = sum(
                1 for gain, measurements in gain_results.items() if gain != "1.0"
                for item in measurements.values() if item.get("status") == "failed_non_blocking"
            )
            qwen_gain_sweep = {
                "status": "measured" if candidate_failures == 0 else "measured_with_candidate_failures",
                "candidate_failure_count": candidate_failures,
                "vae_fingerprint": QWEN_IMAGE_21_VAE_FINGERPRINT,
                "candidate_gains": list(QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES),
                "gain_results": gain_results,
                "configured_runtime_gain": float(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN),
                "runtime_gain_applied": False,
                "runtime_experiment_enabled": True,
                "runtime_adapter_gate": QWEN_IMAGE_21_RUNTIME_ADAPTER,
                "runtime_profile_gate": "both_color_and_sharpness_vae_fingerprints_must_match",
                "production_eligible": False,
                "tonal_compensation": {
                    "policy": "effective_strength_lookup_clamped_to_existing_maximum_knot",
                    "calibrated_strengths": list(TONAL_COMPENSATION_STRENGTHS),
                    "effective_strength_calibrated_for_8x": False,
                    "existing_coefficient_bound": 0.05,
                    "photographic_lightness_acceptance": "pending_host_validation",
                },
                "note": (
                    "Experimental Qwen Image 2.1 visual-validation path. The 8x gain is applied only when "
                    "the runtime latent adapter is QwenImage21 and both calibrated profile fingerprints "
                    "match this exact VAE. Tonal compensation uses the strongest existing calibrated "
                    "knot and remains bounded, but the full 8x tonal response is not calibrated. Do not "
                    "treat this experiment as production acceptance."
                ),
            }
        else:
            qwen_gain_sweep = {
                "status": "not_applicable",
                "configured_runtime_gain": 1.0,
                "runtime_gain_applied": False,
                "runtime_experiment_enabled": False,
                "note": "The exact Qwen Image 2.1 VAE fingerprint is not present; current 1x implementation is retained.",
            }

        valid_count = min(
            (entry["valid_probe_count"] for entry in responses.values()), default=0
        )
        status = "completed" if valid_count >= 3 else "insufficient_mtf_baseline"
        reason = (
            "Decoder-side MTF attenuation measured for the original negative displacement; "
            "Qwen-only candidate gains are measured offline; the exact Qwen adapter/profile pair "
            "uses the configured experimental 8x generation gain."
            if status == "completed" else
            "Too few probes had a measurable nonzero baseline MTF for a reliable attenuation ratio."
        )
        extra_decoded_samples = (
            len(labels) * len(SOFT_FOCUS_RESPONSE_STRENGTHS)
            * max(0, len(QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES) - 1)
            if qwen_sweep_enabled else 0
        )
        result = {
            "schema": SOFT_FOCUS_RESPONSE_SCHEMA,
            "status": status,
            "diagnostic_only": True,
            "runtime_mapping_applied": False,
            "configured_runtime_gain": (
                float(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN) if qwen_sweep_enabled else 1.0
            ),
            "runtime_gain_applied_during_calibration": False,
            "reason": reason,
            "identity": identity,
            "frequencies_cycles_per_image": list(SOFT_FOCUS_RESPONSE_FREQUENCIES),
            "orientations_rad": list(SOFT_FOCUS_RESPONSE_ORIENTATIONS),
            "measurement_counts": {
                "encoded_probe_samples": len(labels),
                "decoded_probe_samples": len(labels) * (1 + len(SOFT_FOCUS_RESPONSE_STRENGTHS)),
                "decode_batches": math.ceil(len(labels) / batch_size) * (1 + len(SOFT_FOCUS_RESPONSE_STRENGTHS)),
                "baseline_decoded_probe_samples": len(labels),
                "base_response_decoded_probe_samples": len(labels) * len(SOFT_FOCUS_RESPONSE_STRENGTHS),
                "qwen_gain_sweep_extra_decoded_probe_samples": extra_decoded_samples,
                "total_decoded_probe_samples": len(labels) * (1 + len(SOFT_FOCUS_RESPONSE_STRENGTHS)) + extra_decoded_samples,
                "total_decode_batches": math.ceil(len(labels) / batch_size) * (1 + len(SOFT_FOCUS_RESPONSE_STRENGTHS))
                    + (math.ceil(len(labels) / batch_size) * len(SOFT_FOCUS_RESPONSE_STRENGTHS)
                       * max(0, len(QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES) - 1) if qwen_sweep_enabled else 0),
                "batch_size": batch_size,
                "encode_calls": int(encode_diagnostics["encode_calls_attempted"]),
                "encode_policy_splits": policy_splits,
                "encode_policy_single_calls": policy_single_calls,
                "encode_policy_extra_calls": max(0, policy_single_calls - policy_splits),
                "unexpected_encode_fallback_batches": int(encode_diagnostics["fallback_batches"]),
                "unexpected_encode_fallback_single_calls": int(encode_diagnostics["fallback_single_calls"]),
            },
            "baseline_mtf": [float(value) for value in baseline["mtf"]],
            "responses": responses,
            "qwen_gain_sweep": qwen_gain_sweep,
            "valid_probe_count": valid_count,
            "probe_count": len(labels),
            "cache_file": cache_path.name,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }
        _atomic_json_write(cache_path, result)
        log_summary = {
            strength: {
                frequency: details["median_attenuation_ratio"]
                for frequency, details in measurement["frequency_summary"].items()
            }
            for strength, measurement in responses.items()
        }
        log.info(
            "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] %s "
            "valid_probes=%d/%d response=%s qwen_gain_sweep=%s "
            "configured_runtime_gain=%.2f runtime_gain_applied_during_calibration=false elapsed_ms=%.3f.",
            status.upper(), valid_count, len(labels), log_summary,
            "measured_offline" if qwen_sweep_enabled else "not_applicable",
            float(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN) if qwen_sweep_enabled else 1.0,
            result["elapsed_ms"],
        )
        if qwen_sweep_enabled:
            compact_gain_summary = {
                gain: {
                    strength: (
                        {
                            frequency: details["median_attenuation_ratio"]
                            for frequency, details in measurement["frequency_summary"].items()
                        }
                        if "frequency_summary" in measurement else
                        {"status": measurement.get("status", "unknown"),
                         "reason": measurement.get("reason", "not measured")}
                    )
                    for strength, measurement in strengths.items()
                }
                for gain, strengths in qwen_gain_sweep["gain_results"].items()
            }
            log.info(
                "[Zuanfilm.Emulsion][calibration][qwen_negative_soft_intensity_sweep] "
                "gains=%s response=%s configured_runtime_gain=%.2f "
                "runtime_experiment_enabled=true runtime_adapter_gate=%s "
                "production_eligible=false tonal_lookup=clamped_to_existing_maximum_knot.",
                QWEN_NEGATIVE_SOFT_GAIN_CANDIDATES, compact_gain_summary,
                QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN, QWEN_IMAGE_21_RUNTIME_ADAPTER,
            )
        return result
    except Exception as exc:
        log.exception(
            "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] FAILED "
            "vae_fingerprint=%s; diagnostic will not block the original Soft Focus runtime.",
            identity["vae_fingerprint"],
        )
        return {
            "schema": SOFT_FOCUS_RESPONSE_SCHEMA,
            "status": "failed_non_blocking",
            "diagnostic_only": True,
            "runtime_mapping_applied": False,
            "configured_runtime_gain": (
                float(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN) if qwen_sweep_enabled else 1.0
            ),
            "runtime_gain_applied_during_calibration": False,
            "reason": f"{type(exc).__name__}: {exc}",
            "identity": identity,
            "cache_file": cache_path.name,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }
