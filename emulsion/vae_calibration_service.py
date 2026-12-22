# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Internal VAE profile-calibration service used by the public Zuanfilm Emulsion node."""
from __future__ import annotations

import logging
import time
from dataclasses import replace
from pathlib import Path

from .calibration import calibrate_vae_with_compensation, vae_fingerprint
from .vae_bridge import inspect_vae_capabilities
from .contracts import PROFILE_SCHEMA
from .calibration_protocols import (
    OKLCH_V2_HOLDOUT_COUNT,
    OKLCH_V2_PROTOCOL, OKLCH_V2_STIMULUS_SEED, OKLCH_V2_TRAINING_COUNT,
    OKLCH_V2_VAE_SAMPLING_SEED, OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED,
    calibration_policy_for_fingerprint,
)
from .profile_store import load_compensation_profile, load_profile, save_profile

log = logging.getLogger("Zuanfilm.Emulsion")
PACKAGE_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PACKAGE_ROOT / "data" / "cache"


class ZuanfilmVaeCalibration:
    """Internal service for fingerprint-routed VAE color calibration."""

    @classmethod
    def calibrate_profile(
        cls,
        vae,
        sample_count=192,
        image_size=256,
        batch_size=4,
        cache_mode="use_cache",
    ):
        """Run the existing calibration path and return cache diagnostics.

        The grading node calls this method internally. All internal callers share one
        implementation of profile generation, holdout checks, cache migration and
        fingerprint-scoped persistence.
        """
        if cache_mode not in ("use_cache", "recalibrate"):
            raise ValueError("cache_mode must be 'use_cache' or 'recalibrate'.")
        started = time.perf_counter()
        sample_count = int(sample_count)
        image_size = int(image_size)
        batch_size = int(batch_size)
        fingerprint = vae_fingerprint(vae)
        capabilities = inspect_vae_capabilities(vae)
        log.info(
            "[Zuanfilm.Emulsion][bridge][discover] vae=%s fingerprint=%s latent_dim=%s not_video=%s "
            "latent_channels=%s device=%s dtype=%s offload_device=%s encode=%s signature=%s "
            "encode_input_layout=%s decode=%s signature=%s decode_output_layout=%s "
            "decoder_alternatives=%s metadata_access_errors=%s.",
            capabilities.vae_class, fingerprint,
            capabilities.latent_dim if capabilities.latent_dim is not None else "not_exposed",
            capabilities.not_video if capabilities.not_video is not None else "not_exposed",
            capabilities.latent_channels if capabilities.latent_channels is not None else "not_exposed",
            capabilities.device, capabilities.dtype, capabilities.offload_device,
            capabilities.encode_callable, capabilities.encode_signature,
            capabilities.declared_encode_input_layout, capabilities.decode_callable,
            capabilities.decode_signature, capabilities.declared_decode_output_layout,
            capabilities.decoder_alternatives, capabilities.metadata_access_errors,
        )
        vae_class = f"{type(vae).__module__}.{type(vae).__qualname__}"
        log.info(
            "[Zuanfilm.Emulsion][calibration][vae_profile] START vae=%s fingerprint=%s encode_callable=%s "
            "decode_callable=%s cache_mode=%s samples=%d image_size=%d batch_size=%d.",
            vae_class, fingerprint, capabilities.encode_callable,
            capabilities.decode_callable, cache_mode, sample_count, image_size, batch_size,
        )
        policy = calibration_policy_for_fingerprint(fingerprint)
        requested_sample_count = sample_count
        stimulus_manifest_sha256 = ""
        effective_sample_count = sample_count
        if policy.uses_oklch_v2:
            from .calibration import _oklch_v2_manifest_sha256
            from .stimuli import build_oklch_v2_stimuli

            training_stimuli, holdout_stimuli = build_oklch_v2_stimuli(OKLCH_V2_STIMULUS_SEED)
            stimulus_manifest_sha256 = _oklch_v2_manifest_sha256(
                training_stimuli, holdout_stimuli, policy.calibration_method
            )
            effective_sample_count = OKLCH_V2_TRAINING_COUNT
            method_prefix = "oklch_v2_semantic_hue" if policy.uses_semantic_hue else "oklch_v2"
            method_cache_key = (
                f"{method_prefix}_n{OKLCH_V2_TRAINING_COUNT}_h{OKLCH_V2_HOLDOUT_COUNT}"
                f"_stim{OKLCH_V2_STIMULUS_SEED}"
                f"_vae{OKLCH_V2_VAE_SAMPLING_SEED}_hvae{OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED}"
                f"_{stimulus_manifest_sha256[:16]}"
            )
            stem = f"lcs_{fingerprint}_{method_cache_key}_s{image_size}"
        else:
            # Keep the exact legacy cache filename for backward compatibility.
            stem = f"lcs_{fingerprint}_n{effective_sample_count}_s{image_size}"
        cache_path = CACHE_DIR / f"{stem}.safetensors"
        legacy_compensation_cache_path = CACHE_DIR / f"{stem}_compensation.safetensors"
        status = "calibrated"
        vae_training_seed = OKLCH_V2_VAE_SAMPLING_SEED if policy.uses_oklch_v2 else None
        vae_holdout_seed = OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED if policy.uses_oklch_v2 else None
        log.info(
            "[Zuanfilm.Emulsion][calibration][policy] SELECTED fingerprint=%s protocol=%s reason=%s "
            "requested_sample_count=%d effective_training_count=%d holdout_count=%d stimulus_seed=%s "
            "vae_training_seed=%s vae_holdout_seed=%s cache_file=%s.",
            fingerprint, policy.protocol, policy.reason, requested_sample_count, effective_sample_count,
            OKLCH_V2_HOLDOUT_COUNT if policy.uses_oklch_v2 else max(16, min(64, effective_sample_count // 4)),
            OKLCH_V2_STIMULUS_SEED if policy.uses_oklch_v2 else "legacy",
            vae_training_seed if vae_training_seed is not None else "legacy",
            vae_holdout_seed if vae_holdout_seed is not None else "legacy",
            cache_path.name,
        )

        if cache_mode == "use_cache" and cache_path.is_file():
            try:
                profile = load_profile(cache_path)
                if profile.vae_fingerprint == fingerprint:
                    if policy.uses_oklch_v2 and (
                        profile.calibration_method != policy.calibration_method
                        or profile.sample_count != OKLCH_V2_TRAINING_COUNT
                        or profile.holdout_count != OKLCH_V2_HOLDOUT_COUNT
                        or profile.stimulus_seed != OKLCH_V2_STIMULUS_SEED
                        or profile.vae_sampling_seed != OKLCH_V2_VAE_SAMPLING_SEED
                        or profile.holdout_vae_sampling_seed != OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED
                        or profile.stimulus_manifest_sha256 != stimulus_manifest_sha256
                    ):
                        raise ValueError("Cached profile provenance does not match the selected OKLCH V2 protocol identity.")
                    if not policy.uses_oklch_v2 and profile.calibration_method.startswith("oklch_v2_"):
                        raise ValueError("Cached profile uses OKLCH V2 but the current fingerprint policy selects legacy HSV.")
                    # Upgrade the previous two-file cache layout into one public
                    # LCS_PROFILE bundle without forcing an expensive recalibration.
                    if profile.compensation_profile is None and legacy_compensation_cache_path.is_file():
                        legacy_bundle = load_compensation_profile(legacy_compensation_cache_path)
                        legacy_bundle.validate(
                            expected_fingerprint=fingerprint,
                            expected_channels=profile.latent_channels,
                        )
                        profile = replace(
                            profile,
                            profile_schema=PROFILE_SCHEMA,
                            compensation_profile=legacy_bundle,
                        )
                        save_profile(profile, cache_path)
                        status = "migrated_legacy_cache"
                        log.info(
                            "[Zuanfilm.Emulsion] Migrated the legacy two-file calibration cache into one LCS_PROFILE bundle."
                        )

                    profile.validate()
                    if policy.uses_semantic_hue and (
                        profile.semantic_hue_diagnostics.get("status") != "accepted"
                        or not profile.hue_geometry().valid
                    ):
                        raise ValueError(
                            "Cached Qwen semantic-hue profile lacks an accepted independent-holdout result "
                            "or has invalid circular hue geometry."
                        )
                    if profile.compensation_profile is not None:
                        profile.bind_runtime_vae(vae)
                        if status != "migrated_legacy_cache":
                            status = "cache_hit"
                        log.info(
                            "[Zuanfilm.Emulsion][calibration][vae_profile] CACHE_HIT file=%s patch_sizes=%s elapsed_ms=%.3f.",
                            cache_path.name, sorted(profile.compensation_profile.profiles),
                            (time.perf_counter() - started) * 1000.0,
                        )
                        return profile, {
                            "status": status,
                            "cache_mode": cache_mode,
                            "cache_file": cache_path.name,
                            "vae_fingerprint": fingerprint,
                            "sample_count": sample_count,
                            "effective_training_count": profile.sample_count,
                            "calibration_protocol": policy.protocol,
                            "calibration_policy_reason": policy.reason,
                            "stimulus_seed": profile.stimulus_seed,
                            "vae_sampling_seed": profile.vae_sampling_seed,
                            "holdout_vae_sampling_seed": profile.holdout_vae_sampling_seed,
                            "holdout_count": profile.holdout_count,
                            "stimulus_manifest_sha256": profile.stimulus_manifest_sha256,
                            "semantic_hue_diagnostics": profile.semantic_hue_diagnostics,
                            "image_size": image_size,
                            "batch_size": batch_size,
                            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
                        }
            except Exception as exc:
                status = "recalibrated_invalid_cache"
                log.warning("[Zuanfilm.Emulsion] Cached composite LCS_PROFILE could not be loaded; recalibrating: %s", exc)

        if cache_mode == "recalibrate":
            status = "recalibrated"
        profile = calibrate_vae_with_compensation(
            vae,
            sample_count=effective_sample_count,
            image_size=image_size,
            batch_size=batch_size,
            fingerprint=fingerprint,
            calibration_protocol=policy.protocol,
        )
        if policy.uses_oklch_v2:
            if (
                profile.calibration_method != policy.calibration_method
                or profile.stimulus_manifest_sha256 != stimulus_manifest_sha256
                or profile.stimulus_seed != OKLCH_V2_STIMULUS_SEED
                or profile.vae_sampling_seed != OKLCH_V2_VAE_SAMPLING_SEED
                or profile.holdout_vae_sampling_seed != OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED
                or profile.holdout_count != OKLCH_V2_HOLDOUT_COUNT
            ):
                raise RuntimeError("Generated OKLCH V2 profile provenance does not match its selected cache identity.")
        if policy.uses_semantic_hue and (
            profile.semantic_hue_diagnostics.get("status") != "accepted"
            or not profile.hue_geometry().valid
        ):
            raise RuntimeError(
                "Generated Qwen semantic-hue profile failed its independent-holdout acceptance gate; "
                "the profile was not persisted or passed to Emulsion."
            )
        save_profile(profile, cache_path)
        profile.bind_runtime_vae(vae)
        log.info("[Zuanfilm.Emulsion] Composite LCS_PROFILE saved: %s", profile.summary())
        log.info(
            "[Zuanfilm.Emulsion][calibration][vae_profile] COMPLETE status=%s file=%s fingerprint=%s "
            "channels=%d basis_shape=%s color_samples=%d image_size=%d elapsed_ms=%.3f.",
            status, cache_path.name, fingerprint, profile.latent_channels, tuple(profile.basis.shape),
            profile.sample_count, profile.image_size, (time.perf_counter() - started) * 1000.0,
        )
        log.info(
            "[Zuanfilm.Emulsion] Internal calibration profile contains canonical film basis plus compensation spaces=%s.",
            sorted(profile.compensation_profile.profiles) if profile.compensation_profile is not None else [],
        )
        return profile, {
            "status": status,
            "cache_mode": cache_mode,
            "cache_file": cache_path.name,
            "vae_fingerprint": fingerprint,
            "sample_count": sample_count,
            "effective_training_count": profile.sample_count,
            "calibration_protocol": policy.protocol,
            "calibration_policy_reason": policy.reason,
            "stimulus_seed": profile.stimulus_seed,
            "vae_sampling_seed": profile.vae_sampling_seed,
            "holdout_vae_sampling_seed": profile.holdout_vae_sampling_seed,
            "holdout_count": profile.holdout_count,
            "stimulus_manifest_sha256": profile.stimulus_manifest_sha256,
            "semantic_hue_diagnostics": profile.semantic_hue_diagnostics,
            "image_size": image_size,
            "batch_size": batch_size,
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }
