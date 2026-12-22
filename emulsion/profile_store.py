# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Safe, versioned LCS profile persistence."""
from __future__ import annotations

from pathlib import Path
import os

import torch
from safetensors import safe_open
from safetensors.torch import save_file

from .contracts import LCSProfile, PROFILE_SCHEMA


def save_profile(profile: LCSProfile, path: str | Path) -> None:
    """Persist one composite LCS_PROFILE, including optional compensation spaces."""
    from .contracts import LCSCompensationProfile
    import json

    profile.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tensors = {
        "basis": profile.basis.detach().to("cpu", torch.float32).contiguous(),
        "mean": profile.mean.detach().to("cpu", torch.float32).contiguous(),
        "anchor_lcs": profile.anchor_lcs.detach().to("cpu", torch.float32).contiguous(),
        "explained_variance": profile.explained_variance.detach().to("cpu", torch.float32).contiguous(),
    }
    metadata = {
        "profile_schema": profile.profile_schema,
        "vae_fingerprint": profile.vae_fingerprint,
        "chroma_reference_radius": repr(float(profile.chroma_reference_radius)),
        "latent_channels": str(int(profile.latent_channels)),
        "patch_size": str(int(profile.patch_size)),
        "sample_count": str(int(profile.sample_count)),
        "image_size": str(int(profile.image_size)),
        "heldout_color_reconstruction_error": repr(float(profile.heldout_color_reconstruction_error)),
        "calibration_method": profile.calibration_method,
        "stimulus_seed": "" if profile.stimulus_seed is None else str(int(profile.stimulus_seed)),
        "vae_sampling_seed": "" if profile.vae_sampling_seed is None else str(int(profile.vae_sampling_seed)),
        "holdout_vae_sampling_seed": "" if profile.holdout_vae_sampling_seed is None else str(int(profile.holdout_vae_sampling_seed)),
        "holdout_count": str(int(profile.holdout_count)),
        "stimulus_manifest_sha256": profile.stimulus_manifest_sha256,
        "semantic_hue_diagnostics": json.dumps(profile.semantic_hue_diagnostics, sort_keys=True, separators=(",", ":")),
    }

    bundle = profile.compensation_profile
    if bundle is not None:
        if not isinstance(bundle, LCSCompensationProfile):
            raise TypeError("LCS_PROFILE compensation component must be an LCSCompensationProfile.")
        bundle.validate(
            expected_fingerprint=profile.vae_fingerprint,
            expected_channels=profile.latent_channels,
        )
        metadata.update({
            "compensation_profile_schema": bundle.profile_schema,
            "compensation_vae_fingerprint": bundle.vae_fingerprint,
            "compensation_latent_channels": str(int(bundle.latent_channels)),
            "compensation_sample_count": str(int(bundle.sample_count)),
            "compensation_image_size": str(int(bundle.image_size)),
            "compensation_patch_sizes": json.dumps(sorted(int(size) for size in bundle.profiles)),
        })
        for patch_size, subprofile in bundle.profiles.items():
            prefix = f"comp_p{int(patch_size)}_"
            tensors[prefix + "basis"] = subprofile.basis.detach().to("cpu", torch.float32).contiguous().clone()
            tensors[prefix + "mean"] = subprofile.mean.detach().to("cpu", torch.float32).contiguous().clone()
            tensors[prefix + "anchor_lcs"] = subprofile.anchor_lcs.detach().to("cpu", torch.float32).contiguous().clone()
            tensors[prefix + "explained_variance"] = subprofile.explained_variance.detach().to("cpu", torch.float32).contiguous().clone()
            metadata[prefix + "chroma_reference_radius"] = repr(float(subprofile.chroma_reference_radius))
            metadata[prefix + "heldout_error"] = repr(float(subprofile.heldout_color_reconstruction_error))
            metadata[prefix + "calibration_method"] = subprofile.calibration_method

    temporary_path = path.with_suffix(path.suffix + ".tmp")
    save_file(tensors, str(temporary_path), metadata=metadata)
    os.replace(temporary_path, path)


def load_profile(path: str | Path) -> LCSProfile:
    """Load one LCS_PROFILE and any internally bundled geometry profiles.

    Legacy LCS_PROFILE@1.1.0 assets remain valid without compensation data; they
    retain the canonical 2x2 route and can be recalibrated to enable 1x1/3x3/4x4.
    """
    import json
    from .contracts import (
        PROFILE_SCHEMA,
        LEGACY_PROFILE_SCHEMAS,
        LCSCompensationProfile,
        LCSCompensationSubprofile,
    )

    path = Path(path)
    with safe_open(str(path), framework="pt", device="cpu") as handle:
        metadata = handle.metadata() or {}
        supported_schemas = (PROFILE_SCHEMA, *LEGACY_PROFILE_SCHEMAS)
        if metadata.get("profile_schema") not in supported_schemas:
            raise ValueError(
                f"Cached profile schema {metadata.get('profile_schema')!r} is not supported; "
                f"expected one of {supported_schemas}."
            )
        tensors = {key: handle.get_tensor(key) for key in handle.keys()}

    required = {"basis", "mean", "anchor_lcs", "explained_variance"}
    if not required.issubset(tensors):
        raise ValueError(f"Cached profile is missing tensors: {sorted(required - set(tensors))}.")

    compensation_profile = None
    compensation_schema = metadata.get("compensation_profile_schema")
    if compensation_schema:
        from .contracts import COMPENSATION_PROFILE_SCHEMA
        if compensation_schema != COMPENSATION_PROFILE_SCHEMA:
            raise ValueError(
                f"Bundled compensation schema {compensation_schema!r} is not supported; "
                f"expected {COMPENSATION_PROFILE_SCHEMA!r}."
            )
        patch_sizes = tuple(int(size) for size in json.loads(metadata.get("compensation_patch_sizes", "[]")))
        subprofiles = {}
        for patch_size in patch_sizes:
            prefix = f"comp_p{patch_size}_"
            required_comp = {prefix + key for key in ("basis", "mean", "anchor_lcs", "explained_variance")}
            if not required_comp.issubset(tensors):
                raise ValueError(
                    f"Composite LCS_PROFILE is missing compensation tensors for {patch_size}x{patch_size}: "
                    f"{sorted(required_comp - set(tensors))}."
                )
            subprofiles[patch_size] = LCSCompensationSubprofile(
                basis=tensors[prefix + "basis"],
                mean=tensors[prefix + "mean"],
                anchor_lcs=tensors[prefix + "anchor_lcs"],
                explained_variance=tensors[prefix + "explained_variance"],
                chroma_reference_radius=float(metadata[prefix + "chroma_reference_radius"]),
                latent_channels=int(metadata["compensation_latent_channels"]),
                patch_size=patch_size,
                vae_fingerprint=metadata["compensation_vae_fingerprint"],
                sample_count=int(metadata["compensation_sample_count"]),
                image_size=int(metadata["compensation_image_size"]),
                heldout_color_reconstruction_error=float(metadata.get(prefix + "heldout_error", "0")),
                calibration_method=metadata.get(prefix + "calibration_method", "solid_color_pca_v1"),
            )
        compensation_profile = LCSCompensationProfile(
            profiles=subprofiles,
            vae_fingerprint=metadata["compensation_vae_fingerprint"],
            latent_channels=int(metadata["compensation_latent_channels"]),
            sample_count=int(metadata["compensation_sample_count"]),
            image_size=int(metadata["compensation_image_size"]),
            profile_schema=compensation_schema,
        )

    profile = LCSProfile(
        basis=tensors["basis"],
        mean=tensors["mean"],
        anchor_lcs=tensors["anchor_lcs"],
        explained_variance=tensors["explained_variance"],
        chroma_reference_radius=float(metadata["chroma_reference_radius"]),
        latent_channels=int(metadata["latent_channels"]),
        patch_size=int(metadata["patch_size"]),
        vae_fingerprint=metadata["vae_fingerprint"],
        sample_count=int(metadata["sample_count"]),
        image_size=int(metadata["image_size"]),
        heldout_color_reconstruction_error=float(metadata.get("heldout_color_reconstruction_error", "0")),
        calibration_method=metadata.get("calibration_method", "solid_color_pca_v1"),
        profile_schema=metadata["profile_schema"],
        stimulus_seed=(int(metadata["stimulus_seed"]) if metadata.get("stimulus_seed") else None),
        vae_sampling_seed=(int(metadata["vae_sampling_seed"]) if metadata.get("vae_sampling_seed") else None),
        holdout_vae_sampling_seed=(int(metadata["holdout_vae_sampling_seed"]) if metadata.get("holdout_vae_sampling_seed") else None),
        holdout_count=int(metadata.get("holdout_count", "0")),
        stimulus_manifest_sha256=metadata.get("stimulus_manifest_sha256", ""),
        semantic_hue_diagnostics=json.loads(metadata.get("semantic_hue_diagnostics", "{}")),
        compensation_profile=compensation_profile,
    )
    profile.validate()
    return profile


def save_sharpness_profile(profile, path: str | Path) -> None:
    """Persist an LCS-sharpness profile as a small safetensors asset."""
    from .sharpness import LCSSharpnessProfile
    import json

    if not isinstance(profile, LCSSharpnessProfile):
        raise TypeError("Expected an LCSSharpnessProfile.")
    profile.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "profile_schema": profile.profile_schema,
        "vae_fingerprint": profile.vae_fingerprint,
        "color_profile_fingerprint": profile.color_profile_fingerprint,
        "latent_channels": str(int(profile.latent_channels)),
        "patch_size": str(int(profile.patch_size)),
        "image_size": str(int(profile.image_size)),
        "frequencies": json.dumps(list(profile.frequencies)),
        "frequency_correlation": repr(float(profile.frequency_correlation)),
        "stimulus_count": str(int(profile.stimulus_count)),
        "band_correlations": json.dumps(list(profile.band_correlations)),
        "band_fallbacks": json.dumps([bool(value) for value in profile.band_fallbacks]),
        "microdetail_baseline_ratio": repr(float(profile.microdetail_baseline_ratio)),
        "microdetail_candidate_ratio": repr(float(profile.microdetail_candidate_ratio)),
        "microdetail_reconstruction_confidence": repr(float(profile.microdetail_reconstruction_confidence)),
        "microdetail_reconstruction_samples": str(int(profile.microdetail_reconstruction_samples)),
        "microdetail_reconstruction_available": "true" if profile.microdetail_reconstruction_available else "false",
        "negative_soft_lightness_compensation": repr(float(profile.negative_soft_lightness_compensation)),
        "negative_soft_lightness_loss": repr(float(profile.negative_soft_lightness_loss)),
        "negative_soft_lightness_retention": repr(float(profile.negative_soft_lightness_retention)),
        "negative_soft_lightness_samples": str(int(profile.negative_soft_lightness_samples)),
        "negative_soft_lightness_available": "true" if profile.negative_soft_lightness_available else "false",
        "microdetail_diagnostics": json.dumps(profile.microdetail_diagnostics.summary(), sort_keys=True),
        "negative_soft_lightness_diagnostics": json.dumps(profile.negative_soft_lightness_diagnostics.summary(), sort_keys=True),
        "decoder_validation_frequencies": json.dumps(list(profile.decoder_validation_frequencies)),
        "decoder_validation_orientations": json.dumps(list(profile.decoder_validation_orientations)),
        "decoder_frequency_mtf": json.dumps(list(profile.decoder_frequency_mtf)),
        "decoder_texture_retention": json.dumps(list(profile.decoder_texture_retention)),
        "decoder_validation_confidence": repr(float(profile.decoder_validation_confidence)),
        "decoder_validation_diagnostics": json.dumps(profile.decoder_validation_diagnostics.summary(), sort_keys=True),
        "tonal_compensation_schema": profile.tonal_compensation.profile_schema,
        "tonal_compensation_state": profile.tonal_compensation.state,
        "tonal_compensation_sample_count": str(int(profile.tonal_compensation.sample_count)),
        "tonal_compensation_tone_positions": json.dumps(list(profile.tonal_compensation.tone_positions)),
        "tonal_compensation_latent_coordinate_knots": json.dumps(
            list(profile.tonal_compensation.latent_coordinate_knots)
        ),
        "tonal_compensation_latent_tone_knots": json.dumps(
            list(profile.tonal_compensation.latent_tone_knots)
        ),
        "tonal_compensation_tone_mapping_fit_rms": repr(float(profile.tonal_compensation.tone_mapping_fit_rms)),
        "tonal_compensation_tone_mapping_fit_max_error": repr(
            float(profile.tonal_compensation.tone_mapping_fit_max_error)
        ),
        "tonal_compensation_neutral_axis_color_alignment": repr(
            float(profile.tonal_compensation.neutral_axis_color_alignment)
        ),
        "tonal_compensation_soft_strengths": json.dumps(list(profile.tonal_compensation.soft_strengths)),
        "tonal_compensation_diagnostics": json.dumps(profile.tonal_compensation.diagnostics.summary(), sort_keys=True),
    }
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    tensors = {
        "direction": profile.direction.detach().to("cpu", torch.float32).contiguous(),
        "band_directions": profile.band_directions.detach().to("cpu", torch.float32).contiguous(),
        "tonal_coefficients": profile.tonal_compensation.coefficients.detach().to("cpu", torch.float32).contiguous(),
        "tonal_retention": profile.tonal_compensation.retention.detach().to("cpu", torch.float32).contiguous(),
        "tonal_safe_mask": profile.tonal_compensation.safe_mask.detach().to("cpu", torch.uint8).contiguous(),
        "tonal_target_mask": profile.tonal_compensation.target_mask.detach().to("cpu", torch.uint8).contiguous(),
    }
    if profile.tonal_compensation.neutral_black_anchor.numel():
        tensors["tonal_neutral_black_anchor"] = profile.tonal_compensation.neutral_black_anchor.detach().to(
            "cpu", torch.float32
        ).contiguous()
        tensors["tonal_neutral_white_anchor"] = profile.tonal_compensation.neutral_white_anchor.detach().to(
            "cpu", torch.float32
        ).contiguous()
    save_file(tensors, str(temporary_path), metadata=metadata)
    os.replace(temporary_path, path)


def load_sharpness_profile(path: str | Path, color_profile=None):
    """Load a calibrated sharpness profile and optionally validate its color basis binding."""
    from .sharpness import (
        CalibrationStageDiagnostics, LCSSharpnessProfile, SHARPNESS_PROFILE_SCHEMA,
        TonalCompensationProfile,
    )
    import json

    with safe_open(str(Path(path)), framework="pt", device="cpu") as handle:
        metadata = handle.metadata() or {}
        if metadata.get("profile_schema") != SHARPNESS_PROFILE_SCHEMA:
            raise ValueError(
                f"Cached sharpness schema {metadata.get('profile_schema')!r} is not supported; "
                f"expected {SHARPNESS_PROFILE_SCHEMA!r}."
            )
        required_tensors = {
            "direction", "band_directions", "tonal_coefficients", "tonal_retention",
            "tonal_safe_mask", "tonal_target_mask",
        }
        if not required_tensors.issubset(handle.keys()):
            raise ValueError(
                f"Cached sharpness profile is missing tensors: {sorted(required_tensors - set(handle.keys()))}."
            )
        direction = handle.get_tensor("direction")
        band_directions = handle.get_tensor("band_directions")
        tonal_coefficients = handle.get_tensor("tonal_coefficients")
        tonal_retention = handle.get_tensor("tonal_retention")
        tonal_safe_mask = handle.get_tensor("tonal_safe_mask").to(torch.bool)
        tonal_target_mask = handle.get_tensor("tonal_target_mask").to(torch.bool)
        neutral_black_anchor = (
            handle.get_tensor("tonal_neutral_black_anchor")
            if "tonal_neutral_black_anchor" in handle.keys() else torch.empty(0, dtype=torch.float32)
        )
        neutral_white_anchor = (
            handle.get_tensor("tonal_neutral_white_anchor")
            if "tonal_neutral_white_anchor" in handle.keys() else torch.empty(0, dtype=torch.float32)
        )
    tonal_profile = TonalCompensationProfile(
        tone_positions=tuple(float(v) for v in json.loads(metadata["tonal_compensation_tone_positions"])),
        soft_strengths=tuple(float(v) for v in json.loads(metadata["tonal_compensation_soft_strengths"])),
        coefficients=tonal_coefficients,
        retention=tonal_retention,
        safe_mask=tonal_safe_mask,
        target_mask=tonal_target_mask,
        state=metadata["tonal_compensation_state"],
        sample_count=int(metadata["tonal_compensation_sample_count"]),
        diagnostics=CalibrationStageDiagnostics(
            **json.loads(metadata.get("tonal_compensation_diagnostics", "{}"))
        ),
        profile_schema=metadata["tonal_compensation_schema"],
        latent_coordinate_knots=tuple(
            float(v) for v in json.loads(metadata.get("tonal_compensation_latent_coordinate_knots", "[]"))
        ),
        latent_tone_knots=tuple(
            float(v) for v in json.loads(metadata.get("tonal_compensation_latent_tone_knots", "[]"))
        ),
        tone_mapping_fit_rms=float(metadata.get("tonal_compensation_tone_mapping_fit_rms", "0")),
        tone_mapping_fit_max_error=float(metadata.get("tonal_compensation_tone_mapping_fit_max_error", "0")),
        neutral_black_anchor=neutral_black_anchor,
        neutral_white_anchor=neutral_white_anchor,
        neutral_axis_color_alignment=float(metadata.get("tonal_compensation_neutral_axis_color_alignment", "0")),
    )
    profile = LCSSharpnessProfile(
        direction=direction,
        band_directions=band_directions,
        band_correlations=tuple(float(v) for v in json.loads(metadata["band_correlations"])),
        band_fallbacks=tuple(bool(v) for v in json.loads(metadata["band_fallbacks"])),
        vae_fingerprint=metadata["vae_fingerprint"],
        color_profile_fingerprint=metadata["color_profile_fingerprint"],
        latent_channels=int(metadata["latent_channels"]),
        patch_size=int(metadata["patch_size"]),
        image_size=int(metadata["image_size"]),
        frequencies=tuple(float(v) for v in json.loads(metadata["frequencies"])),
        frequency_correlation=float(metadata["frequency_correlation"]),
        stimulus_count=int(metadata["stimulus_count"]),
        microdetail_baseline_ratio=float(metadata["microdetail_baseline_ratio"]),
        microdetail_candidate_ratio=float(metadata["microdetail_candidate_ratio"]),
        microdetail_reconstruction_confidence=float(metadata["microdetail_reconstruction_confidence"]),
        microdetail_reconstruction_samples=int(metadata["microdetail_reconstruction_samples"]),
        microdetail_reconstruction_available=metadata["microdetail_reconstruction_available"].lower() == "true",
        negative_soft_lightness_compensation=float(metadata["negative_soft_lightness_compensation"]),
        negative_soft_lightness_loss=float(metadata["negative_soft_lightness_loss"]),
        negative_soft_lightness_retention=float(metadata["negative_soft_lightness_retention"]),
        negative_soft_lightness_samples=int(metadata["negative_soft_lightness_samples"]),
        negative_soft_lightness_available=metadata["negative_soft_lightness_available"].lower() == "true",
        microdetail_diagnostics=CalibrationStageDiagnostics(
            **json.loads(metadata.get("microdetail_diagnostics", "{}"))
        ),
        negative_soft_lightness_diagnostics=CalibrationStageDiagnostics(
            **json.loads(metadata.get("negative_soft_lightness_diagnostics", "{}"))
        ),
        decoder_validation_frequencies=tuple(
            float(v) for v in json.loads(metadata.get("decoder_validation_frequencies", "[]"))
        ),
        decoder_validation_orientations=tuple(
            float(v) for v in json.loads(metadata.get("decoder_validation_orientations", "[]"))
        ),
        decoder_frequency_mtf=tuple(
            float(v) for v in json.loads(metadata.get("decoder_frequency_mtf", "[]"))
        ),
        decoder_texture_retention=tuple(
            float(v) for v in json.loads(metadata.get("decoder_texture_retention", "[]"))
        ),
        decoder_validation_confidence=float(metadata.get("decoder_validation_confidence", "0")),
        decoder_validation_diagnostics=CalibrationStageDiagnostics(
            **json.loads(metadata.get("decoder_validation_diagnostics", "{}"))
        ),
        tonal_compensation=tonal_profile,
        profile_schema=metadata["profile_schema"],
    )
    profile.validate(color_profile)
    return profile


def save_compensation_profile(profile, path: str | Path) -> None:
    """Persist all patch-size compensation subprofiles in one safetensors file."""
    import json
    from .contracts import LCSCompensationProfile

    if not isinstance(profile, LCSCompensationProfile):
        raise TypeError("Expected an LCSCompensationProfile.")
    profile.validate()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tensors = {}
    metadata = {
        "profile_schema": profile.profile_schema,
        "vae_fingerprint": profile.vae_fingerprint,
        "latent_channels": str(int(profile.latent_channels)),
        "sample_count": str(int(profile.sample_count)),
        "image_size": str(int(profile.image_size)),
        "patch_sizes": json.dumps(sorted(int(size) for size in profile.profiles)),
    }
    for patch_size, subprofile in profile.profiles.items():
        prefix = f"p{int(patch_size)}_"
        tensors[prefix + "basis"] = subprofile.basis.detach().to("cpu", torch.float32).contiguous().clone()
        tensors[prefix + "mean"] = subprofile.mean.detach().to("cpu", torch.float32).contiguous().clone()
        tensors[prefix + "anchor_lcs"] = subprofile.anchor_lcs.detach().to("cpu", torch.float32).contiguous().clone()
        tensors[prefix + "explained_variance"] = subprofile.explained_variance.detach().to("cpu", torch.float32).contiguous().clone()
        metadata[prefix + "chroma_reference_radius"] = repr(float(subprofile.chroma_reference_radius))
        metadata[prefix + "heldout_error"] = repr(float(subprofile.heldout_color_reconstruction_error))
        metadata[prefix + "calibration_method"] = subprofile.calibration_method
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    save_file(tensors, str(temporary_path), metadata=metadata)
    os.replace(temporary_path, path)


def load_compensation_profile(path: str | Path):
    """Load and validate a multi-geometry compensation profile bundle."""
    import json
    from .contracts import (
        COMPENSATION_PROFILE_SCHEMA,
        LCSCompensationProfile,
        LCSCompensationSubprofile,
    )

    with safe_open(str(Path(path)), framework="pt", device="cpu") as handle:
        metadata = handle.metadata() or {}
        if metadata.get("profile_schema") != COMPENSATION_PROFILE_SCHEMA:
            raise ValueError(
                f"Cached compensation schema {metadata.get('profile_schema')!r} is not supported; "
                f"expected {COMPENSATION_PROFILE_SCHEMA!r}."
            )
        tensors = {key: handle.get_tensor(key) for key in handle.keys()}

    required_patch_sizes = tuple(int(size) for size in json.loads(metadata.get("patch_sizes", "[]")))
    profiles = {}
    for patch_size in required_patch_sizes:
        prefix = f"p{patch_size}_"
        required = {prefix + key for key in ("basis", "mean", "anchor_lcs", "explained_variance")}
        if not required.issubset(tensors):
            raise ValueError(
                f"Cached compensation profile for {patch_size}x{patch_size} is missing tensors: "
                f"{sorted(required - set(tensors))}."
            )
        profiles[patch_size] = LCSCompensationSubprofile(
            basis=tensors[prefix + "basis"],
            mean=tensors[prefix + "mean"],
            anchor_lcs=tensors[prefix + "anchor_lcs"],
            explained_variance=tensors[prefix + "explained_variance"],
            chroma_reference_radius=float(metadata[prefix + "chroma_reference_radius"]),
            latent_channels=int(metadata["latent_channels"]),
            patch_size=patch_size,
            vae_fingerprint=metadata["vae_fingerprint"],
            sample_count=int(metadata["sample_count"]),
            image_size=int(metadata["image_size"]),
            heldout_color_reconstruction_error=float(metadata.get(prefix + "heldout_error", "0")),
            calibration_method=metadata.get(prefix + "calibration_method", "solid_color_pca_v1"),
        )
    profile = LCSCompensationProfile(
        profiles=profiles,
        vae_fingerprint=metadata["vae_fingerprint"],
        latent_channels=int(metadata["latent_channels"]),
        sample_count=int(metadata["sample_count"]),
        image_size=int(metadata["image_size"]),
        profile_schema=metadata["profile_schema"],
    )
    profile.validate()
    return profile
