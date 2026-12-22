# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Normalized Zuanfilm Emulsion user-control mappings.

All directional grading widgets use a shared signed UI scale (-100..100).
Intensity widgets use (0..100). Their resolved values remain parameter-specific
so UI consistency never forces unrelated internal algorithms onto one scale.
"""
from __future__ import annotations

import math

CONTROL_SCALE_VERSION = 6
MAX_FILM_STRENGTH = 2.0
DEFAULT_FILM_STRENGTH_UI = 50.0
# v1-v4 use the original linear 0..2x mapping. v5 briefly expanded the
# domain to 0..4x; its saved values are migrated by the frontend to v6 while
# preserving responses up to 2x. Direct v5 callers are safely capped at 2x.
# v6 restores a single continuous global 0..2x range for every mode.
SUPPORTED_CONTROL_SCALE_VERSIONS = (1, 2, 3, 4, 5, CONTROL_SCALE_VERSION)

EXPOSURE_LIMIT = 0.30
TEMPERATURE_LIMIT = 0.25
TINT_LIMIT = 0.25
CONTRAST_MIN_GAIN = 0.50
CONTRAST_MAX_GAIN = 1.50
SATURATION_MIN_GAIN = 0.50
SATURATION_MAX_GAIN = 1.50
SOFT_FOCUS_MAX_STRENGTH = 10.0
TEXTURE_MAX_STRENGTH = 5.0


def _finite(value: float, name: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite.")
    return result


def _signed(value: float, name: str = "Control") -> float:
    result = _finite(value, name)
    if not -100.0 <= result <= 100.0:
        raise ValueError(f"{name} must be within [-100, 100].")
    return result


def _intensity(value: float, name: str = "Intensity") -> float:
    result = _finite(value, name)
    if not 0.0 <= result <= 100.0:
        raise ValueError(f"{name} must be within [0, 100].")
    return result


def signed_to_range(value: float, negative_limit: float, positive_limit: float, *, name: str = "Control") -> float:
    """Map -100..100 piecewise to the supplied asymmetric internal range."""
    value = _signed(value, name)
    if value < 0.0:
        return (value / 100.0) * abs(float(negative_limit))
    return (value / 100.0) * float(positive_limit)


def signed_to_gain(value: float, *, minimum: float = 0.5, neutral: float = 1.0,
                   maximum: float = 1.5, name: str = "Control") -> float:
    """Map a signed UI control to an asymmetric gain around its neutral value."""
    value = _signed(value, name)
    if value < 0.0:
        return neutral + (value / 100.0) * (neutral - minimum)
    return neutral + (value / 100.0) * (maximum - neutral)


def intensity_to_range(value: float, maximum: float, *, name: str = "Intensity") -> float:
    """Map 0..100 linearly to 0..maximum."""
    return (_intensity(value, name) / 100.0) * float(maximum)


def resolve_soft_focus_texture(*, soft_focus: float, texture: float) -> dict[str, float]:
    """Resolve the two independent non-negative latent-detail controls.

    Soft Focus retains the calibrated negative displacement domain, expressed
    here as a non-negative UI intensity (0..10 internally). Texture retains
    the existing positive frequency-enhancement domain (0..5 internally).
    Each control has its own exact-zero bypass and can be active with the other.
    """
    return {
        "soft_focus": intensity_to_range(
            soft_focus, SOFT_FOCUS_MAX_STRENGTH, name="Soft Focus"
        ),
        "texture": intensity_to_range(
            texture, TEXTURE_MAX_STRENGTH, name="Texture"
        ),
    }


def resolve_ui_controls(*, film_strength: float, contrast: float, exposure: float | None = None,
                        temperature: float, tint: float, saturation: float,
                        sharpness: float, anti_ai_lcs: float,
                        brightness: float | None = None,
                        control_scale_version: int = CONTROL_SCALE_VERSION) -> dict[str, float]:
    """Resolve normalized UI values into the calibrated runtime parameters.

    ``brightness`` is accepted as a legacy keyword for saved workflows and
    integrations. New workflows should use ``exposure``.
    """
    if exposure is None:
        exposure = 0.0 if brightness is None else brightness
    elif brightness is not None and abs(float(exposure)) <= 1e-12:
        # Old workflow payloads can carry only the former brightness widget.
        exposure = brightness
    if int(control_scale_version) not in SUPPORTED_CONTROL_SCALE_VERSIONS:
        raise ValueError(
            f"Unsupported LCS control scale version {control_scale_version}; "
            f"supported versions are {SUPPORTED_CONTROL_SCALE_VERSIONS}."
        )
    # v5 used the temporary 0..4x mapping. When a v5 graph is loaded, the
    # frontend migrates its widget value to v6 coordinates (doubling the UI
    # value up to 100) so responses <=2x remain equivalent. Direct Python v5
    # callers are capped at the new global maximum as a final safety boundary.
    if int(control_scale_version) == 5:
        legacy_strength = intensity_to_range(film_strength, 4.0, name="Film Strength")
        film_strength_value = min(legacy_strength, MAX_FILM_STRENGTH)
    else:
        film_strength_value = intensity_to_range(
            film_strength, MAX_FILM_STRENGTH, name="Film Strength"
        )
    return {
        "film_strength": film_strength_value,
        # v3 narrows global grading controls while keeping a linear, symmetric
        # response around the exact neutral value. This makes the normalized
        # widgets useful for fine photographic work without changing presets.
        "contrast": signed_to_gain(
            contrast, minimum=CONTRAST_MIN_GAIN, maximum=CONTRAST_MAX_GAIN, name="Contrast"
        ),
        "exposure": signed_to_range(exposure, EXPOSURE_LIMIT, EXPOSURE_LIMIT, name="Exposure"),
        "temperature": signed_to_range(temperature, TEMPERATURE_LIMIT, TEMPERATURE_LIMIT, name="Temperature"),
        "tint": signed_to_range(tint, TINT_LIMIT, TINT_LIMIT, name="Tint"),
        "saturation": signed_to_gain(
            saturation, minimum=SATURATION_MIN_GAIN, maximum=SATURATION_MAX_GAIN, name="Saturation"
        ),
        # Asymmetric headroom preserves the preferred negative soft-focus
        # response while retaining the existing positive endpoint.
        "sharpness": signed_to_range(sharpness, 10.0, 5.0, name="Sharpness"),
        "anti_ai_lcs": intensity_to_range(anti_ai_lcs, 1.0, name="Anti-AI"),
    }
