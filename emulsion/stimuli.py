# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Deterministic production OKLCH V2 calibration stimuli.

This module contains only the fixed stimulus manifest required by the production
calibration engine. Cross-VAE comparison, protocol research and report generation
are intentionally outside this production module.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from typing import Any, Iterable

DEFAULT_SEED = 20261207
OKLCH_HOLDOUT_COUNT = 128

@dataclass(frozen=True)
class Stimulus:
    stimulus_id: str
    group: str
    role: str
    rgb: tuple[float, float, float]
    oklch_l: float
    oklch_c: float | None
    oklch_h_deg: float | None
    chroma_fraction: float | None
    hsv_h: float | None = None
    hsv_s: float | None = None
    hsv_v: float | None = None

    def manifest(self) -> dict[str, Any]:
        item = asdict(self)
        item["rgb"] = [round(float(v), 10) for v in self.rgb]
        return item

def _linear_to_srgb(value: float) -> float:
    value = max(0.0, min(1.0, value))
    return 12.92 * value if value <= 0.0031308 else 1.055 * (value ** (1.0 / 2.4)) - 0.055

def _oklch_to_linear_srgb(lightness: float, chroma: float, hue_deg: float) -> tuple[float, float, float]:
    angle = math.radians(hue_deg)
    a = chroma * math.cos(angle)
    b = chroma * math.sin(angle)
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    return (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )

def oklch_to_srgb(lightness: float, chroma: float, hue_deg: float) -> tuple[float, float, float]:
    """Convert an in-gamut OKLCH D65 colour to encoded sRGB."""
    linear = _oklch_to_linear_srgb(float(lightness), float(chroma), float(hue_deg))
    if any(v < -2e-7 or v > 1.0 + 2e-7 for v in linear):
        raise ValueError("Requested OKLCH colour is outside sRGB gamut.")
    # Clamp only numerical boundary noise after gamut membership is established.
    return tuple(_linear_to_srgb(max(0.0, min(1.0, v))) for v in linear)

def srgb_to_oklab_lightness(rgb: Iterable[float]) -> float:
    """Return OKLab L from encoded sRGB, used for the HSV bicone control."""
    channels = []
    for c in rgb:
        c = max(0.0, min(1.0, float(c)))
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = l ** (1 / 3), m ** (1 / 3), s ** (1 / 3)
    return 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_

def max_srgb_chroma(lightness: float, hue_deg: float, iterations: int = 28) -> float:
    """Find the sRGB gamut boundary by binary search along constant OKLCH L/H."""
    low, high = 0.0, 0.5
    for _ in range(iterations):
        mid = (low + high) * 0.5
        linear = _oklch_to_linear_srgb(lightness, mid, hue_deg)
        if all(-1e-9 <= v <= 1.0 + 1e-9 for v in linear):
            low = mid
        else:
            high = mid
    return low

def _key(rgb: Iterable[float]) -> tuple[float, float, float]:
    return tuple(round(float(v), 9) for v in rgb)  # type: ignore[return-value]

def _stimulus(stimulus_id: str, group: str, role: str, rgb, *, l=None, c=None, h=None, fraction=None, hsv_h=None, hsv_s=None, hsv_v=None) -> Stimulus:
    rgb = tuple(float(v) for v in rgb)
    return Stimulus(
        stimulus_id=stimulus_id,
        group=group,
        role=role,
        rgb=rgb,
        oklch_l=float(l if l is not None else srgb_to_oklab_lightness(rgb)),
        oklch_c=None if c is None else float(c),
        oklch_h_deg=None if h is None else float(h % 360.0),
        chroma_fraction=None if fraction is None else float(fraction),
        hsv_h=None if hsv_h is None else float(hsv_h),
        hsv_s=None if hsv_s is None else float(hsv_s),
        hsv_v=None if hsv_v is None else float(hsv_v),
    )

def _halton(index: int, base: int) -> float:
    result, fraction = 0.0, 1.0 / base
    while index:
        result += fraction * (index % base)
        index //= base
        fraction /= base
    return result

def build_oklch_v2_stimuli(seed: int = DEFAULT_SEED) -> tuple[list[Stimulus], list[Stimulus]]:
    """Return exactly 512 unique training and 128 disjoint holdout stimuli."""
    training: list[Stimulus] = []

    # 384 chromatic colours: 8 L strata x 24 hue positions x 2 C/Cmax levels.
    for li in range(8):
        lightness = (li + 0.5) / 8.0
        for hi in range(24):
            hue = hi * 15.0
            cmax = max_srgb_chroma(lightness, hue)
            for ci, fraction in enumerate((0.35, 0.75)):
                c = fraction * cmax
                training.append(_stimulus(
                    f"oklch_chroma_L{li:02d}_H{hi:02d}_C{ci}", "chromatic", "stratified_chromatic",
                    oklch_to_srgb(lightness, c, hue), l=lightness, c=c, h=hue, fraction=fraction,
                ))

    # 64 neutral ramp samples, deliberately excluding the two endpoint anchors.
    for i in range(64):
        lightness = (i + 1) / 65.0
        gray = oklch_to_srgb(lightness, 0.0, 0.0)
        training.append(_stimulus(f"oklch_neutral_{i:03d}", "neutral", "neutral_ramp", gray, l=lightness, c=0.0, h=0.0, fraction=0.0))

    # Eight geometric anchors in the same semantic anchor order used by LCS_PROFILE.
    anchors = (
        ("red", (1.0, 0.0, 0.0)),
        ("blue", (0.0, 0.0, 1.0)),
        ("green", (0.0, 1.0, 0.0)),
        ("magenta", (1.0, 0.0, 1.0)),
        ("cyan", (0.0, 1.0, 1.0)),
        ("yellow", (1.0, 1.0, 0.0)),
        ("black", (0.0, 0.0, 0.0)),
        ("white", (1.0, 1.0, 1.0)),
    )
    for name, rgb in anchors:
        training.append(_stimulus(f"anchor_{name}", "extra", f"anchor_{name}", rgb))

    # 28 near-boundary stimuli: 7 lightnesses x 4 offset hues at 95% of Cmax.
    boundary_l = (0.10, 0.23, 0.36, 0.50, 0.64, 0.77, 0.90)
    boundary_h = (7.5, 97.5, 187.5, 277.5)
    for li, lightness in enumerate(boundary_l):
        for hi, hue in enumerate(boundary_h):
            cmax = max_srgb_chroma(lightness, hue)
            c = 0.95 * cmax
            training.append(_stimulus(
                f"oklch_boundary_L{li}_H{hi}", "extra", "near_gamut_boundary",
                oklch_to_srgb(lightness, c, hue), l=lightness, c=c, h=hue, fraction=0.95,
            ))

    # 28 deterministic low-discrepancy points; seed selects a reproducible offset.
    occupied = {_key(s.rgb) for s in training}
    accepted = 0
    index = 1 + (int(seed) % 4096)
    while accepted < 28:
        u_l, u_h, u_c = _halton(index, 2), _halton(index, 3), _halton(index, 5)
        index += 1
        lightness = 0.08 + 0.84 * u_l
        hue = 360.0 * u_h
        fraction = 0.15 + 0.75 * u_c
        cmax = max_srgb_chroma(lightness, hue)
        c = fraction * cmax
        rgb = oklch_to_srgb(lightness, c, hue)
        if _key(rgb) in occupied:
            continue
        occupied.add(_key(rgb))
        training.append(_stimulus(
            f"oklch_spacefill_{accepted:02d}", "extra", "halton_space_filling",
            rgb, l=lightness, c=c, h=hue, fraction=fraction,
        ))
        accepted += 1

    if len(training) != 512 or len({_key(s.rgb) for s in training}) != 512:
        raise RuntimeError("OKLCH V2 training set failed its 512-sample uniqueness invariant.")

    holdout: list[Stimulus] = []
    for li in range(8):
        lightness = (li + 1) / 9.0
        for hi in range(8):
            hue = 11.25 + hi * 45.0
            cmax = max_srgb_chroma(lightness, hue)
            for ci, fraction in enumerate((0.20, 0.65)):
                c = fraction * cmax
                rgb = oklch_to_srgb(lightness, c, hue)
                holdout.append(_stimulus(
                    f"oklch_holdout_L{li:02d}_H{hi:02d}_C{ci}", "holdout", "independent_oklch_holdout",
                    rgb, l=lightness, c=c, h=hue, fraction=fraction,
                ))
    train_keys = {_key(s.rgb) for s in training}
    holdout_keys = {_key(s.rgb) for s in holdout}
    if len(holdout) != OKLCH_HOLDOUT_COUNT or len(holdout_keys) != OKLCH_HOLDOUT_COUNT or train_keys & holdout_keys:
        raise RuntimeError("OKLCH V2 holdout is not 128 unique stimuli disjoint from training.")
    return training, holdout

__all__ = ["Stimulus", "build_oklch_v2_stimuli", "oklch_to_srgb", "max_srgb_chroma"]
