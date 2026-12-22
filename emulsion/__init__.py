# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Zuanfilm.Emulsion Control runtime."""
from .contracts import LCSProfile, PROFILE_SCHEMA
from .descriptors import (
    LCSDescriptor, LCS_DESC_SCHEMA, LCS_DESC_TYPE, LCS_DESC_COORDINATES, parse_lcs_descriptor, list_lcs_descriptors,
    list_lcs_descriptor_labels, load_lcs_descriptor, resolve_lcs_descriptor_id,
)
from .film_response import CurveFormatError, FilmResponseCurve, parse_film_response_curve
from .patches import patchify_latents, unpatchify_latents
from .transforms import apply_film_emulsion_to_latents, reconstruction_error
from .emulsions import EMULSION_SCHEMA, EMULSION_SELECTION_SCHEMA, FilmStockPreset, FilmEmulsionSelection, list_film_stocks, load_film_stock, resolve_film_stock_id
from .sharpness import LCSSharpnessProfile, TonalCompensationProfile, SHARPNESS_PROFILE_SCHEMA, TONAL_COMPENSATION_SCHEMA, calibrate_sharpness, apply_sharpness_to_latents

__all__ = [
    "LCSProfile",
    "PROFILE_SCHEMA",
    "LCSDescriptor",
    "LCS_DESC_SCHEMA",
    "LCS_DESC_TYPE",
    "LCS_DESC_COORDINATES",
    "parse_lcs_descriptor",
    "list_lcs_descriptors",
    "list_lcs_descriptor_labels",
    "load_lcs_descriptor",
    "resolve_lcs_descriptor_id",
    "CurveFormatError",
    "FilmResponseCurve",
    "parse_film_response_curve",
    "patchify_latents",
    "unpatchify_latents",
    "apply_film_emulsion_to_latents",
    "EMULSION_SCHEMA",
    "EMULSION_SELECTION_SCHEMA",
    "FilmStockPreset",
    "FilmEmulsionSelection",
    "list_film_stocks",
    "load_film_stock",
    "resolve_film_stock_id",
    "reconstruction_error",
    "LCSSharpnessProfile",
    "TonalCompensationProfile",
    "SHARPNESS_PROFILE_SCHEMA",
    "TONAL_COMPENSATION_SCHEMA",
    "calibrate_sharpness",
    "apply_sharpness_to_latents",
]
