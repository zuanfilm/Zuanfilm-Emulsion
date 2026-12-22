# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Internal Soft Focus/Texture calibration service; not a ComfyUI node."""
from __future__ import annotations

import logging
import time
from pathlib import Path

from .calibration import resolve_profile_vae_fingerprint
from .contracts import LCSProfile
from .profile_store import load_sharpness_profile, save_sharpness_profile
from .sharpness import calibrate_sharpness, lcs_profile_fingerprint
from .vae_bridge import inspect_vae_capabilities

log = logging.getLogger("Zuanfilm.Emulsion")
PACKAGE_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PACKAGE_ROOT / "data" / "cache"


class ZuanfilmDetailCalibrationService:
    @staticmethod
    def _negative_soft_focus_response_metadata(
        vae, profile, sharpness_profile, *, image_size, batch_size, cache_mode
    ):
        """Collect the optional diagnostic without affecting the main profile/runtime."""
        try:
            from .soft_focus_response import calibrate_or_load_negative_soft_focus_response

            return calibrate_or_load_negative_soft_focus_response(
                vae, profile, sharpness_profile,
                image_size=image_size,
                batch_size=batch_size,
                cache_dir=CACHE_DIR / "soft_focus_response",
                force_recalibrate=(cache_mode == "recalibrate"),
            )
        except Exception as exc:
            # The response sidecar is observational only. Even identity/fingerprint
            # failures must not invalidate a valid sharpness profile or block Soft.
            log.exception(
                "[Zuanfilm.Emulsion][calibration][negative_soft_focus_response] "
                "UNEXPECTED_FAILURE non_blocking=true."
            )
            return {
                "schema": "LCS_NEGATIVE_SOFT_RESPONSE@1.2.0",
                "status": "failed_non_blocking",
                "diagnostic_only": True,
                "runtime_mapping_applied": False,
                "reason": f"{type(exc).__name__}: {exc}",
            }

    @classmethod
    def calibrate_profile(
        cls,
        vae,
        profile,
        image_size=256,
        batch_size=4,
        cache_mode="use_cache",
        negative_soft_focus_required=False,
    ):
        """Run sharpness calibration and optionally measure negative Soft response."""
        if cache_mode not in ("use_cache", "recalibrate"):
            raise ValueError("cache_mode must be 'use_cache' or 'recalibrate'.")
        started = time.perf_counter()
        image_size = int(image_size)
        batch_size = int(batch_size)
        if not isinstance(profile, LCSProfile):
            raise TypeError("profile must be an LCS_PROFILE produced by Zuanfilm Emulsion internal VAE calibration.")
        profile.validate()
        fingerprint = resolve_profile_vae_fingerprint(vae, profile)
        color_hash = lcs_profile_fingerprint(profile)
        capabilities = inspect_vae_capabilities(vae)
        log.info(
            "[Zuanfilm.Emulsion][calibration][sharpness_profile] START vae=%s fingerprint=%s "
            "encode_callable=%s decode_callable=%s cache_mode=%s image_size=%d batch_size=%d.",
            f"{type(vae).__module__}.{type(vae).__qualname__}", fingerprint,
            capabilities.encode_callable, capabilities.decode_callable,
            cache_mode, image_size, batch_size,
        )
        cache_path = CACHE_DIR / f"sharpness_{fingerprint}_{color_hash}_s{image_size}.safetensors"
        status = "calibrated"
        if cache_mode == "use_cache" and cache_path.is_file():
            try:
                cached = load_sharpness_profile(cache_path, profile)
                log.info("[Zuanfilm.Emulsion][calibration][sharpness_profile] CACHE_HIT file=%s summary=%s", cache_path.name, cached.summary())
                metadata = {
                    "status": "cache_hit",
                    "cache_mode": cache_mode,
                    "cache_file": cache_path.name,
                    "vae_fingerprint": fingerprint,
                    "color_profile_fingerprint": color_hash,
                    "image_size": image_size,
                    "batch_size": batch_size,
                    "microdetail_reconstruction": cached.summary()["microdetail_reconstruction"],
                    "negative_soft_lightness": cached.summary()["negative_soft_lightness"],
                    "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
                }
                if negative_soft_focus_required:
                    metadata["negative_soft_focus_response"] = cls._negative_soft_focus_response_metadata(
                        vae, profile, cached,
                        image_size=image_size, batch_size=batch_size, cache_mode=cache_mode,
                    )
                return cached, metadata
            except Exception as exc:
                status = "recalibrated_invalid_cache"
                log.warning("[Zuanfilm.Emulsion] Cached sharpness profile could not be loaded; recalibrating: %s", exc)

        if cache_mode == "recalibrate":
            status = "recalibrated"
        sharpness_profile = calibrate_sharpness(
            vae=vae,
            color_profile=profile,
            vae_fingerprint=fingerprint,
            image_size=image_size,
            batch_size=batch_size,
        )
        save_sharpness_profile(sharpness_profile, cache_path)
        log.info("[Zuanfilm.Emulsion] Sharpness profile saved: %s", sharpness_profile.summary())
        log.info(
            "[Zuanfilm.Emulsion][calibration][sharpness_profile] COMPLETE status=%s file=%s "
            "schema=%s elapsed_ms=%.3f.",
            status, cache_path.name, sharpness_profile.profile_schema,
            (time.perf_counter() - started) * 1000.0,
        )
        metadata = {
            "status": status,
            "cache_mode": cache_mode,
            "cache_file": cache_path.name,
            "vae_fingerprint": fingerprint,
            "color_profile_fingerprint": color_hash,
            "image_size": image_size,
            "batch_size": batch_size,
            "microdetail_reconstruction": sharpness_profile.summary()["microdetail_reconstruction"],
            "negative_soft_lightness": sharpness_profile.summary()["negative_soft_lightness"],
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 3),
        }
        if negative_soft_focus_required:
            metadata["negative_soft_focus_response"] = cls._negative_soft_focus_response_metadata(
                vae, profile, sharpness_profile,
                image_size=image_size, batch_size=batch_size, cache_mode=cache_mode,
            )
        return sharpness_profile, metadata
