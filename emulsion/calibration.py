# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Per-VAE 3D color-subspace calibration using deterministic RGB stimuli."""
from __future__ import annotations

import colorsys
import hashlib
import inspect
import json
import logging
import math
import time
from typing import Iterable

import torch

from .contracts import LCSCompensationProfile, LCSCompensationSubprofile, LCSProfile, PATCH_SIZE
from .patches import patchify_latents
from .vae_bridge import encode_images, pool_latent_windows
from .hue import hue_calibration_diagnostics
from .console_rain import emit_calibration_rain, deduplicate_dynamic_vram_during_calibration
from .calibration_protocols import (
    LEGACY_CALIBRATION_METHOD, LEGACY_HSV_PROTOCOL, OKLCH_V2_CALIBRATION_METHOD,
    OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD, OKLCH_V2_SEMANTIC_HUE_PROTOCOL,
    OKLCH_V2_HOLDOUT_COUNT, OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED, OKLCH_V2_PROTOCOL,
    OKLCH_V2_STIMULUS_SEED, OKLCH_V2_TRAINING_COUNT, OKLCH_V2_VAE_SAMPLING_SEED,
    calibration_policy_for_fingerprint,
)

log = logging.getLogger("Zuanfilm.Emulsion")

# Anchor order is kept fixed for profile readers and diagnostic tools.
ANCHOR_COLORS = (
    (1.0, 0.0, 0.0),  # red
    (0.0, 0.0, 1.0),  # blue
    (0.0, 1.0, 0.0),  # green
    (1.0, 0.0, 1.0),  # magenta
    (0.0, 1.0, 1.0),  # cyan
    (1.0, 1.0, 0.0),  # yellow
    (0.0, 0.0, 0.0),  # black
    (1.0, 1.0, 1.0),  # white
)


def _evenly_spaced_sample_indices(numel: int, sample_count: int, device) -> torch.Tensor:
    """Return exact, in-range integer indices for a deterministic tensor sample.

    Do not use ``torch.linspace(...).long()`` here: its default floating-point
    dtype can no longer represent every integer above 2**24. For some large
    tensors the rounded endpoint becomes ``numel`` rather than ``numel - 1``,
    which makes ``index_select`` fail with ``IndexError`` during VAE loading.
    Integer arithmetic keeps every index exact and bounded.
    """
    numel = int(numel)
    sample_count = int(sample_count)
    if numel < 1:
        raise ValueError("Cannot sample indices from an empty tensor.")
    if sample_count < 1:
        raise ValueError("sample_count must be at least 1.")

    count = min(numel, sample_count)
    if count == numel:
        return torch.arange(numel, device=device, dtype=torch.int64)
    if count == 1:
        return torch.zeros((1,), device=device, dtype=torch.int64)

    positions = torch.arange(count, device=device, dtype=torch.int64)
    indices = (positions * (numel - 1)) // (count - 1)
    # Defensive bound in case this helper is later changed or ported.
    return indices.clamp_(min=0, max=numel - 1)


def vae_fingerprint(vae) -> str:
    """Create a stable, bounded-cost fingerprint from the VAE state dict.

    It hashes tensor names, shapes, dtypes and evenly distributed samples from
    every state-dict tensor. It does not move entire large tensors to CPU.
    Sample indices are generated with exact integer arithmetic so large VAE
    tensors cannot trigger floating-point endpoint overflow.
    """
    if not hasattr(vae, "get_sd"):
        raise TypeError("The connected VAE does not expose get_sd(); cannot fingerprint it safely.")
    state = vae.get_sd()
    if not isinstance(state, dict) or not state:
        raise ValueError("VAE get_sd() returned an empty or unsupported state dictionary.")

    digest = hashlib.sha256()
    tensor_count = 0
    for key in sorted(state):
        value = state[key]
        if not isinstance(value, torch.Tensor):
            continue
        tensor_count += 1
        digest.update(str(key).encode("utf-8"))
        digest.update(str(tuple(value.shape)).encode("ascii"))
        digest.update(str(value.dtype).encode("ascii"))
        flat = value.detach().reshape(-1)
        if flat.numel() == 0:
            continue
        sample_count = min(512, flat.numel())
        idx = _evenly_spaced_sample_indices(flat.numel(), sample_count, flat.device)
        sample = flat.index_select(0, idx).to(device="cpu", dtype=torch.float32).contiguous()
        digest.update(sample.numpy().tobytes())
    if tensor_count == 0:
        raise ValueError("VAE state dictionary contains no tensors to fingerprint.")
    return digest.hexdigest()[:16]


def resolve_profile_vae_fingerprint(vae, profile: LCSProfile) -> str:
    """Resolve/check VAE identity for a profile without false dynamic-load mismatches.

    When the exact same runtime VAE object was used by the calibration node,
    reuse the fingerprint that was computed before calibration. ComfyUI may
    dynamically cast/offload quantized VAE state between node executions, so
    re-hashing that live state can produce a different digest for the same
    loaded VAE object. For a different VAE object, compute a fresh fingerprint
    and require an exact match; this preserves cross-VAE safety.
    """
    if profile.is_bound_to_runtime_vae(vae):
        log.info(
            "[Zuanfilm.Emulsion] Reusing runtime-bound VAE fingerprint %s; "
            "the exact VAE object used by color calibration is connected.",
            profile.vae_fingerprint,
        )
        return profile.vae_fingerprint

    actual = vae_fingerprint(vae)
    if actual != profile.vae_fingerprint:
        raise ValueError(
            "Connected VAE does not match the LCS color profile. "
            f"Profile fingerprint={profile.vae_fingerprint}; "
            f"connected VAE fingerprint={actual}. "
            "Connect the same VAELoader output used for Zuanfilm VAE Calibration, "
            "or recalibrate the color profile for this VAE."
        )
    return actual


def _calibration_colors(sample_count: int) -> list[tuple[float, float, float]]:
    if sample_count < 32:
        raise ValueError("Use at least 32 calibration colors for a stable 3D subspace.")
    colors: list[tuple[float, float, float]] = []
    golden = 0.6180339887498949
    for i in range(sample_count):
        hue = (i * golden) % 1.0
        saturation = 0.12 + 0.88 * ((i * 0.7548776662466927) % 1.0)
        value = 0.035 + 0.965 * ((i * 0.5698402909980532) % 1.0)
        colors.append(colorsys.hsv_to_rgb(hue, saturation, value))
    # Add a neutral ramp to give the achromatic direction explicit support.
    neutral_count = min(16, max(8, sample_count // 16))
    colors.extend((v, v, v) for v in torch.linspace(0.0, 1.0, neutral_count).tolist())
    # Add the six chromatic and two achromatic anchors used by the geometry.
    colors.extend(ANCHOR_COLORS)
    return colors


def _heldout_colors(sample_count: int) -> list[tuple[float, float, float]]:
    """Deterministic HSV points disjoint from the training sequence."""
    count = max(16, min(64, int(sample_count) // 4))
    colors = []
    for i in range(count):
        hue = ((i + 0.371) * 0.4142135623730951) % 1.0
        saturation = 0.08 + 0.92 * (((i + 0.219) * 0.7320508075688772) % 1.0)
        value = 0.025 + 0.975 * (((i + 0.613) * 0.6180339887498949) % 1.0)
        colors.append(colorsys.hsv_to_rgb(hue, saturation, value))
    return colors


def _color_images(colors: Iterable[tuple[float, float, float]], image_size: int) -> torch.Tensor:
    color_list = list(colors)
    pixels = torch.empty((len(color_list), image_size, image_size, 3), dtype=torch.float32, device="cpu")
    for i, color in enumerate(color_list):
        pixels[i].fill_(0.0)
        pixels[i, :, :, 0] = float(color[0])
        pixels[i, :, :, 1] = float(color[1])
        pixels[i, :, :, 2] = float(color[2])
    return pixels


def _encode_color_batch(vae, colors: Iterable[tuple[float, float, float]], image_size: int) -> torch.Tensor:
    """Encode color stimuli through the shared VAE bridge and pool 2x2 features."""
    color_list = list(colors)
    pixels = _color_images(color_list, image_size)
    latent = encode_images(vae, pixels, fallback=True, operation="vae_color_calibration")
    means = pool_latent_windows(latent, PATCH_SIZE)
    if means.shape[0] != len(color_list):
        raise ValueError(
            f"VAE changed calibration sample count: expected {len(color_list)}, got {means.shape[0]}."
        )
    return means


def _encode_with_fallback(vae, colors, image_size: int, batch_size: int) -> torch.Tensor:
    """Encode bounded chunks; batch fallback is owned by the shared bridge."""
    vectors: list[torch.Tensor] = []
    for start in range(0, len(colors), batch_size):
        chunk = colors[start : start + batch_size]
        vectors.append(_encode_color_batch(vae, chunk, image_size))
    return torch.cat(vectors, dim=0)


def calibrate_vae(
    vae,
    sample_count: int = 192,
    image_size: int = 256,
    batch_size: int = 4,
    fingerprint: str | None = None,
) -> LCSProfile:
    """Calibrate a three-dimensional color subspace for the connected VAE.

    The latent channel count is discovered from the VAE output; the resulting
    patch dimension is `channels * 2 * 2` rather than a FLUX-specific constant.
    """
    if image_size < 32 or image_size % 32 != 0:
        raise ValueError("Calibration image_size must be >=32 and divisible by 32.")
    if batch_size < 1:
        raise ValueError("Calibration batch_size must be at least 1.")

    colors = _calibration_colors(sample_count)
    fingerprint = fingerprint or vae_fingerprint(vae)
    log.info(
        "[Zuanfilm.Emulsion] Calibrating VAE %s with %d color stimuli at %dx%d.",
        fingerprint, len(colors), image_size, image_size,
    )
    vectors = _encode_with_fallback(vae, colors, image_size, batch_size)
    if vectors.shape[0] != len(colors):
        raise RuntimeError(f"Calibration generated {vectors.shape[0]} vectors for {len(colors)} color stimuli.")

    mean = vectors.mean(dim=0)
    centered = vectors - mean
    # SVD in float64 makes the small calibration matrix more stable without
    # moving any full-resolution latent feature maps to float64.
    _, singular_values, vh = torch.linalg.svd(centered.to(torch.float64), full_matrices=False)
    if vh.shape[0] < 3:
        raise RuntimeError("VAE calibration produced fewer than three independent latent directions.")
    basis = vh[:3].T.contiguous().to(torch.float32)
    total_variance = singular_values.square().sum().clamp_min(1e-20)
    explained = (singular_values[:3].square() / total_variance).to(torch.float32)

    # A disjoint color set measures how well this low-rank color basis generalizes
    # beyond the stimuli used to fit PCA. This is a calibration diagnostic, not a
    # claim that natural-image structure is disentangled from color.
    heldout_colors = _heldout_colors(sample_count)
    heldout_vectors = _encode_with_fallback(vae, heldout_colors, image_size, batch_size)
    heldout_centered = heldout_vectors - mean
    heldout_reconstruction = (heldout_centered @ basis) @ basis.T + mean
    heldout_signal_rms = heldout_centered.square().mean().sqrt().clamp_min(1e-8)
    heldout_residual_rms = (heldout_vectors - heldout_reconstruction).square().mean().sqrt()
    heldout_error = float((heldout_residual_rms / heldout_signal_rms).item())

    # The final eight stimuli are exactly the anchors, in the fixed order above.
    anchor_vectors = vectors[-8:]
    anchor_lcs = (anchor_vectors - mean) @ basis
    black, white = anchor_lcs[6], anchor_lcs[7]
    achromatic_axis = white - black
    axis_sq = achromatic_axis.square().sum()
    if not torch.isfinite(axis_sq) or axis_sq.item() <= 1e-10:
        raise RuntimeError("VAE calibration could not resolve a stable black-to-white LCS axis.")

    chromatic = anchor_lcs[:6]
    anchor_lightness = ((chromatic - black) * achromatic_axis).sum(dim=-1) / axis_sq
    anchor_neutral = black + anchor_lightness[:, None] * achromatic_axis
    chroma_radii = (chromatic - anchor_neutral).norm(dim=-1)
    chroma_reference_radius = float(chroma_radii.max().item())
    if not torch.isfinite(torch.tensor(chroma_reference_radius)) or chroma_reference_radius <= 1e-8:
        raise RuntimeError("VAE calibration could not resolve a non-degenerate chromatic plane.")

    profile = LCSProfile(
        basis=basis,
        mean=mean.to(torch.float32),
        anchor_lcs=anchor_lcs.to(torch.float32),
        explained_variance=explained,
        chroma_reference_radius=chroma_reference_radius,
        latent_channels=int((basis.shape[0] // (PATCH_SIZE * PATCH_SIZE))),
        patch_size=PATCH_SIZE,
        vae_fingerprint=fingerprint,
        sample_count=int(sample_count),
        image_size=int(image_size),
        heldout_color_reconstruction_error=heldout_error,
        calibration_method=LEGACY_CALIBRATION_METHOD,
        holdout_count=len(heldout_colors),
    )
    profile.validate()
    try:
        hue_diag = hue_calibration_diagnostics(anchor_lcs)
        log.info(
            "[Zuanfilm.Emulsion] Hue-anchor diagnostics: cyclic_order_valid=%s, gap_range=%.1f°..%.1f°, "
            "anchor_radius_ratio=%.3f.",
            hue_diag["cyclic_order_valid"], hue_diag["minimum_anchor_gap_degrees"],
            hue_diag["maximum_anchor_gap_degrees"], hue_diag["anchor_radius_ratio"],
        )
        if not hue_diag["cyclic_order_valid"]:
            log.warning(
                "[Zuanfilm.Emulsion] Hue-aware presets are disabled for this calibration because the six chromatic "
                "anchors do not form a reliable cyclic color order. Existing tone/chroma presets remain available."
            )
    except (ValueError, RuntimeError) as hue_error:
        # Hue diagnostics are additive. A profile that supports the existing
        # tone/chroma path must not fail merely because its hue ring is degenerate.
        log.warning(
            "[Zuanfilm.Emulsion] Hue-anchor diagnostics unavailable (%s). Existing tone/chroma presets remain available; "
            "hue-aware presets will reject this profile.", hue_error,
        )
    log.info(
        "[Zuanfilm.Emulsion] Calibration complete: patch_dim=%d, top-3 explained variance=%.3f, "
        "heldout_3d_projection_residual=%.4f, metric_scope=3d_projection_only, components=%s.",
        basis.shape[0], float(explained.sum().item()), heldout_error, [round(float(x), 4) for x in explained.tolist()],
    )
    if heldout_error > 0.25:
        log.warning(
            "[Zuanfilm.Emulsion] HELDOUT_3D_PROJECTION_RESIDUAL relative_rms=%.3f top3_explained_variance=%.4f. "
            "This measures information outside the canonical 3D LCS color subspace, not decoded-image color error; "
            "runtime color transforms preserve the orthogonal latent residual unchanged.",
            heldout_error, float(explained.sum().item()),
        )
    if float(explained.sum().item()) < 0.95:
        log.warning(
            "[Zuanfilm.Emulsion] The 3D subspace explains only %.1f%% of calibration variance. "
            "Treat HSL-like tone/saturation interpretation as provisional for this VAE.",
            float(explained.sum().item()) * 100.0,
        )
    return profile


def _encode_color_batch_multi(
    vae, colors: Iterable[tuple[float, float, float]], image_size: int,
    patch_sizes=(1, 2, 3, 4), *, diagnostics: dict | None = None,
) -> dict[int, torch.Tensor]:
    """Encode once through the shared bridge and pool all requested windows."""
    color_list = list(colors)
    pixels = _color_images(color_list, image_size)
    latent = encode_images(
        vae, pixels, diagnostics=diagnostics, fallback=True,
        operation="vae_color_basis_calibration",
    )
    result: dict[int, torch.Tensor] = {}
    for patch_size in patch_sizes:
        means = pool_latent_windows(latent, int(patch_size))
        if means.shape[0] != len(color_list):
            raise ValueError(
                f"VAE changed calibration batch size: expected {len(color_list)}, got {means.shape[0]}."
            )
        result[int(patch_size)] = means
    return result


def _encode_with_fallback_multi(
    vae, colors, image_size: int, batch_size: int, patch_sizes=(1, 2, 3, 4), *, diagnostics: dict | None = None
) -> dict[int, torch.Tensor]:
    """Stream image chunks; shared bridge handles all batch recovery paths."""
    patch_sizes = tuple(int(size) for size in patch_sizes)
    vectors: dict[int, list[torch.Tensor]] = {size: [] for size in patch_sizes}
    for start in range(0, len(colors), batch_size):
        chunk = colors[start : start + batch_size]
        if diagnostics is not None:
            diagnostics["batches_attempted"] += 1
            diagnostics["samples_requested"] += len(chunk)
        encoded = _encode_color_batch_multi(
            vae, chunk, image_size, patch_sizes, diagnostics=diagnostics
        )
        if diagnostics is not None:
            diagnostics["batches_completed"] += 1
            diagnostics["samples_completed"] += len(chunk)
        for size in patch_sizes:
            vectors[size].append(encoded[size])
    return {size: torch.cat(parts, dim=0) for size, parts in vectors.items()}


def _fit_compensation_subprofile(
    vectors: torch.Tensor,
    heldout_vectors: torch.Tensor,
    *,
    patch_size: int,
    latent_channels: int,
    fingerprint: str,
    sample_count: int,
    image_size: int,
    anchor_vectors: torch.Tensor | None = None,
    calibration_method: str = LEGACY_CALIBRATION_METHOD,
    basis_override: torch.Tensor | None = None,
) -> LCSCompensationSubprofile:
    mean = vectors.mean(dim=0)
    centered = vectors - mean
    _, singular_values, vh = torch.linalg.svd(centered.to(torch.float64), full_matrices=False)
    if vh.shape[0] < 3:
        raise RuntimeError(
            f"VAE calibration for {patch_size}x{patch_size} windows produced fewer than three independent directions."
        )
    total_variance = singular_values.square().sum().clamp_min(1e-20)
    if basis_override is None:
        basis = vh[:3].T.contiguous().to(torch.float32)
        explained = (singular_values[:3].square() / total_variance).to(torch.float32)
    else:
        basis = torch.as_tensor(basis_override, dtype=torch.float32, device="cpu").contiguous()
        if tuple(basis.shape) != (vectors.shape[1], 3):
            raise ValueError(
                f"Calibrated basis override for {patch_size}x{patch_size} must have shape "
                f"[{vectors.shape[1]}, 3], got {tuple(basis.shape)}."
            )
        gram = basis.to(torch.float64).T @ basis.to(torch.float64)
        if (gram - torch.eye(3, dtype=torch.float64)).abs().max().item() > 1e-3:
            raise ValueError("Calibrated basis override must have orthonormal columns.")
        projected_variance = (centered.to(torch.float64) @ basis.to(torch.float64)).square().sum(dim=0)
        explained = (projected_variance / total_variance).to(torch.float32)

    heldout_centered = heldout_vectors - mean
    heldout_reconstruction = (heldout_centered @ basis) @ basis.T + mean
    heldout_signal_rms = heldout_centered.square().mean().sqrt().clamp_min(1e-8)
    heldout_residual_rms = (heldout_vectors - heldout_reconstruction).square().mean().sqrt()
    heldout_error = float((heldout_residual_rms / heldout_signal_rms).item())

    # Legacy HSV stores anchors at the end. OKLCH V2 keeps them in its
    # stratified manifest and resolves them by semantic stimulus identity.
    selected_anchors = vectors[-8:] if anchor_vectors is None else anchor_vectors
    if selected_anchors.shape != (8, vectors.shape[1]):
        raise RuntimeError(
            f"Expected eight ordered semantic anchor vectors for {patch_size}x{patch_size}; "
            f"got {tuple(selected_anchors.shape)}."
        )
    anchor_lcs = (selected_anchors - mean) @ basis
    black, white = anchor_lcs[6], anchor_lcs[7]
    achromatic_axis = white - black
    axis_sq = achromatic_axis.square().sum()
    if not torch.isfinite(axis_sq) or axis_sq.item() <= 1e-10:
        raise RuntimeError(
            f"VAE calibration for {patch_size}x{patch_size} windows could not resolve a stable black-to-white axis."
        )
    chromatic = anchor_lcs[:6]
    anchor_lightness = ((chromatic - black) * achromatic_axis).sum(dim=-1) / axis_sq
    anchor_neutral = black + anchor_lightness[:, None] * achromatic_axis
    chroma_radii = (chromatic - anchor_neutral).norm(dim=-1)
    chroma_reference_radius = float(chroma_radii.max().item())
    if not torch.isfinite(torch.tensor(chroma_reference_radius)) or chroma_reference_radius <= 1e-8:
        raise RuntimeError(
            f"VAE calibration for {patch_size}x{patch_size} windows produced a degenerate chromatic plane."
        )

    subprofile = LCSCompensationSubprofile(
        basis=basis,
        mean=mean.to(torch.float32),
        anchor_lcs=anchor_lcs.to(torch.float32),
        explained_variance=explained,
        chroma_reference_radius=chroma_reference_radius,
        latent_channels=int(latent_channels),
        patch_size=int(patch_size),
        vae_fingerprint=fingerprint,
        sample_count=int(sample_count),
        image_size=int(image_size),
        heldout_color_reconstruction_error=heldout_error,
        calibration_method=f"{calibration_method}+patch_{patch_size}x{patch_size}",
    )
    subprofile.validate(expected_fingerprint=fingerprint)
    return subprofile


def _encode_seeded_multi(
    vae, stimuli, *, image_size: int, batch_size: int, patch_sizes, seed: int, diagnostics: dict
) -> dict[int, torch.Tensor]:
    """Encode one stimulus set deterministically without advancing caller RNG."""
    devices = list(range(torch.cuda.device_count())) if torch.cuda.is_available() else []
    with torch.random.fork_rng(devices=devices):
        torch.manual_seed(int(seed))
        if devices:
            torch.cuda.manual_seed_all(int(seed))
        return _encode_with_fallback_multi(
            vae, [item.rgb for item in stimuli], image_size, batch_size, patch_sizes, diagnostics=diagnostics
        )


def _oklch_v2_manifest_sha256(training_stimuli, holdout_stimuli, calibration_method=OKLCH_V2_CALIBRATION_METHOD) -> str:
    """Hash the exact ordered production training and holdout manifests."""
    payload = {
        "protocol": calibration_method,
        "stimulus_seed": OKLCH_V2_STIMULUS_SEED,
        "training": [item.manifest() for item in training_stimuli],
        "holdout": [item.manifest() for item in holdout_stimuli],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _srgb_to_oklab_triplet(rgb) -> tuple[float, float, float]:
    """Convert encoded sRGB to OKLab D65 without gamut clipping."""
    values = []
    for channel in rgb:
        channel = max(0.0, min(1.0, float(channel)))
        values.append(channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4)
    r, g, b = values
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = l ** (1.0 / 3.0), m ** (1.0 / 3.0), s ** (1.0 / 3.0)
    return (
        0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
        1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
        0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_,
    )


def _semantic_oklab_targets(stimuli) -> torch.Tensor:
    return torch.tensor([_srgb_to_oklab_triplet(item.rgb) for item in stimuli], dtype=torch.float64)


def _semantic_hue_expected_turns(target_oklab: torch.Tensor, anchor_targets: dict[str, tuple[float, float]]) -> torch.Tensor:
    """Map true OKLab hue through the six named RGB anchor sectors to semantic turns."""
    import math

    semantic_names = ("red", "yellow", "green", "cyan", "blue", "magenta")
    anchor_angles = []
    for name in semantic_names:
        a, b = anchor_targets[name]
        anchor_angles.append(math.atan2(b, a) % (2.0 * math.pi))
    origin = anchor_angles[0]
    relative = torch.tensor(
        [((angle - origin) % (2.0 * math.pi)) for angle in anchor_angles] + [2.0 * math.pi],
        dtype=torch.float64,
    )
    gaps = relative[1:] - relative[:-1]
    if not bool(torch.all(gaps > 1e-5).item()):
        raise RuntimeError("The known sRGB semantic anchors do not define a strictly increasing OKLab hue wheel.")
    target_angles = torch.remainder(torch.atan2(target_oklab[:, 2], target_oklab[:, 1]) - origin, 2.0 * math.pi)
    index = torch.bucketize(target_angles.contiguous(), relative[1:-1].contiguous())
    left, right = relative[index], relative[index + 1]
    fraction = ((target_angles - left) / (right - left).clamp_min(1e-9)).clamp(0.0, 1.0)
    return (index.to(torch.float64) + fraction) / 6.0


def _semantic_hue_geometry_metrics(
    basis: torch.Tensor, mean: torch.Tensor, train_vectors: torch.Tensor, holdout_vectors: torch.Tensor,
    training_stimuli, holdout_stimuli, anchor_indices: torch.Tensor,
) -> dict[str, object]:
    """Measure candidate semantic hue against the independent OKLCH holdout."""
    import math
    from .hue import build_hue_geometry

    anchors = (train_vectors - mean) @ basis
    anchors = anchors.index_select(0, anchor_indices.to(device=anchors.device))
    geometry = build_hue_geometry(anchors)
    black, white = anchors[6], anchors[7]
    axis = white - black
    axis_sq = axis.square().sum().clamp_min(1e-12)
    coordinates = (holdout_vectors - mean) @ basis
    lightness = ((coordinates - black) * axis).sum(dim=-1) / axis_sq
    neutral = black + lightness.unsqueeze(-1) * axis
    chroma = coordinates - neutral
    mapped = geometry.hue_from_chroma(chroma).to(torch.float64)

    targets = _semantic_oklab_targets(holdout_stimuli)
    role_to_target = {
        item.role: _srgb_to_oklab_triplet(item.rgb)
        for item in training_stimuli if item.role.startswith("anchor_")
    }
    anchor_targets = {
        name: (role_to_target[f"anchor_{name}"][1], role_to_target[f"anchor_{name}"][2])
        for name in ("red", "yellow", "green", "cyan", "blue", "magenta")
    }
    expected = _semantic_hue_expected_turns(targets, anchor_targets)
    target_chroma = torch.sqrt(targets[:, 1].square() + targets[:, 2].square())
    eligible = target_chroma >= 0.018
    if int(eligible.sum().item()) < 48:
        raise RuntimeError("Independent OKLCH holdout contains too few chromatic samples for semantic hue validation.")
    delta = torch.remainder(mapped[eligible] - expected[eligible] + 0.5, 1.0) - 0.5
    errors = delta.abs() * 360.0
    expected_eligible = expected[eligible]
    sector_ids = torch.floor(expected_eligible * 6.0).to(torch.long).clamp(0, 5)
    sector_medians = {}
    for sector, name in enumerate(("red-yellow", "yellow-green", "green-cyan", "cyan-blue", "blue-magenta", "magenta-red")):
        values = errors[sector_ids == sector]
        sector_medians[name] = float(values.median().item()) if values.numel() else None
    sorted_errors = torch.sort(errors).values
    p95_index = min(sorted_errors.numel() - 1, math.ceil(0.95 * sorted_errors.numel()) - 1)
    return {
        "anchor_geometry": dict(geometry.diagnostics),
        "holdout_chromatic_samples": int(eligible.sum().item()),
        "holdout_semantic_hue_error_degrees": {
            "median": float(errors.median().item()),
            "p95": float(sorted_errors[p95_index].item()),
            "maximum": float(errors.max().item()),
            "mean": float(errors.mean().item()),
        },
        "sector_median_error_degrees": sector_medians,
        "holdout_hue_geometry_valid": bool(geometry.valid),
    }


def _fit_semantic_oklab_basis(
    train_vectors: torch.Tensor, train_stimuli, *, ridge_fraction: float, chroma_weight: float,
) -> tuple[torch.Tensor, dict[str, float]]:
    """Fit an orthonormal latent subspace supervised by OKLab L/a/b semantics.

    Features are standardized before a regularized multi-output fit. The fitted
    three-dimensional span is orthonormalized and Procrustes-aligned to L, a and
    b. No source latent residual is reconstructed or discarded by runtime LCS.
    """
    x = train_vectors.to(torch.float64)
    mean = x.mean(dim=0)
    centered = x - mean
    feature_scale = centered.square().mean(dim=0).sqrt().clamp_min(1e-7)
    x_scaled = centered / feature_scale

    target = _semantic_oklab_targets(train_stimuli)
    target_mean = target.mean(dim=0)
    target_centered = target - target_mean
    lightness_scale = target_centered[:, 0].square().mean().sqrt().clamp_min(1e-8)
    chroma_rms = torch.sqrt(target_centered[:, 1].square().mean() + target_centered[:, 2].square().mean()).clamp_min(1e-8)
    target_fit = torch.stack((
        target_centered[:, 0] / lightness_scale,
        target_centered[:, 1] * (lightness_scale / chroma_rms) * float(chroma_weight),
        target_centered[:, 2] * (lightness_scale / chroma_rms) * float(chroma_weight),
    ), dim=1)

    gram = (x_scaled.T @ x_scaled) / max(1, x_scaled.shape[0])
    cross = (x_scaled.T @ target_fit) / max(1, x_scaled.shape[0])
    regularizer = max(float(gram.diagonal().mean().item()), 1e-12) * float(ridge_fraction)
    system = gram + torch.eye(gram.shape[0], dtype=torch.float64) * regularizer
    coefficients = torch.linalg.solve(system, cross)
    coefficients_raw = coefficients / feature_scale.unsqueeze(1)
    if int(torch.linalg.matrix_rank(coefficients_raw, tol=1e-10).item()) < 3:
        raise RuntimeError("Regularized OKLab regression produced fewer than three independent semantic axes.")
    q, r = torch.linalg.qr(coefficients_raw, mode="reduced")
    if tuple(q.shape) != (train_vectors.shape[1], 3) or float(torch.diagonal(r).abs().min().item()) < 1e-10:
        raise RuntimeError("Semantic OKLab basis is numerically degenerate after orthogonalization.")
    z = centered @ q
    cross_alignment = z.T @ target_fit
    u, singular, vh = torch.linalg.svd(cross_alignment, full_matrices=False)
    rotation = u @ vh
    basis = (q @ rotation).contiguous().to(torch.float32)
    return basis, {
        "ridge_fraction": float(ridge_fraction),
        "chroma_weight": float(chroma_weight),
        "ridge_absolute": float(regularizer),
        "semantic_regression_rank": float(torch.linalg.matrix_rank(coefficients_raw, tol=1e-10).item()),
        "alignment_singular_values": [float(v) for v in singular.tolist()],
    }


def _calibrate_vae_with_compensation_oklch_v2_semantic_hue(
    vae, *, image_size: int, batch_size: int, fingerprint: str, patch_sizes,
) -> LCSProfile:
    """Build Qwen's OKLCH V2 profile with holdout-selected semantic OKLab axes."""
    from .stimuli import build_oklch_v2_stimuli

    if tuple(sorted(set(int(size) for size in patch_sizes))) != (1, 2, 3, 4):
        raise ValueError("Semantic OKLCH V2 calibration requires patch geometries 1, 2, 3 and 4.")
    training_stimuli, holdout_stimuli = build_oklch_v2_stimuli(OKLCH_V2_STIMULUS_SEED)
    if len(training_stimuli) != OKLCH_V2_TRAINING_COUNT or len(holdout_stimuli) != OKLCH_V2_HOLDOUT_COUNT:
        raise RuntimeError("Semantic OKLCH V2 requires the exact 512/128 production stimulus manifest.")
    manifest_sha256 = _oklch_v2_manifest_sha256(
        training_stimuli, holdout_stimuli, OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD
    )
    role_to_index = {item.role: index for index, item in enumerate(training_stimuli) if item.role.startswith("anchor_")}
    anchor_roles = ("anchor_red", "anchor_blue", "anchor_green", "anchor_magenta", "anchor_cyan", "anchor_yellow", "anchor_black", "anchor_white")
    if len(role_to_index) != 8 or any(role not in role_to_index for role in anchor_roles):
        raise RuntimeError("Semantic OKLCH V2 manifest is missing one or more named chromatic/neutral anchors.")
    anchor_indices = torch.tensor([role_to_index[role] for role in anchor_roles], dtype=torch.int64)

    train_diagnostics = {
        "encode_calls_attempted": 0, "encode_calls_returned": 0, "encode_calls_failed": 0,
        "fallback_batches": 0, "fallback_single_calls": 0,
        "encode_policy_splits": 0, "encode_policy_single_calls": 0, "encode_policy_reason": "",
        "batches_attempted": 0, "batches_completed": 0,
        "samples_requested": 0, "samples_completed": 0,
    }
    holdout_diagnostics = dict(train_diagnostics)
    started = time.perf_counter()
    train = _encode_seeded_multi(
        vae, training_stimuli, image_size=image_size, batch_size=batch_size,
        patch_sizes=patch_sizes, seed=OKLCH_V2_VAE_SAMPLING_SEED, diagnostics=train_diagnostics,
    )
    holdout = _encode_seeded_multi(
        vae, holdout_stimuli, image_size=image_size, batch_size=batch_size,
        patch_sizes=patch_sizes, seed=OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED, diagnostics=holdout_diagnostics,
    )

    # Patch-size-one pooled vectors retain the latent channel dimension; the
    # 2x2 vectors are flattened channel×4 features and must not be used here.
    latent_channels = int(train[1].shape[1])
    if int(train[2].shape[1]) != latent_channels * 4:
        raise RuntimeError(
            "Qwen semantic calibration received an unexpected 2x2 feature width: "
            f"channels={latent_channels}, features={int(train[2].shape[1])}."
        )
    anchor_vectors = train[2].index_select(0, anchor_indices.to(train[2].device))
    baseline = _fit_compensation_subprofile(
        train[2], holdout[2], patch_size=2, latent_channels=latent_channels,
        fingerprint=fingerprint, sample_count=OKLCH_V2_TRAINING_COUNT, image_size=image_size,
        anchor_vectors=anchor_vectors, calibration_method=OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD,
    )
    candidate_rows = [{
        "candidate": "pca_baseline",
        "selected": False,
        **_semantic_hue_geometry_metrics(
            baseline.basis, baseline.mean, train[2], holdout[2], training_stimuli, holdout_stimuli, anchor_indices
        ),
        "holdout_projection_residual": float(baseline.heldout_color_reconstruction_error),
    }]
    valid_candidates = []
    holdout_target = _semantic_oklab_targets(holdout_stimuli)
    ridge_fractions = (1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1.0)
    chroma_weights = (0.5, 0.75, 1.0, 1.5)
    for chroma_weight in chroma_weights:
        for ridge_fraction in ridge_fractions:
            basis, fit_meta = _fit_semantic_oklab_basis(
                train[2], training_stimuli, ridge_fraction=ridge_fraction, chroma_weight=chroma_weight
            )
            subprofile = _fit_compensation_subprofile(
                train[2], holdout[2], patch_size=2, latent_channels=latent_channels,
                fingerprint=fingerprint, sample_count=OKLCH_V2_TRAINING_COUNT, image_size=image_size,
                anchor_vectors=anchor_vectors, calibration_method=OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD,
                basis_override=basis,
            )
            geometry_metrics = _semantic_hue_geometry_metrics(
                subprofile.basis, subprofile.mean, train[2], holdout[2],
                training_stimuli, holdout_stimuli, anchor_indices,
            )
            z_train = ((train[2] - subprofile.mean) @ subprofile.basis).to(torch.float64)
            z_holdout = ((holdout[2] - subprofile.mean) @ subprofile.basis).to(torch.float64)
            target_train = _semantic_oklab_targets(training_stimuli)
            target_scale = target_train.std(dim=0, unbiased=False).clamp_min(1e-6)
            target_train_n = (target_train - target_train.mean(dim=0)) / target_scale
            target_hold_n = (holdout_target - target_train.mean(dim=0)) / target_scale
            mapper = torch.linalg.lstsq(z_train, target_train_n).solution
            target_prediction = z_holdout @ mapper
            target_rmse = float((target_prediction - target_hold_n).square().mean().sqrt().item())
            errors = geometry_metrics["holdout_semantic_hue_error_degrees"]
            gaps = geometry_metrics["anchor_geometry"]
            sector_values = [v for v in geometry_metrics["sector_median_error_degrees"].values() if v is not None]
            accepted = (
                geometry_metrics["holdout_hue_geometry_valid"]
                and float(gaps["minimum_anchor_gap_degrees"]) >= 5.0
                and float(gaps["maximum_anchor_gap_degrees"]) <= 175.0
                and float(gaps["anchor_radius_ratio"]) >= 0.10
                and float(errors["median"]) <= 25.0
                and float(errors["p95"]) <= 55.0
                and (not sector_values or max(sector_values) <= 45.0)
                and target_rmse <= 0.75
            )
            row = {
                "candidate": f"supervised_oklab_ridge_{ridge_fraction:g}_chroma_{chroma_weight:g}",
                "selected": False,
                "accepted": bool(accepted),
                **geometry_metrics,
                "holdout_projection_residual": float(subprofile.heldout_color_reconstruction_error),
                "holdout_oklab_target_normalized_rmse": target_rmse,
                **fit_meta,
            }
            candidate_rows.append(row)
            if accepted:
                score = (float(errors["p95"]), float(errors["median"]), target_rmse)
                valid_candidates.append((score, float(ridge_fraction), subprofile, row))

    if not valid_candidates:
        summaries = [
            f"{row['candidate']}: hue_valid={row.get('holdout_hue_geometry_valid', False)}, "
            f"median/p95={row.get('holdout_semantic_hue_error_degrees', {}).get('median', float('nan')):.1f}/"
            f"{row.get('holdout_semantic_hue_error_degrees', {}).get('p95', float('nan')):.1f}deg"
            for row in candidate_rows
        ]
        raise RuntimeError(
            "Qwen semantic OKLCH V2 could not find a holdout-valid hue geometry; no profile was saved. "
            + " | ".join(summaries)
        )

    valid_candidates.sort(key=lambda item: item[0])
    _, selected_ridge, selected_canonical, selected_row = valid_candidates[0]
    selected_row["selected"] = True
    subprofiles = {2: selected_canonical}
    for patch_size in (1, 3, 4):
        subprofiles[patch_size] = _fit_compensation_subprofile(
            train[patch_size], holdout[patch_size], patch_size=patch_size,
            latent_channels=latent_channels, fingerprint=fingerprint,
            sample_count=OKLCH_V2_TRAINING_COUNT, image_size=image_size,
            anchor_vectors=train[patch_size].index_select(0, anchor_indices.to(train[patch_size].device)),
            calibration_method=OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD,
        )
    bundle = LCSCompensationProfile(
        profiles=subprofiles, vae_fingerprint=fingerprint, latent_channels=latent_channels,
        sample_count=OKLCH_V2_TRAINING_COUNT, image_size=image_size,
    )
    canonical = subprofiles[2]
    semantic_diagnostics = {
        "schema": "OKLCH_V2_SEMANTIC_HUE_CALIBRATION@1.0.0",
        "status": "accepted",
        "selection_method": "independent_holdout_semantic_hue_error_then_oklab_reconstruction",
        "training_stimuli": OKLCH_V2_TRAINING_COUNT,
        "holdout_stimuli": OKLCH_V2_HOLDOUT_COUNT,
        "training_encode_calls": int(train_diagnostics["encode_calls_attempted"]),
        "holdout_encode_calls": int(holdout_diagnostics["encode_calls_attempted"]),
        "selected_candidate": selected_row["candidate"],
        "selected_ridge_fraction": selected_ridge,
        "selected_chroma_weight": float(selected_row["chroma_weight"]),
        "search_grid": {
            "ridge_fractions": list(ridge_fractions),
            "chroma_weights": list(chroma_weights),
            "candidate_count_excluding_pca_baseline": len(ridge_fractions) * len(chroma_weights),
        },
        "acceptance": {
            "minimum_anchor_gap_degrees": 5.0,
            "maximum_anchor_gap_degrees": 175.0,
            "minimum_anchor_radius_ratio": 0.10,
            "maximum_holdout_hue_median_degrees": 25.0,
            "maximum_holdout_hue_p95_degrees": 55.0,
            "maximum_sector_median_degrees": 45.0,
            "maximum_holdout_oklab_target_normalized_rmse": 0.75,
        },
        "selected_metrics": selected_row,
        "candidate_results": candidate_rows,
        "interpretation": (
            "Semantic hue is fitted from supervised OKLab L/a/b correlations in the connected VAE's 2x2 token features. "
            "The independent 128-stimulus holdout selects the candidate. Projection residual is reported separately; "
            "it is not interpreted as decoded-image error."
        ),
    }
    profile = LCSProfile(
        basis=canonical.basis, mean=canonical.mean, anchor_lcs=canonical.anchor_lcs,
        explained_variance=canonical.explained_variance,
        chroma_reference_radius=canonical.chroma_reference_radius,
        latent_channels=latent_channels, patch_size=PATCH_SIZE,
        vae_fingerprint=fingerprint, sample_count=OKLCH_V2_TRAINING_COUNT,
        image_size=image_size,
        heldout_color_reconstruction_error=canonical.heldout_color_reconstruction_error,
        calibration_method=OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD,
        compensation_profile=bundle,
        stimulus_seed=OKLCH_V2_STIMULUS_SEED,
        vae_sampling_seed=OKLCH_V2_VAE_SAMPLING_SEED,
        holdout_vae_sampling_seed=OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED,
        holdout_count=OKLCH_V2_HOLDOUT_COUNT,
        stimulus_manifest_sha256=manifest_sha256,
        semantic_hue_diagnostics=semantic_diagnostics,
    )
    bundle.validate(expected_fingerprint=fingerprint, expected_channels=latent_channels)
    profile.validate()
    log.info(
        "[Zuanfilm.Emulsion][calibration][oklch_v2_semantic_hue] ACCEPTED fingerprint=%s "
        "candidate=%s ridge=%g hue_median_deg=%.3f hue_p95_deg=%.3f target_rmse=%.5f anchor_gaps=%.2f..%.2f.",
        fingerprint, selected_row["candidate"], selected_ridge,
        selected_row["holdout_semantic_hue_error_degrees"]["median"],
        selected_row["holdout_semantic_hue_error_degrees"]["p95"],
        selected_row["holdout_oklab_target_normalized_rmse"],
        selected_row["anchor_geometry"]["minimum_anchor_gap_degrees"],
        selected_row["anchor_geometry"]["maximum_anchor_gap_degrees"],
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][oklch_v2_semantic_hue] PROFILE_READY fingerprint=%s "
        "method=%s manifest_sha256=%s patch_sizes=%s total_encode_calls=%d elapsed_ms=%.3f.",
        fingerprint, profile.calibration_method, manifest_sha256, list(patch_sizes),
        int(train_diagnostics["encode_calls_attempted"] + holdout_diagnostics["encode_calls_attempted"]),
        (time.perf_counter() - started) * 1000.0,
    )
    return profile


def _calibrate_vae_with_compensation_oklch_v2(
    vae, *, image_size: int, batch_size: int, fingerprint: str, patch_sizes
) -> LCSProfile:
    """Production OKLCH V2 profile builder for the evaluated 512/128 protocol."""
    from .stimuli import build_oklch_v2_stimuli

    if tuple(sorted(set(int(size) for size in patch_sizes))) != (1, 2, 3, 4):
        raise ValueError("OKLCH V2 production calibration requires all four patch geometries: 1, 2, 3 and 4.")

    training_stimuli, holdout_stimuli = build_oklch_v2_stimuli(OKLCH_V2_STIMULUS_SEED)
    if len(training_stimuli) != OKLCH_V2_TRAINING_COUNT or len(holdout_stimuli) != OKLCH_V2_HOLDOUT_COUNT:
        raise RuntimeError("OKLCH V2 production stimulus manifest does not match the approved 512/128 protocol.")
    manifest_sha256 = _oklch_v2_manifest_sha256(training_stimuli, holdout_stimuli)

    anchor_roles = (
        "anchor_red", "anchor_blue", "anchor_green", "anchor_magenta",
        "anchor_cyan", "anchor_yellow", "anchor_black", "anchor_white",
    )
    role_to_index = {item.role: index for index, item in enumerate(training_stimuli) if item.role.startswith("anchor_")}
    if len(role_to_index) != 8 or any(role not in role_to_index for role in anchor_roles):
        raise RuntimeError("OKLCH V2 training manifest is missing or duplicating semantic LCS anchors.")
    anchor_indices = torch.tensor([role_to_index[role] for role in anchor_roles], dtype=torch.int64)

    train_diagnostics = {
        "encode_calls_attempted": 0, "encode_calls_returned": 0, "encode_calls_failed": 0,
        "fallback_batches": 0, "fallback_single_calls": 0,
        "encode_policy_splits": 0, "encode_policy_single_calls": 0, "encode_policy_reason": "",
        "batches_attempted": 0, "batches_completed": 0,
        "samples_requested": 0, "samples_completed": 0,
    }
    holdout_diagnostics = dict(train_diagnostics)
    started = time.perf_counter()
    emit_calibration_rain(log, "OKLCH V2 / 512 TRAINING", seed=fingerprint)
    training_started = time.perf_counter()
    train = _encode_seeded_multi(
        vae, training_stimuli, image_size=image_size, batch_size=batch_size,
        patch_sizes=patch_sizes, seed=OKLCH_V2_VAE_SAMPLING_SEED, diagnostics=train_diagnostics,
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][oklch_v2][training] COMPLETE samples=%d/%d batches=%d/%d "
        "encode_calls=%d failed=%d fallback_batches=%d policy_single_calls=%d elapsed_ms=%.3f.",
        train_diagnostics["samples_completed"], train_diagnostics["samples_requested"],
        train_diagnostics["batches_completed"], train_diagnostics["batches_attempted"],
        train_diagnostics["encode_calls_attempted"], train_diagnostics["encode_calls_failed"],
        train_diagnostics["fallback_batches"], train_diagnostics["encode_policy_single_calls"],
        (time.perf_counter() - training_started) * 1000.0,
    )

    emit_calibration_rain(log, "OKLCH V2 / 128 INDEPENDENT HOLDOUT", seed=fingerprint)
    holdout_started = time.perf_counter()
    holdout = _encode_seeded_multi(
        vae, holdout_stimuli, image_size=image_size, batch_size=batch_size,
        patch_sizes=patch_sizes,
        seed=OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED,
        diagnostics=holdout_diagnostics,
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][oklch_v2][holdout] COMPLETE samples=%d/%d batches=%d/%d "
        "encode_calls=%d failed=%d fallback_batches=%d policy_single_calls=%d elapsed_ms=%.3f.",
        holdout_diagnostics["samples_completed"], holdout_diagnostics["samples_requested"],
        holdout_diagnostics["batches_completed"], holdout_diagnostics["batches_attempted"],
        holdout_diagnostics["encode_calls_attempted"], holdout_diagnostics["encode_calls_failed"],
        holdout_diagnostics["fallback_batches"], holdout_diagnostics["encode_policy_single_calls"],
        (time.perf_counter() - holdout_started) * 1000.0,
    )

    latent_channels = int(train[1].shape[1])
    subprofiles = {}
    for patch_size in patch_sizes:
        anchor_vectors = train[patch_size].index_select(0, anchor_indices.to(train[patch_size].device))
        subprofiles[int(patch_size)] = _fit_compensation_subprofile(
            train[int(patch_size)], holdout[int(patch_size)],
            patch_size=int(patch_size), latent_channels=latent_channels,
            fingerprint=fingerprint, sample_count=OKLCH_V2_TRAINING_COUNT,
            image_size=image_size, anchor_vectors=anchor_vectors,
            calibration_method=OKLCH_V2_CALIBRATION_METHOD,
        )

    canonical = subprofiles[2]
    bundle = LCSCompensationProfile(
        profiles=subprofiles, vae_fingerprint=fingerprint, latent_channels=latent_channels,
        sample_count=OKLCH_V2_TRAINING_COUNT, image_size=image_size,
    )
    profile = LCSProfile(
        basis=canonical.basis, mean=canonical.mean, anchor_lcs=canonical.anchor_lcs,
        explained_variance=canonical.explained_variance,
        chroma_reference_radius=canonical.chroma_reference_radius,
        latent_channels=latent_channels, patch_size=PATCH_SIZE, vae_fingerprint=fingerprint,
        sample_count=OKLCH_V2_TRAINING_COUNT, image_size=image_size,
        heldout_color_reconstruction_error=canonical.heldout_color_reconstruction_error,
        calibration_method=OKLCH_V2_CALIBRATION_METHOD,
        compensation_profile=bundle,
        stimulus_seed=OKLCH_V2_STIMULUS_SEED,
        vae_sampling_seed=OKLCH_V2_VAE_SAMPLING_SEED,
        holdout_vae_sampling_seed=OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED,
        holdout_count=OKLCH_V2_HOLDOUT_COUNT,
        stimulus_manifest_sha256=manifest_sha256,
    )
    bundle.validate(expected_fingerprint=fingerprint, expected_channels=latent_channels)
    profile.validate()
    try:
        hue_diag = hue_calibration_diagnostics(canonical.anchor_lcs)
        log.info(
            "[Zuanfilm.Emulsion][calibration][oklch_v2] HUE_ANCHORS cyclic_order_valid=%s "
            "gap_range=%.1f..%.1f anchor_radius_ratio=%.3f.",
            hue_diag["cyclic_order_valid"], hue_diag["minimum_anchor_gap_degrees"],
            hue_diag["maximum_anchor_gap_degrees"], hue_diag["anchor_radius_ratio"],
        )
    except (ValueError, RuntimeError) as exc:
        log.warning("[Zuanfilm.Emulsion][calibration][oklch_v2] HUE_DIAGNOSTICS_UNAVAILABLE reason=%s", exc)

    log.info(
        "[Zuanfilm.Emulsion][calibration][oklch_v2] PROFILE_READY fingerprint=%s channels=%d "
        "training=%d holdout=%d stimulus_seed=%d vae_training_seed=%d vae_holdout_seed=%d manifest_sha256=%s "
        "top3_variance=%.6f heldout_projection_residual=%.6f metric_scope=3d_projection_only "
        "patch_sizes=%s train_encode_calls=%d holdout_encode_calls=%d elapsed_ms=%.3f.",
        fingerprint, latent_channels, OKLCH_V2_TRAINING_COUNT, OKLCH_V2_HOLDOUT_COUNT,
        OKLCH_V2_STIMULUS_SEED, OKLCH_V2_VAE_SAMPLING_SEED,
        OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED, manifest_sha256,
        float(canonical.explained_variance.sum().item()),
        canonical.heldout_color_reconstruction_error, list(patch_sizes),
        train_diagnostics["encode_calls_attempted"], holdout_diagnostics["encode_calls_attempted"],
        (time.perf_counter() - started) * 1000.0,
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][oklch_v2] RNG_POLICY caller_state_restored=true "
        "training_seed=%d holdout_seed=%d.",
        OKLCH_V2_VAE_SAMPLING_SEED, OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED,
    )
    for patch_size, subprofile in subprofiles.items():
        if subprofile.heldout_color_reconstruction_error > 0.25:
            log.warning(
                "[Zuanfilm.Emulsion][calibration][oklch_v2] 3D projection residual for %dx%d windows is %.3f; "
                "this is not decoded-image error and the orthogonal residual remains preserved.",
                patch_size, patch_size, subprofile.heldout_color_reconstruction_error,
            )
    return profile


@deduplicate_dynamic_vram_during_calibration
def calibrate_vae_with_compensation(
    vae,
    sample_count: int = 192,
    image_size: int = 256,
    batch_size: int = 4,
    fingerprint: str | None = None,
    patch_sizes=(1, 2, 3, 4),
    calibration_protocol: str | None = None,
) -> LCSProfile:
    """Calibrate one composite LCS_PROFILE with internal multi-size compensation spaces.

    Color stimuli are VAE-encoded once per batch. Their pooled latent windows
    are measured at patch sizes 1, 2, 3 and 4, yielding independent PCA bases
    for every supported feature dimension while sharing one VAE fingerprint.
    """
    patch_sizes = tuple(sorted(set(int(size) for size in patch_sizes)))
    if 2 not in patch_sizes:
        raise ValueError("The compensation calibration bundle must include the canonical 2x2 patch size.")
    if any(size not in (1, 2, 3, 4) for size in patch_sizes):
        raise ValueError("Compensation calibration supports patch sizes 1, 2, 3 and 4.")
    if image_size < 32 or image_size % 32 != 0:
        raise ValueError("Calibration image_size must be >=32 and divisible by 32.")
    if batch_size < 1:
        raise ValueError("Calibration batch_size must be at least 1.")
    fingerprint = fingerprint or vae_fingerprint(vae)
    if calibration_protocol is None:
        calibration_protocol = calibration_policy_for_fingerprint(fingerprint).protocol
    if calibration_protocol == OKLCH_V2_PROTOCOL:
        return _calibrate_vae_with_compensation_oklch_v2(
            vae, image_size=image_size, batch_size=batch_size,
            fingerprint=fingerprint, patch_sizes=patch_sizes,
        )
    if calibration_protocol == OKLCH_V2_SEMANTIC_HUE_PROTOCOL:
        return _calibrate_vae_with_compensation_oklch_v2_semantic_hue(
            vae, image_size=image_size, batch_size=batch_size,
            fingerprint=fingerprint, patch_sizes=patch_sizes,
        )
    if calibration_protocol != LEGACY_HSV_PROTOCOL:
        raise ValueError(
            f"Unsupported calibration protocol {calibration_protocol!r}; "
            f"expected {LEGACY_HSV_PROTOCOL!r}, {OKLCH_V2_PROTOCOL!r} or {OKLCH_V2_SEMANTIC_HUE_PROTOCOL!r}."
        )

    started = time.perf_counter()
    colors = _calibration_colors(sample_count)
    heldout_colors = _heldout_colors(sample_count)
    vae_class = f"{type(vae).__module__}.{type(vae).__qualname__}"
    try:
        encode_method = getattr(vae, "encode", None)
        encode_access_error = ""
    except Exception as exc:
        encode_method = None
        encode_access_error = f"{type(exc).__name__}: {exc}"
    try:
        decode_method = getattr(vae, "decode", None)
        decode_access_error = ""
    except Exception as exc:
        decode_method = None
        decode_access_error = f"{type(exc).__name__}: {exc}"
    try:
        encode_signature = str(inspect.signature(encode_method)) if callable(encode_method) else "not_callable"
    except Exception as exc:
        encode_signature = f"unavailable:{type(exc).__name__}:{exc}"
    try:
        decode_signature = str(inspect.signature(decode_method)) if callable(decode_method) else "not_callable"
    except Exception as exc:
        decode_signature = f"unavailable:{type(exc).__name__}:{exc}"
    try:
        vae_device = str(getattr(vae, "device", "not_exposed"))
    except Exception as exc:
        vae_device = f"access_error:{type(exc).__name__}:{exc}"
    try:
        vae_dtype = str(getattr(vae, "dtype", "not_exposed"))
    except Exception as exc:
        vae_dtype = f"access_error:{type(exc).__name__}:{exc}"
    train_expected_batches = math.ceil(len(colors) / batch_size)
    heldout_expected_batches = math.ceil(len(heldout_colors) / batch_size)
    expected_primary_encode_calls = train_expected_batches + heldout_expected_batches
    emit_calibration_rain(log, "COLOR BASIS / TRAINING", seed=fingerprint)
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis] START vae=%s mro=%s fingerprint=%s "
        "encode_callable=%s attr_type=%s signature=%s decode_callable=%s attr_type=%s signature=%s "
        "encode_access_error=%s decode_access_error=%s device=%s dtype=%s training_images=%d "
        "heldout_images=%d image_size=%d batch_size=%d patch_sizes=%s expected_primary_encode_calls=%d.",
        vae_class, " -> ".join(f"{c.__module__}.{c.__qualname__}" for c in type(vae).__mro__),
        fingerprint, callable(encode_method), type(encode_method).__name__, encode_signature,
        callable(decode_method), type(decode_method).__name__, decode_signature,
        encode_access_error or "none", decode_access_error or "none", vae_device, vae_dtype,
        len(colors), len(heldout_colors), image_size, batch_size, list(patch_sizes),
        expected_primary_encode_calls,
    )
    train_diagnostics = {
        "encode_calls_attempted": 0, "encode_calls_returned": 0, "encode_calls_failed": 0,
        "fallback_batches": 0, "fallback_single_calls": 0,
        "encode_policy_splits": 0, "encode_policy_single_calls": 0, "encode_policy_reason": "",
        "batches_attempted": 0, "batches_completed": 0,
        "samples_requested": 0, "samples_completed": 0,
    }
    heldout_diagnostics = dict(train_diagnostics)
    train_started = time.perf_counter()
    try:
        train = _encode_with_fallback_multi(
            vae, colors, image_size, batch_size, patch_sizes, diagnostics=train_diagnostics
        )
    except Exception:
        log.exception(
            "[Zuanfilm.Emulsion][calibration][vae_color_basis][training] FAILED samples=%d/%d batches=%d/%d "
            "encode_calls=%d returned=%d failed=%d fallback_batches=%d fallback_single_calls=%d "
            "encode_policy_splits=%d encode_policy_single_calls=%d encode_policy_reason=%s.",
            train_diagnostics["samples_completed"], train_diagnostics["samples_requested"],
            train_diagnostics["batches_completed"], train_diagnostics["batches_attempted"],
            train_diagnostics["encode_calls_attempted"], train_diagnostics["encode_calls_returned"],
            train_diagnostics["encode_calls_failed"], train_diagnostics["fallback_batches"],
            train_diagnostics["fallback_single_calls"], train_diagnostics["encode_policy_splits"],
            train_diagnostics["encode_policy_single_calls"], train_diagnostics["encode_policy_reason"] or "none",
        )
        raise
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis][training] COMPLETE samples=%d/%d batches=%d/%d "
        "encode_calls=%d returned=%d failed=%d fallback_batches=%d fallback_single_calls=%d "
        "encode_policy_splits=%d encode_policy_single_calls=%d encode_policy_reason=%s.",
        train_diagnostics["samples_completed"], train_diagnostics["samples_requested"],
        train_diagnostics["batches_completed"], train_diagnostics["batches_attempted"],
        train_diagnostics["encode_calls_attempted"], train_diagnostics["encode_calls_returned"],
        train_diagnostics["encode_calls_failed"], train_diagnostics["fallback_batches"],
        train_diagnostics["fallback_single_calls"], train_diagnostics["encode_policy_splits"],
        train_diagnostics["encode_policy_single_calls"], train_diagnostics["encode_policy_reason"] or "none",
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis][training] TIMING elapsed_ms=%.3f.",
        (time.perf_counter() - train_started) * 1000.0,
    )
    emit_calibration_rain(log, "COLOR BASIS / HELD-OUT CHARTS", seed=fingerprint)
    heldout_started = time.perf_counter()
    try:
        heldout = _encode_with_fallback_multi(
            vae, heldout_colors, image_size, batch_size, patch_sizes, diagnostics=heldout_diagnostics
        )
    except Exception:
        log.exception(
            "[Zuanfilm.Emulsion][calibration][vae_color_basis][heldout] FAILED samples=%d/%d batches=%d/%d "
            "encode_calls=%d returned=%d failed=%d fallback_batches=%d fallback_single_calls=%d "
            "encode_policy_splits=%d encode_policy_single_calls=%d encode_policy_reason=%s.",
            heldout_diagnostics["samples_completed"], heldout_diagnostics["samples_requested"],
            heldout_diagnostics["batches_completed"], heldout_diagnostics["batches_attempted"],
            heldout_diagnostics["encode_calls_attempted"], heldout_diagnostics["encode_calls_returned"],
            heldout_diagnostics["encode_calls_failed"], heldout_diagnostics["fallback_batches"],
            heldout_diagnostics["fallback_single_calls"], heldout_diagnostics["encode_policy_splits"],
            heldout_diagnostics["encode_policy_single_calls"], heldout_diagnostics["encode_policy_reason"] or "none",
        )
        raise
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis][heldout] COMPLETE samples=%d/%d batches=%d/%d "
        "encode_calls=%d returned=%d failed=%d fallback_batches=%d fallback_single_calls=%d "
        "encode_policy_splits=%d encode_policy_single_calls=%d encode_policy_reason=%s.",
        heldout_diagnostics["samples_completed"], heldout_diagnostics["samples_requested"],
        heldout_diagnostics["batches_completed"], heldout_diagnostics["batches_attempted"],
        heldout_diagnostics["encode_calls_attempted"], heldout_diagnostics["encode_calls_returned"],
        heldout_diagnostics["encode_calls_failed"], heldout_diagnostics["fallback_batches"],
        heldout_diagnostics["fallback_single_calls"], heldout_diagnostics["encode_policy_splits"],
        heldout_diagnostics["encode_policy_single_calls"], heldout_diagnostics["encode_policy_reason"] or "none",
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis][heldout] TIMING elapsed_ms=%.3f.",
        (time.perf_counter() - heldout_started) * 1000.0,
    )
    emit_calibration_rain(log, "COLOR BASIS / PROFILE FIT", seed=fingerprint)
    actual_encode_calls = train_diagnostics["encode_calls_attempted"] + heldout_diagnostics["encode_calls_attempted"]
    policy_single_calls = train_diagnostics["encode_policy_single_calls"] + heldout_diagnostics["encode_policy_single_calls"]
    policy_splits = train_diagnostics["encode_policy_splits"] + heldout_diagnostics["encode_policy_splits"]
    policy_extra_calls = max(0, policy_single_calls - policy_splits)
    unexpected_fallback_batches = train_diagnostics["fallback_batches"] + heldout_diagnostics["fallback_batches"]
    unexpected_fallback_single_calls = train_diagnostics["fallback_single_calls"] + heldout_diagnostics["fallback_single_calls"]
    extra_due_to_unexpected_fallback = max(
        0, actual_encode_calls - expected_primary_encode_calls - policy_extra_calls
    )
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis] ENCODE_CALL_TOTAL actual=%d expected_primary=%d "
        "policy_splits=%d policy_single_calls=%d policy_extra_calls=%d unexpected_fallback_batches=%d "
        "unexpected_fallback_single_calls=%d extra_due_to_unexpected_fallback=%d.",
        actual_encode_calls, expected_primary_encode_calls, policy_splits, policy_single_calls,
        policy_extra_calls, unexpected_fallback_batches, unexpected_fallback_single_calls,
        extra_due_to_unexpected_fallback,
    )

    # Infer latent channels from the patch-size-one feature width.
    latent_channels = int(train[1].shape[1])
    subprofiles = {
        patch_size: _fit_compensation_subprofile(
            train[patch_size], heldout[patch_size],
            patch_size=patch_size,
            latent_channels=latent_channels,
            fingerprint=fingerprint,
            sample_count=sample_count,
            image_size=image_size,
        )
        for patch_size in patch_sizes
    }

    canonical = subprofiles[2]
    profile = LCSProfile(
        basis=canonical.basis,
        mean=canonical.mean,
        anchor_lcs=canonical.anchor_lcs,
        explained_variance=canonical.explained_variance,
        chroma_reference_radius=canonical.chroma_reference_radius,
        latent_channels=latent_channels,
        patch_size=PATCH_SIZE,
        vae_fingerprint=fingerprint,
        sample_count=int(sample_count),
        image_size=int(image_size),
        heldout_color_reconstruction_error=canonical.heldout_color_reconstruction_error,
        calibration_method="solid_color_pca_v1+heldout_hsv_v1",
    )
    bundle = LCSCompensationProfile(
        profiles=subprofiles,
        vae_fingerprint=fingerprint,
        latent_channels=latent_channels,
        sample_count=int(sample_count),
        image_size=int(image_size),
    )
    bundle.validate(expected_fingerprint=fingerprint, expected_channels=latent_channels)
    # One public LCS_PROFILE contract carries the canonical film/sharpness
    # basis and all geometry-specific Anti-AI LCS bases internally.
    object.__setattr__(profile, "compensation_profile", bundle)
    profile.validate()
    log.info(
        "[Zuanfilm.Emulsion][calibration][vae_color_basis] PROFILE_READY fingerprint=%s channels=%d "
        "canonical_basis_shape=%s patch_sizes=%s heldout_projection_residual=%.6f "
        "metric_scope=3d_projection_only orthogonal_residual_policy=preserved_not_reconstructed elapsed_ms=%.3f.",
        fingerprint, latent_channels, tuple(canonical.basis.shape), list(patch_sizes),
        canonical.heldout_color_reconstruction_error, (time.perf_counter() - started) * 1000.0,
    )

    try:
        hue_diag = hue_calibration_diagnostics(canonical.anchor_lcs)
        log.info(
            "[Zuanfilm.Emulsion] Hue-anchor diagnostics: cyclic_order_valid=%s, gap_range=%.1f°..%.1f°, anchor_radius_ratio=%.3f.",
            hue_diag["cyclic_order_valid"], hue_diag["minimum_anchor_gap_degrees"],
            hue_diag["maximum_anchor_gap_degrees"], hue_diag["anchor_radius_ratio"],
        )
    except (ValueError, RuntimeError) as hue_error:
        log.warning("[Zuanfilm.Emulsion] Hue-anchor diagnostics unavailable: %s", hue_error)

    log.info(
        "[Zuanfilm.Emulsion] VAE compensation spaces calibrated: fingerprint=%s, channels=%d, patch_sizes=%s, image_size=%d.",
        fingerprint, latent_channels, list(patch_sizes), image_size,
    )
    for patch_size, subprofile in subprofiles.items():
        if subprofile.heldout_color_reconstruction_error > 0.25:
            log.warning(
                "[Zuanfilm.Emulsion] 3D LCS projection residual for %dx%d compensation windows is %.3f; "
                "this is not a decoded-image error and the orthogonal source residual remains preserved.",
                patch_size, patch_size, subprofile.heldout_color_reconstruction_error,
            )
    return profile
