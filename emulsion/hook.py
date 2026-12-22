# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""ComfyUI ModelPatcher sampler hook for photographic LCS emulsion rendering."""
from __future__ import annotations

import logging
import time

import torch

from .contracts import LCSProfile
from .sampling import (
    find_step_index, latent_format_from_model, normalize_still_image_latents, sample_sigmas_from_args,
)
from .transforms import apply_film_emulsion_to_latents
from .emulsions import FilmEmulsionSelection
from .sharpness import (
    LCSSharpnessProfile,
    apply_soft_focus_to_latents,
    apply_texture_to_latents,
    resolve_negative_soft_focus_runtime_gain,
)
from .report import LCSRuntimeReport, describe_spatial_windows

log = logging.getLogger("Zuanfilm.Emulsion")


def _finite_checks(**values: torch.Tensor | None) -> dict[str, bool | None]:
    """Check several tensors with one device-to-host synchronization."""
    checks = {key: None for key in values}
    active = [(key, value) for key, value in values.items() if isinstance(value, torch.Tensor)]
    if not active:
        return checks
    try:
        device_flags = torch.stack([torch.isfinite(value).all() for _, value in active])
        flags = device_flags.detach().to(device="cpu").tolist()
        for (key, _), flag in zip(active, flags):
            checks[key] = bool(flag)
    except Exception:
        # Diagnostics must never mask a rendering result because a device
        # cannot expose a finite-check reduction.
        return checks
    return checks


def _schedule_length(schedule) -> int | None:
    if schedule is None:
        return None
    try:
        return int(len(schedule))
    except (TypeError, ValueError):
        return None


def _is_final_callback(step_index: int | None, schedule_length: int | None) -> bool:
    """ComfyUI's sigma schedule has one terminal sigma after the final denoise step."""
    return (
        step_index is not None
        and schedule_length is not None
        and schedule_length >= 2
        and step_index >= schedule_length - 2
    )


def build_post_cfg_hook(
    profile: LCSProfile,
    start_step: int,
    end_step: int,
    film_emulsion: FilmEmulsionSelection | None = None,
    film_contrast: float = 1.0,
    film_exposure: float = 0.0,
    film_saturation: float = 1.0,
    film_temperature: float = 0.0,
    film_tint: float = 0.0,
    sharpness_profile: LCSSharpnessProfile | None = None,
    soft_focus_strength: float = 0.0,
    texture_strength: float = 0.0,
    sharpness_strength: float | None = None,
    film_ai_source_compensation_geometry: str = "nonoverlap_2x2",
    film_ai_source_compensation_strength: float = 1.0,
    film_ai_source_compensation: bool = False,
    lcs_report: LCSRuntimeReport | None = None,
    film_brightness: float | None = None,
    negative_soft_focus_gain_authorized: bool = False,
):
    """Create a post-CFG callback that edits x0 predictions, not the noisy sample.

    ``film_brightness`` remains a legacy keyword alias; new callers use
    ``film_exposure``.
    """
    if film_brightness is not None and abs(float(film_exposure)) <= 1e-12:
        film_exposure = film_brightness
    if start_step < 0 or end_step < start_step:
        raise ValueError("Sampling window must satisfy 0 <= start_step <= end_step.")
    if film_emulsion is not None:
        film_emulsion.validate()
    film_ai_source_compensation_strength = float(film_ai_source_compensation_strength)
    if not torch.isfinite(torch.tensor(film_ai_source_compensation_strength)).item() or not 0.0 <= film_ai_source_compensation_strength <= 1.0:
        raise ValueError("Anti-AI strength must be finite and within [0, 1].")
    # Preserve the former signed hook API for external Python integrations.
    # The unified node uses the independent non-negative arguments below.
    if sharpness_strength is not None and float(soft_focus_strength) == 0.0 and float(texture_strength) == 0.0:
        legacy_strength = float(sharpness_strength)
        if not -10.0 <= legacy_strength <= 5.0:
            raise ValueError("Legacy Sharpness strength must be within [-10, 5].")
        if legacy_strength < 0.0:
            soft_focus_strength = -legacy_strength
        else:
            texture_strength = legacy_strength
    soft_focus_strength = float(soft_focus_strength)
    texture_strength = float(texture_strength)
    if not 0.0 <= soft_focus_strength <= 10.0:
        raise ValueError("Soft Focus strength must be within [0, 10].")
    if not 0.0 <= texture_strength <= 5.0:
        raise ValueError("Texture strength must be within [0, 5].")
    detail_active = soft_focus_strength > 0.0 or texture_strength > 0.0
    if detail_active:
        if sharpness_profile is None:
            raise ValueError("A calibrated LCS_SHARPNESS_PROFILE is required when Soft Focus or Texture is non-zero.")
        sharpness_profile.validate(profile)

    hook_diagnostics = {"callback_count": 0, "first_callback_logged": False, "active_steps": 0}

    def post_cfg(args: dict):
        callback_started = time.perf_counter()
        hook_diagnostics["callback_count"] += 1
        denoised = args.get("denoised")
        if not isinstance(denoised, torch.Tensor):
            error = RuntimeError("ComfyUI post-CFG callback did not provide a denoised tensor.")
            if lcs_report is not None:
                lcs_report.record_error(step_index=None, stage="callback_input", error=error)
                lcs_report.finalize(reason="runtime_error_or_unresolved_callback")
            raise error

        sigmas = sample_sigmas_from_args(args)
        schedule_length = _schedule_length(sigmas)
        step_index = find_step_index(args.get("sigma"), sigmas)
        if not hook_diagnostics["first_callback_logged"]:
            hook_diagnostics["first_callback_logged"] = True
            log.info(
                "[Zuanfilm.Emulsion][diffusion][hook] ATTACHED first_callback=%d resolved_step=%s "
                "schedule_entries=%s denoised_shape=%s dtype=%s device=%s sampling_window=%d..%d.",
                hook_diagnostics["callback_count"], step_index if step_index is not None else "unresolved",
                schedule_length if schedule_length is not None else "unknown",
                tuple(int(v) for v in denoised.shape), denoised.dtype, denoised.device,
                start_step, end_step,
            )
        if lcs_report is not None:
            lcs_report.record_callback(step_index, denoised, schedule_length=_schedule_length(sigmas))
        if step_index is None:
            log.warning(
                "[Zuanfilm.Emulsion][diffusion][hook] PASS_THROUGH sigma_schedule_unresolved callback=%d "
                "sigma=%s schedule_entries=%s; no step boundary will be guessed.",
                hook_diagnostics["callback_count"], args.get("sigma"),
                schedule_length if schedule_length is not None else "unknown",
            )
            if lcs_report is not None:
                lcs_report.record_skipped_step(None, "sampling_schedule_unavailable")
                lcs_report.finalize(reason="runtime_error_or_unresolved_callback")
            # Without the true sample schedule we cannot honor step boundaries.
            # Passing through is safer than guessing from sigma or step count.
            return denoised
        if step_index < start_step or step_index > end_step:
            try:
                skipped_sigma = f"{float(torch.as_tensor(args.get('sigma')).flatten()[0].item()):.7g}"
            except Exception:
                skipped_sigma = "unavailable"
            log.info(
                "[Zuanfilm.Emulsion][diffusion][step] SKIPPED step=%d sigma=%s callback=%d/%s "
                "reason=outside_sampling_window window=%d..%d denoised_shape=%s.",
                step_index, skipped_sigma, hook_diagnostics["callback_count"],
                schedule_length if schedule_length is not None else "unknown",
                start_step, end_step, tuple(int(v) for v in denoised.shape),
            )
            if lcs_report is not None:
                lcs_report.record_skipped_step(step_index, "outside_configured_sampling_window")
                if _is_final_callback(step_index, _schedule_length(sigmas)):
                    lcs_report.finalize(reason="terminal_sampler_callback")
            return denoised

        hook_diagnostics["active_steps"] += 1
        sigma_value = args.get("sigma")
        try:
            sigma_text = f"{float(torch.as_tensor(sigma_value).flatten()[0].item()):.7g}"
        except Exception:
            sigma_text = "unavailable"
        log.info(
            "[Zuanfilm.Emulsion][diffusion][step] START step=%d sigma=%s callback=%d/%s "
            "denoised_shape=%s dtype=%s device=%s.",
            step_index, sigma_text, hook_diagnostics["callback_count"],
            schedule_length if schedule_length is not None else "unknown",
            tuple(int(v) for v in denoised.shape), denoised.dtype, denoised.device,
        )

        active_model = args.get("model")
        if active_model is None:
            error = RuntimeError("ComfyUI post-CFG callback did not provide the active model.")
            if lcs_report is not None:
                lcs_report.record_error(step_index=step_index, stage="model_context", error=error)
                lcs_report.finalize(reason="runtime_error")
            raise error

        latent_format = latent_format_from_model(active_model)
        input_dtype = denoised.dtype
        timing_ms = {
            "process_out": 0.0,
            "lcs_transform": 0.0,
            "soft_focus": 0.0,
            "texture": 0.0,
            "sharpness": 0.0,  # Legacy aggregate retained in runtime reports.
            "process_in": 0.0,
        }
        stage = "process_out"
        raw = None
        modified_raw = None
        window_layout = None
        try:
            with torch.no_grad():
                started = time.perf_counter()
                adapter_raw = latent_format.process_out(denoised)
                timing_ms["process_out"] = (time.perf_counter() - started) * 1000.0
                if not isinstance(adapter_raw, torch.Tensor):
                    raise RuntimeError("model.latent_format.process_out() did not return a tensor.")
                raw, adapter_layout = normalize_still_image_latents(
                    adapter_raw, expected_channels=profile.latent_channels
                )
                if raw.ndim != 4:
                    # Hard boundary: the public photographic transform stack is
                    # image-only and must receive BCHW after adapter normalization.
                    raise RuntimeError(
                        "Still-image latent normalization must produce BCHW before photographic transforms; "
                        f"layout={adapter_layout.name}, shape={tuple(raw.shape)}."
                    )
                log.info(
                    "[Zuanfilm.Emulsion][diffusion][step] LATENT_FORMAT step=%d adapter=%s "
                    "process_out_shape=%s transform_shape=%s layout=%s dtype=%s device=%s elapsed_ms=%.3f.",
                    step_index, type(latent_format).__name__, tuple(int(v) for v in adapter_raw.shape),
                    tuple(int(v) for v in raw.shape), adapter_layout.name,
                    raw.dtype, raw.device, timing_ms["process_out"],
                )

                if lcs_report is not None:
                    geometry_data = lcs_report.snapshot()["configuration"]["lcs_vae_space"]
                    if film_emulsion is not None and film_ai_source_compensation and film_ai_source_compensation_strength > 0.0:
                        window_layout = describe_spatial_windows(
                            list(raw.shape),
                            geometry_data["patch_size"],
                            geometry_data["stride"],
                            legacy=bool(geometry_data["legacy_embedded_path"]),
                        )
                    lcs_report.record_latent_context(
                        step_index=step_index,
                        raw_latents=raw,
                        active_model=active_model,
                        latent_format=latent_format,
                        window_layout=window_layout,
                    )

                stage = "lcs_transform"
                started = time.perf_counter()
                if film_emulsion is not None:
                    modified_raw = apply_film_emulsion_to_latents(
                        raw,
                        profile,
                        film_emulsion.preset,
                        strength=film_emulsion.effective_strength,
                        contrast_adjustment=film_contrast,
                        exposure_adjustment=film_exposure,
                        saturation_adjustment=film_saturation,
                        temperature_adjustment=film_temperature,
                        tint_adjustment=film_tint,
                        ai_source_compensation_geometry=film_ai_source_compensation_geometry,
                        ai_source_compensation_strength=film_ai_source_compensation_strength,
                        ai_source_compensation=film_ai_source_compensation,
                    )
                else:
                    modified_raw = raw
                timing_ms["lcs_transform"] = (time.perf_counter() - started) * 1000.0

                if detail_active and sharpness_profile is not None:
                    runtime_adapter_name = type(latent_format).__name__
                    if soft_focus_strength > 0.0:
                        stage = "soft_focus"
                        started = time.perf_counter()
                        runtime_gain, gain_reason = resolve_negative_soft_focus_runtime_gain(
                            profile,
                            sharpness_profile,
                            runtime_adapter_name,
                            response_record_authorized=negative_soft_focus_gain_authorized,
                        )
                        tonal_strengths = tuple(
                            float(value)
                            for value in sharpness_profile.tonal_compensation.soft_strengths
                        )
                        tonal_strength_max = max(tonal_strengths, default=0.0)
                        effective_soft_strength = -soft_focus_strength * runtime_gain
                        tonal_lookup_clamped = (
                            tonal_strength_max > 0.0
                            and abs(effective_soft_strength) > tonal_strength_max
                        )
                        if runtime_gain > 1.0:
                            log.warning(
                                "[Zuanfilm.Emulsion][runtime][negative_soft_focus_gain] EXPERIMENTAL_ENABLED "
                                "adapter=%s vae_fingerprint=%s gain=%.2fx requested_strength=%.4f "
                                "effective_displacement_strength=%.4f tonal_lookup_strength=%.4f "
                                "tonal_calibrated_max=%.4f tonal_lookup_clamped=%s "
                                "effective_strength_tonal_calibrated=false production_accepted=false "
                                "reason=%s.",
                                runtime_adapter_name,
                                profile.vae_fingerprint,
                                runtime_gain,
                                -soft_focus_strength,
                                effective_soft_strength,
                                effective_soft_strength,
                                tonal_strength_max,
                                str(tonal_lookup_clamped).lower(),
                                gain_reason,
                            )
                        else:
                            log.info(
                                "[Zuanfilm.Emulsion][runtime][negative_soft_focus_gain] DEFAULT "
                                "adapter=%s vae_fingerprint=%s gain=1.00x reason=%s.",
                                runtime_adapter_name,
                                profile.vae_fingerprint,
                                gain_reason,
                            )
                        modified_raw = apply_soft_focus_to_latents(
                            modified_raw,
                            profile,
                            sharpness_profile,
                            soft_focus_strength,
                            runtime_adapter_name=runtime_adapter_name,
                            negative_soft_focus_gain_authorized=negative_soft_focus_gain_authorized,
                        )
                        timing_ms["soft_focus"] = (time.perf_counter() - started) * 1000.0

                    if texture_strength > 0.0:
                        stage = "texture"
                        started = time.perf_counter()
                        modified_raw = apply_texture_to_latents(
                            modified_raw,
                            profile,
                            sharpness_profile,
                            texture_strength,
                        )
                        timing_ms["texture"] = (time.perf_counter() - started) * 1000.0
                    timing_ms["sharpness"] = timing_ms["soft_focus"] + timing_ms["texture"]

                stage = "process_in"
                started = time.perf_counter()
                adapter_modified = adapter_layout.restore(modified_raw)
                modified = latent_format.process_in(adapter_modified.to(dtype=input_dtype))
                timing_ms["process_in"] = (time.perf_counter() - started) * 1000.0
                if not isinstance(modified, torch.Tensor):
                    raise RuntimeError("model.latent_format.process_in() did not return a tensor.")
                if tuple(modified.shape) != tuple(denoised.shape):
                    raise RuntimeError(
                        "model.latent_format.process_in() changed the sampler latent shape: "
                        f"expected {tuple(denoised.shape)}, received {tuple(modified.shape)}; "
                        f"adapter_layout={adapter_layout.name}."
                    )
                modified = modified.to(dtype=input_dtype)

            timing_ms["callback_total"] = (time.perf_counter() - callback_started) * 1000.0
            log.info(
                "[Zuanfilm.Emulsion][diffusion][step] COMPLETE step=%d input_shape=%s raw_shape=%s "
                "output_shape=%s process_out_ms=%.3f film_ms=%.3f soft_focus_ms=%.3f texture_ms=%.3f "
                "process_in_ms=%.3f callback_ms=%.3f.",
                step_index, tuple(int(v) for v in denoised.shape),
                tuple(int(v) for v in raw.shape), tuple(int(v) for v in modified.shape),
                timing_ms["process_out"], timing_ms["lcs_transform"],
                timing_ms["soft_focus"], timing_ms["texture"],
                timing_ms["process_in"], timing_ms["callback_total"],
            )
            if lcs_report is not None:
                lcs_report.record_active_step(
                    step_index=step_index,
                    raw_latents=raw,
                    active_model=active_model,
                    latent_format=latent_format,
                    window_layout=window_layout,
                    finite_checks=_finite_checks(
                        denoised_input_finite=denoised,
                        raw_latent_finite=raw,
                        transformed_latent_finite=modified_raw,
                        denoised_output_finite=modified,
                    ),
                    timing_ms=timing_ms,
                )
                if _is_final_callback(step_index, _schedule_length(sigmas)):
                    lcs_report.finalize(reason="terminal_sampler_callback")
            return modified
        except Exception as exc:
            log.exception(
                "[Zuanfilm.Emulsion][diffusion][step] FAILED step=%s stage=%s input_shape=%s "
                "raw_shape=%s elapsed_ms=%.3f.",
                step_index, stage, tuple(int(v) for v in denoised.shape),
                tuple(int(v) for v in raw.shape) if isinstance(raw, torch.Tensor) else "unavailable",
                (time.perf_counter() - callback_started) * 1000.0,
            )
            if lcs_report is not None:
                timing_ms["callback_total"] = (time.perf_counter() - callback_started) * 1000.0
                lcs_report.record_failed_step(
                    step_index=step_index,
                    stage=stage,
                    raw_latents=raw,
                    window_layout=window_layout,
                    finite_checks=_finite_checks(
                        denoised_input_finite=denoised,
                        raw_latent_finite=raw,
                        transformed_latent_finite=modified_raw,
                    ),
                    timing_ms=timing_ms,
                )
                lcs_report.record_error(step_index=step_index, stage=stage, error=exc)
                lcs_report.finalize(reason="runtime_error")
                log.error(
                    "[Zuanfilm.Emulsion] Runtime failure at step %s during %s. In-memory diagnostic snapshot:\n%s",
                    step_index,
                    stage,
                    lcs_report.to_json(),
                    exc_info=True,
                )
            raise

    return post_cfg
