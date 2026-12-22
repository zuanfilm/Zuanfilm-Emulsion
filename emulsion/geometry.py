# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Public compensation-space choices and normalization helpers."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CompensationGeometry:
    key: str
    label: str
    patch_size: int
    stride: int
    legacy_embedded_path: bool = False


GEOMETRIES = (
    # The H3 host-tested soft-local geometry is the default for new workflows.
    CompensationGeometry("1x1_stride1", "1×1 / stride 1", 1, 1),
    CompensationGeometry("legacy_2x2_stride2", "Legacy 2×2 / stride 2", 2, 2, True),
    CompensationGeometry("overlap_2x2_stride1", "2×2 / stride 1", 2, 1),
    CompensationGeometry("3x3_stride3", "3×3 / stride 3", 3, 3),
    CompensationGeometry("3x3_stride2", "3×3 / stride 2", 3, 2),
    CompensationGeometry("3x3_stride1", "3×3 / stride 1", 3, 1),
    CompensationGeometry("4x4_stride2", "4×4 / stride 2", 4, 2),
)
DEFAULT_GEOMETRY_KEY = "1x1_stride1"

GEOMETRY_BY_KEY = {item.key: item for item in GEOMETRIES}
GEOMETRY_BY_LABEL = {item.label: item for item in GEOMETRIES}
LEGACY_ALIASES = {
    "nonoverlap_2x2": "legacy_2x2_stride2",
    "overlap_2x2_stride1": "overlap_2x2_stride1",
}


def resolve_compensation_geometry(value: str) -> CompensationGeometry:
    value = str(value)
    value = LEGACY_ALIASES.get(value, value)
    if value in GEOMETRY_BY_LABEL:
        return GEOMETRY_BY_LABEL[value]
    if value in GEOMETRY_BY_KEY:
        return GEOMETRY_BY_KEY[value]
    raise ValueError(
        f"Unsupported antiAI_space {value!r}. Choose one of: "
        + ", ".join(item.label for item in GEOMETRIES)
        + "."
    )


def legacy_key_for_geometry(value: str) -> str:
    """Map a visible selection back to the old workflow widget values."""
    geometry = resolve_compensation_geometry(value)
    if geometry.key == "legacy_2x2_stride2":
        return "nonoverlap_2x2"
    if geometry.key == "overlap_2x2_stride1":
        return "overlap_2x2_stride1"
    return geometry.key
