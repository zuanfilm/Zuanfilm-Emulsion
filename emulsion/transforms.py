# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""VAE-calibrated latent transforms for photographic emulsion rendering."""
from __future__ import annotations

import math

import torch

from .contracts import LCSProfile
from .patches import (
    patchify_latents, unpatchify_latents,
    patchify_latents_spatial, unpatchify_latents_spatial,
    spatial_window_weights,
)
from .emulsions import FilmStockPreset
from .controls import EXPOSURE_LIMIT, MAX_FILM_STRENGTH


EXPOSURE_EXTREME_START = 0.60
EXPOSURE_EXTREME_END = 1.00
EXPOSURE_SHADOW_TOE = 0.20
EXPOSURE_HIGHLIGHT_KNEE = 0.78


def _smoothstep(edge0: float, edge1: float, value: float) -> float:
    if edge1 <= edge0:
        raise ValueError("Smoothstep edges must be increasing.")
    amount = min(max((float(value) - edge0) / (edge1 - edge0), 0.0), 1.0)
    return amount * amount * (3.0 - 2.0 * amount)


def apply_exposure_extreme_tone_protection(
    lightness: torch.Tensor, exposure_adjustment: float
) -> torch.Tensor:
    """Apply a soft toe/shoulder only to the outer 60--100% Exposure range.

    The existing additive Exposure response is untouched through UI +/-60
    (internal +/-0.18 for the current 0.30 range). Beyond that point, a
    progressively activated toe lifts the deepest negative-exposure shadows
    and a shoulder compresses positive-exposure highlights. The mapping is
    C1-continuous at its toe/knee and leaves midtones unchanged.
    """
    exposure = float(exposure_adjustment)
    if not math.isfinite(exposure):
        raise ValueError("Exposure adjustment must be finite.")
    magnitude = abs(exposure) / max(float(EXPOSURE_LIMIT), 1e-12)
    activation = _smoothstep(EXPOSURE_EXTREME_START, EXPOSURE_EXTREME_END, magnitude)
    if activation <= 0.0:
        return lightness

    values = lightness.to(torch.float32)
    if exposure < 0.0:
        toe = float(EXPOSURE_SHADOW_TOE)
        # Exponential toe has value and unit slope at the knee, while lifting
        # values below it without imposing a hard black floor.
        shaped = torch.where(
            values < toe,
            toe * torch.exp(((values - toe) / toe).clamp(min=-30.0, max=0.0)),
            values,
        )
    else:
        knee = float(EXPOSURE_HIGHLIGHT_KNEE)
        shoulder_scale = 1.0 - knee
        shaped = torch.where(
            values > knee,
            1.0 - shoulder_scale * torch.exp(
                (-(values - knee) / shoulder_scale).clamp(min=-30.0, max=0.0)
            ),
            values,
        )
    protected = values + activation * (shaped - values)
    return protected.to(dtype=lightness.dtype)


def reconstruction_error(latents: torch.Tensor, profile: LCSProfile) -> tuple[float, float]:
    """Return max and RMS error for the projection/residual identity round-trip."""
    patches, layout = patchify_latents(latents, profile.patch_size)
    work = patches.to(torch.float32)
    tensors = profile.tensors(device=work.device, dtype=torch.float32)
    coords = (work - tensors["mean"]) @ tensors["basis"]
    projected_plus_residual = coords @ tensors["basis"].T + tensors["mean"]
    residual = work - projected_plus_residual
    rebuilt = coords @ tensors["basis"].T + tensors["mean"] + residual
    diff = (rebuilt - work).abs()
    return float(diff.max().item()), float(diff.square().mean().sqrt().item())

def _warm_cool_axis(anchor_lcs: torch.Tensor) -> torch.Tensor:
    """Derive a calibrated warm-minus-cool direction from RGB anchor colors.

    Anchor ordering is [Red, Blue, Green, Magenta, Cyan, Yellow, Black, White].
    The result is scaled so temperature=1 corresponds to the mean chromatic
    anchor radius, matching the reference LCS tonal-control convention.
    """
    black, white = anchor_lcs[6], anchor_lcs[7]
    axis = white - black
    axis_sq = axis.square().sum()
    if float(axis_sq.item()) <= 1e-12:
        raise ValueError("LCS black/white anchors do not define a usable lightness axis.")
    chromas = []
    for index in range(6):
        point = anchor_lcs[index]
        lightness = ((point - black) * axis).sum() / axis_sq
        chromas.append(point - (black + lightness * axis))
    warm_center = (chromas[0] + chromas[5]) * 0.5  # red + yellow
    cool_center = (chromas[1] + chromas[4]) * 0.5  # blue + cyan
    direction = warm_center - cool_center
    norm = direction.norm()
    if float(norm.item()) <= 1e-10:
        raise ValueError("LCS chromatic anchors do not define a usable warm/cool direction.")
    mean_radius = torch.stack([chroma.norm() for chroma in chromas]).mean()
    return direction / norm * mean_radius


def _green_magenta_axis(anchor_lcs: torch.Tensor) -> torch.Tensor:
    """Derive a calibrated green-to-magenta direction independent of temperature.

    The positive direction is magenta. Both endpoints are first projected off
    the black-to-white lightness axis. The candidate tint vector is then
    Gram-Schmidt orthogonalized against the calibrated warm/cool axis to
    minimize cross-coupling between the two manual controls. Its magnitude is
    normalized to the mean chromatic-anchor radius, matching temperature.
    """
    black, white = anchor_lcs[6], anchor_lcs[7]
    lightness_axis = white - black
    lightness_sq = lightness_axis.square().sum()
    if float(lightness_sq.item()) <= 1e-12:
        raise ValueError("LCS black/white anchors do not define a usable lightness axis.")

    chromas = []
    for index in range(6):
        point = anchor_lcs[index]
        lightness = ((point - black) * lightness_axis).sum() / lightness_sq
        chromas.append(point - (black + lightness * lightness_axis))

    green = chromas[2]
    magenta = chromas[3]
    candidate = magenta - green
    warm_axis = _warm_cool_axis(anchor_lcs)
    warm_unit = warm_axis / warm_axis.norm().clamp_min(1e-12)
    direction = candidate - torch.dot(candidate, warm_unit) * warm_unit
    norm = direction.norm()
    if float(norm.item()) <= 1e-10:
        raise ValueError("LCS chromatic anchors do not define an independent green/magenta direction.")
    mean_radius = torch.stack([chroma.norm() for chroma in chromas]).mean()
    return direction / norm * mean_radius


def _apply_ai_source_compensation_to_coordinates(
    coordinates: torch.Tensor, anchor_lcs: torch.Tensor, compensation_strength: float = 1.0
) -> torch.Tensor:
    """Apply a strength-scaled AI-source correction in calibrated LCS coordinates.

    ``compensation_strength`` is a blend from the untouched source coordinates
    (0.0) to the current full compensation response (1.0). It scales the
    correction delta, not the individual parameters, so zero is an exact no-op
    and 1.0 preserves the previous behavior.
    """
    compensation_strength = float(compensation_strength)
    if not torch.isfinite(torch.tensor(compensation_strength)).item() or not 0.0 <= compensation_strength <= 1.0:
        raise ValueError("Anti-AI strength must be finite and within [0, 1].")
    if compensation_strength == 0.0:
        return coordinates
    black, white = anchor_lcs[6], anchor_lcs[7]
    axis = white - black
    axis_sq = axis.square().sum().clamp_min(1e-12)
    source_lightness = ((coordinates - black) * axis).sum(dim=-1) / axis_sq
    source_neutral = black + source_lightness.unsqueeze(-1) * axis
    source_chroma = coordinates - source_neutral

    source_pivot = source_lightness.mean(dim=-1, keepdim=True)
    source_lightness = source_pivot + 0.97 * (source_lightness - source_pivot)
    midtone_weight = torch.exp(-0.5 * ((source_lightness - 0.5) / 0.30).square())
    source_lightness = source_lightness + (0.5 - source_lightness) * (0.055 * midtone_weight)
    source_chroma = source_chroma * 0.90
    source_neutral = black + source_lightness.unsqueeze(-1) * axis
    full_compensation = source_neutral + source_chroma
    if compensation_strength == 1.0:
        return full_compensation
    return coordinates + compensation_strength * (full_compensation - coordinates)


def _apply_ai_source_compensation_legacy(
    latents: torch.Tensor, profile: LCSProfile, compensation_strength: float
) -> torch.Tensor:
    """Apply the canonical non-overlapping 2x2 Anti-AI path as a separate stage.

    This preserves the established legacy geometry and its exact patch contract.
    Only the calibrated LCS correction is reconstructed; the orthogonal residual
    is never averaged. Film-emulsion grading can then use its own overlapping
    windows independently of the Anti-AI geometry selector.
    """
    compensation_strength = float(compensation_strength)
    if not torch.isfinite(torch.tensor(compensation_strength)).item() or not 0.0 <= compensation_strength <= 1.0:
        raise ValueError("Anti-AI strength must be finite and within [0, 1].")
    if compensation_strength == 0.0:
        return latents
    patches, layout = patchify_latents(latents, profile.patch_size)
    original_dtype = patches.dtype
    work = patches.to(torch.float32)
    tensors = profile.tensors(device=work.device, dtype=torch.float32)
    basis, mean, anchors = tensors["basis"], tensors["mean"], tensors["anchor_lcs"]
    coordinates = (work - mean) @ basis
    compensated = _apply_ai_source_compensation_to_coordinates(
        coordinates, anchors, compensation_strength=compensation_strength
    )
    correction_patches = ((compensated - coordinates) @ basis.T).to(original_dtype)
    correction = unpatchify_latents(correction_patches, layout, profile.patch_size)
    return latents + correction

def apply_ai_source_compensation_spatial(
    latents: torch.Tensor,
    compensation_profile,
    patch_size: int,
    stride: int,
    compensation_strength: float = 1.0,
) -> torch.Tensor:
    """Apply source correction through any calibrated spatial patch geometry.

    Only the correction delta inside the three-dimensional color subspace is
    overlap-added. The original orthogonal residual is never reconstructed or
    averaged. A patch-size-specific compensation basis is required because
    each patch dimension has a different flattened feature width.
    """
    compensation_strength = float(compensation_strength)
    if not torch.isfinite(torch.tensor(compensation_strength)).item() or not 0.0 <= compensation_strength <= 1.0:
        raise ValueError("Anti-AI strength must be finite and within [0, 1].")
    if compensation_strength == 0.0:
        return latents
    patch_size, stride = int(patch_size), int(stride)
    if patch_size not in (1, 2, 3, 4) or stride < 1 or stride > patch_size:
        raise ValueError("antiAI_space must satisfy patch size 1–4 and 1 <= stride <= patch size.")
    validator = getattr(compensation_profile, "validate", None)
    if callable(validator):
        validator()
    if int(getattr(compensation_profile, "patch_size", -1)) != patch_size:
        raise ValueError(
            f"antiAI_space requires a {patch_size}x{patch_size} compensation basis; "
            f"the supplied profile is {getattr(compensation_profile, 'patch_size', 'unknown')}x"
            f"{getattr(compensation_profile, 'patch_size', 'unknown')}. Re-run Zuanfilm Emulsion with Cache Mode set to recalibrate."
        )

    patches, layout = patchify_latents_spatial(latents, patch_size=patch_size, stride=stride)
    if patches.shape[-1] != compensation_profile.basis.shape[0]:
        raise ValueError(
            f"Spatial window width {patches.shape[-1]} does not match calibrated compensation basis width "
            f"{compensation_profile.basis.shape[0]}; reconnect the matching LCS Compensation Profile."
        )

    original_dtype = patches.dtype
    work = patches.to(torch.float32)
    tensors = compensation_profile.tensors(device=work.device, dtype=torch.float32)
    basis, mean, anchors = tensors["basis"], tensors["mean"], tensors["anchor_lcs"]
    coordinates = (work - mean) @ basis
    compensated_coordinates = _apply_ai_source_compensation_to_coordinates(
        coordinates, anchors, compensation_strength=compensation_strength
    )
    correction_patches = ((compensated_coordinates - coordinates) @ basis.T).to(original_dtype)
    correction_field = unpatchify_latents_spatial(correction_patches, layout)
    return latents + correction_field


def apply_ai_source_compensation_overlapping(
    latents: torch.Tensor, profile: LCSProfile, compensation_strength: float = 1.0
) -> torch.Tensor:
    """Backward-compatible wrapper for the former overlapping 2x2 candidate."""
    return apply_ai_source_compensation_spatial(
        latents, profile, patch_size=2, stride=1, compensation_strength=compensation_strength
    )


def apply_film_emulsion_to_latents(
    latents: torch.Tensor,
    profile: LCSProfile,
    preset: FilmStockPreset,
    strength: float = 1.0,
    contrast_adjustment: float = 1.0,
    exposure_adjustment: float = 0.0,
    saturation_adjustment: float = 1.0,
    temperature_adjustment: float = 0.0,
    tint_adjustment: float = 0.0,
    ai_source_compensation_geometry: str = "nonoverlap_2x2",
    ai_source_compensation_strength: float = 1.0,
    ai_source_compensation: bool = False,
    brightness_adjustment: float | None = None,
    film_transform_stride: int = 1,
) -> torch.Tensor:
    """Apply optional AI-source compensation, a film response, and user refinements.

    The emulsion preset defines the stock character.  The five manual
    refinements are applied around/after that response and never replace its toe,
    shoulder or tonal chroma behavior:
      - contrast_adjustment: scales mapped lightness around the mean of the still-image windows;
      - exposure_adjustment: adds a normalized LCS exposure/lightness offset;
      - saturation_adjustment: multiplies the preset's tonal chroma gain;
      - temperature_adjustment / tint_adjustment: add global offsets along
        the profile-derived warm/cool and orthogonal green/magenta directions.

    Each local film transform modifies only the calibrated 3D LCS subspace.
    The runtime reconstructs the correction field with normalized overlap-add
    and adds it to the untouched source latent, rather than averaging full
    reconstructed patches or orthogonal residuals.
    """
    if not isinstance(latents, torch.Tensor) or latents.ndim not in (3, 4):
        shape = tuple(latents.shape) if isinstance(latents, torch.Tensor) else type(latents).__name__
        raise ValueError(
            "The public Zuanfilm Emulsion transform accepts still-image CHW/BCHW latents only; "
            f"got {shape}. Multi-frame/video latent sequences are not supported."
        )
    profile.validate()
    preset.validate()
    from .geometry import resolve_compensation_geometry
    geometry = resolve_compensation_geometry(ai_source_compensation_geometry)
    ai_source_compensation_strength = float(ai_source_compensation_strength)
    if (
        not torch.isfinite(torch.tensor(ai_source_compensation_strength)).item()
        or not 0.0 <= ai_source_compensation_strength <= 1.0
    ):
        raise ValueError("Anti-AI strength must be finite and within [0, 1].")
    # Internal runtime gate only; Zuanfilm Emulsion derives this from Anti-AI > 0.
    # There is no corresponding user-facing checkbox.
    compensation_active = bool(ai_source_compensation) and ai_source_compensation_strength > 0.0
    strength = float(strength)
    contrast_adjustment = float(contrast_adjustment)
    if brightness_adjustment is not None and abs(float(exposure_adjustment)) <= 1e-12:
        # Compatibility alias for callers created before the Exposure rename.
        exposure_adjustment = brightness_adjustment
    exposure_adjustment = float(exposure_adjustment)
    saturation_adjustment = float(saturation_adjustment)
    temperature_adjustment = float(temperature_adjustment)
    tint_adjustment = float(tint_adjustment)
    def _finite(value: float) -> bool:
        return bool(torch.isfinite(torch.tensor(value)).item())

    if not _finite(strength) or not 0.0 <= strength <= 4.0:
        raise ValueError("Film preset strength must be finite and within [0, 4] for API compatibility.")
    # The shared global maximum now applies to every photographic and Atlas
    # descriptor. Lower authored profile ceilings remain effective. Accepting
    # legacy direct API requests through 4x avoids breaking integrations while
    # ensuring they can never exceed the global 2x runtime bound.
    strength = min(strength, float(preset.max_strength), MAX_FILM_STRENGTH)
    if not _finite(contrast_adjustment) or not 0.0 <= contrast_adjustment <= 3.0:
        raise ValueError("Film contrast adjustment must be finite and within [0, 3].")
    if not _finite(exposure_adjustment) or not -1.0 <= exposure_adjustment <= 1.0:
        raise ValueError("Film exposure adjustment must be finite and within [-1, 1].")
    if not _finite(saturation_adjustment) or not 0.0 <= saturation_adjustment <= 3.0:
        raise ValueError("Film saturation adjustment must be finite and within [0, 3].")
    if not _finite(temperature_adjustment) or not -1.0 <= temperature_adjustment <= 1.0:
        raise ValueError("Film temperature adjustment must be finite and within [-1, 1].")
    if not _finite(tint_adjustment) or not -1.0 <= tint_adjustment <= 1.0:
        raise ValueError("Film tint adjustment must be finite and within [-1, 1].")
    if strength == 0.0:
        return latents

    # Anti-AI retains its selected geometry and calibrated implementation.
    # The film-emulsion correction below now uses independent overlapping 2x2
    # windows so its local reconstruction does not inherit the Anti-AI tiling.
    if compensation_active:
        if geometry.legacy_embedded_path:
            latents = _apply_ai_source_compensation_legacy(
                latents, profile, ai_source_compensation_strength
            )
        else:
            bundle = profile.compensation_profile
            if bundle is not None:
                bundle.validate(
                    expected_fingerprint=profile.vae_fingerprint,
                    expected_channels=profile.latent_channels,
                )
                spatial_profile = bundle.for_patch_size(geometry.patch_size)
            elif geometry.patch_size == 2:
                # Compatibility for early standalone LCS_PROFILE objects and 2x2
                # spatial tests. Non-2x2 geometries require a composite profile.
                spatial_profile = profile
            else:
                raise TypeError(
                    "The connected LCS_PROFILE does not contain geometry-specific compensation calibration. "
                    "Run Zuanfilm Emulsion with Cache Mode set to recalibrate to rebuild "
                    f"{geometry.label}."
                )
            latents = apply_ai_source_compensation_spatial(
                latents,
                spatial_profile,
                patch_size=geometry.patch_size,
                stride=geometry.stride,
                compensation_strength=ai_source_compensation_strength,
            )
        compensation_active = False

    params = preset.parameters
    temperature = float(params["temperature"]) + temperature_adjustment
    tint = float(preset.global_tint) + tint_adjustment
    manual_neutral = (
        abs(contrast_adjustment - 1.0) <= 1e-8
        and abs(exposure_adjustment) <= 1e-8
        and abs(saturation_adjustment - 1.0) <= 1e-8
        and abs(temperature_adjustment) <= 1e-8
        and abs(tint_adjustment) <= 1e-8
    )
    hue_neutral = (
        preset.hue_response is None
        or not preset.hue_response.enabled
        or preset.hue_response.is_identity
    )
    preset_neutral = (
        abs(temperature) <= 1e-8
        and abs(tint) <= 1e-8
        and preset.tone_response.is_identity
        and preset.saturation_response.is_identity
        and hue_neutral
    )
    if manual_neutral and preset_neutral and not compensation_active:
        return latents

    film_transform_stride = int(film_transform_stride)
    if film_transform_stride not in (1, profile.patch_size):
        raise ValueError(
            f"Film transform stride must be 1 or the canonical patch size {profile.patch_size}."
        )
    if film_transform_stride == profile.patch_size:
        # Test/diagnostic compatibility route reproducing the historical tiling.
        patches, layout = patchify_latents(latents, profile.patch_size)
        window_weights = None
    else:
        patches, layout = patchify_latents_spatial(
            latents, patch_size=profile.patch_size, stride=film_transform_stride
        )
        window_weights = spatial_window_weights(
            layout, device=patches.device, dtype=torch.float32
        )
    if patches.shape[-1] != profile.basis.shape[0]:
        raise ValueError(
            f"Latent patch width {patches.shape[-1]} does not match profile width "
            f"{profile.basis.shape[0]}; calibrate with the VAE used by this workflow."
        )

    original_dtype = patches.dtype
    work = patches.to(torch.float32)
    tensors = profile.tensors(device=work.device, dtype=torch.float32)
    basis, mean, anchors = tensors["basis"], tensors["mean"], tensors["anchor_lcs"]
    coordinates = (work - mean) @ basis

    black, white = anchors[6], anchors[7]
    axis = white - black
    axis_sq = axis.square().sum().clamp_min(1e-12)
    source_lightness = ((coordinates - black) * axis).sum(dim=-1) / axis_sq
    source_neutral = black + source_lightness.unsqueeze(-1) * axis
    source_chroma = coordinates - source_neutral

    # Anti-AI source compensation is a separate, geometry-specific stage above.
    # Film grading now operates on overlapping canonical 2x2 windows and blends
    # only its LCS correction field, never the orthogonal latent residual.

    # First apply the stock-specific toe / midtone / shoulder response.
    film_lightness = preset.tone_response.evaluate(source_lightness)

    # Manual controls refine the selected stock rather than replacing it.
    # Contrast pivots around the mean *after* the stock curve, which keeps
    # the preset's tonal signature while offering a predictable global trim.
    if window_weights is None:
        pivot = film_lightness.mean(dim=-1, keepdim=True)
    else:
        weights = window_weights.to(device=film_lightness.device, dtype=film_lightness.dtype)
        pivot = (film_lightness * weights).sum(dim=-1, keepdim=True) / weights.sum(
            dim=-1, keepdim=True
        ).clamp_min(1e-12)
    adjusted_lightness = (
        pivot
        + (film_lightness - pivot) * contrast_adjustment
        + exposure_adjustment
    )
    adjusted_lightness = apply_exposure_extreme_tone_protection(
        adjusted_lightness, exposure_adjustment
    )
    final_lightness = source_lightness + strength * (adjusted_lightness - source_lightness)

    # Evaluate the stock's tonal chroma response at the actual blended output
    # lightness, then multiply by the user's global saturation. This keeps the
    # saturation response coherent when preset strength is below 1 and lets
    # exposure/contrast adjustments move a patch into another tonal region.
    regional_chroma_gain = preset.saturation_response.evaluate(final_lightness)
    combined_chroma_gain = saturation_adjustment * regional_chroma_gain
    effective_chroma_gain = (1.0 + strength * (combined_chroma_gain - 1.0)).clamp_min(0.0)

    chroma = source_chroma
    hue_response = preset.hue_response
    hue_response_active = hue_response is not None and hue_response.enabled
    has_local_temperature = bool(
        hue_response_active
        and any(abs(value) > 1e-8 for row in hue_response.temperature_bias for value in row)
    )
    has_local_tint = bool(
        hue_response_active
        and any(abs(value) > 1e-8 for row in hue_response.tint_bias for value in row)
    )
    if abs(temperature) > 1e-8 or has_local_temperature:
        warm_axis = _warm_cool_axis(anchors).to(device=work.device, dtype=work.dtype)
    else:
        warm_axis = None
    if abs(tint) > 1e-8 or has_local_tint:
        tint_axis = _green_magenta_axis(anchors).to(device=work.device, dtype=work.dtype)
    else:
        tint_axis = None
    # Hue rotation acts on source chroma. Stock temperature is added afterward
    # so a selective hue shift does not rotate the global warm/cool displacement.
    if hue_response_active:
        geometry = profile.hue_geometry()
        if not geometry.valid:
            diag = geometry.diagnostics
            raise ValueError(
                "This VAE's chromatic anchors do not form a reliable circular hue order; "
                "the selected hue-aware film preset was not applied. "
                f"Anchor gaps: min={diag['minimum_anchor_gap_degrees']:.1f}°, "
                f"max={diag['maximum_anchor_gap_degrees']:.1f}°. "
                "Recalibrate/inspect the LCS color profile before using hue-aware presets."
            )
        source_radius = source_chroma.norm(dim=-1)
        normalized_radius = source_radius / max(float(profile.chroma_reference_radius), 1e-8)
        source_hue = geometry.hue_from_chroma(source_chroma)
        hue_values = hue_response.evaluate(source_lightness, source_hue)
        neutral_weight = hue_response.neutral_weight(normalized_radius)
        skin_mask = hue_response.skin_mask(source_hue)
        skin_positive_weight = 1.0 - hue_response.skin_protection_strength * skin_mask
        effect_weight = neutral_weight * skin_positive_weight

        # Skin protection also attenuates the preset's positive base chroma
        # boost. Negative chroma deltas (intentional selective desaturation)
        # remain active, so a stock can protect skin without blocking a
        # deliberate reduction of excessive red/orange chroma.
        base_chroma_delta = effective_chroma_gain - 1.0
        base_chroma_delta = torch.where(
            base_chroma_delta > 0.0,
            base_chroma_delta * skin_positive_weight,
            base_chroma_delta,
        )
        effective_chroma_gain = 1.0 + base_chroma_delta

        # Additional hue-selective tone shaping is deliberately small and is
        # blended by the stock strength like the existing film response.
        final_lightness = final_lightness + strength * hue_values["tone_offset"] * effect_weight

        # Hue displacement is expressed in normalized semantic hue turns.
        # Convert through the measured anchor geometry so non-uniform anchor
        # spacing is respected in the physical LCS chroma plane.
        hue_delta = hue_values["hue_shift"] * effect_weight
        source_angle = geometry.angle_from_hue(source_hue)
        target_angle = geometry.angle_from_hue(source_hue + strength * hue_delta)
        angle_delta = target_angle - source_angle
        c1 = (chroma * geometry.e1.to(device=work.device, dtype=work.dtype)).sum(dim=-1)
        c2 = (chroma * geometry.e2.to(device=work.device, dtype=work.dtype)).sum(dim=-1)
        cos_delta, sin_delta = torch.cos(angle_delta), torch.sin(angle_delta)
        rotated_c1 = c1 * cos_delta - c2 * sin_delta
        rotated_c2 = c1 * sin_delta + c2 * cos_delta
        e1 = geometry.e1.to(device=work.device, dtype=work.dtype)
        e2 = geometry.e2.to(device=work.device, dtype=work.dtype)
        chroma = rotated_c1.unsqueeze(-1) * e1 + rotated_c2.unsqueeze(-1) * e2

    # Retain the chroma field before global/selective temperature and tint
    # displacements so the research Analyzer can separate their contribution
    # from the source-chroma path without altering the transform.
    chroma_before_temperature_tint = chroma
    if abs(temperature) > 1e-8:
        chroma = chroma + (strength * temperature) * warm_axis
    if abs(tint) > 1e-8:
        chroma = chroma + (strength * tint) * tint_axis

    if hue_response_active:
        # Selective warm/cool and green/magenta displacement may vary by hue
        # and lightness. The same neutrality/skin policy governs both axes.
        if warm_axis is not None:
            chroma = chroma + (strength * hue_values["temperature_bias"] * effect_weight).unsqueeze(-1) * warm_axis
        if tint_axis is not None:
            chroma = chroma + (strength * hue_values["tint_bias"] * effect_weight).unsqueeze(-1) * tint_axis
        # Skin protection attenuates positive selective chroma boosts but
        # deliberately leaves negative chroma deltas available for skin-safe
        # desaturation. Neutral protection still applies in both directions.
        selective_chroma_delta = hue_values["chroma_gain"] - 1.0
        selective_chroma_delta = torch.where(
            selective_chroma_delta > 0.0,
            selective_chroma_delta * skin_positive_weight,
            selective_chroma_delta,
        )
        hue_gain = 1.0 + neutral_weight * selective_chroma_delta
        effective_chroma_gain = effective_chroma_gain * (1.0 + strength * (hue_gain - 1.0))

    chroma_before_gain = chroma
    temperature_tint_displacement = chroma_before_gain - chroma_before_temperature_tint
    chroma = chroma_before_gain * effective_chroma_gain.unsqueeze(-1)

    target_coordinates = black + final_lightness.unsqueeze(-1) * axis + chroma
    # Reconstruct only the calibrated LCS correction. Normalized overlap-add
    # blends neighboring 2x2 window responses and leaves the original orthogonal
    # residual in the source latent untouched. Accumulate overlapping deltas in
    # float32 before casting once to the input latent dtype.
    correction_patches = (target_coordinates - coordinates) @ basis.T
    if window_weights is None:
        correction_patches = correction_patches.to(original_dtype)
        correction = unpatchify_latents(correction_patches, layout, profile.patch_size)
    else:
        correction = unpatchify_latents_spatial(correction_patches, layout)
    return latents + correction.to(dtype=latents.dtype)
