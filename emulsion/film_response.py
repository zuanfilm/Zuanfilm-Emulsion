# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Shape-preserving response curves used by film-emulsion descriptors."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import torch


class CurveFormatError(ValueError):
    """Invalid serialized film-emulsion response curve."""


@dataclass(frozen=True)
class FilmResponseCurve:
    """Preset response curve for latent lightness or chroma gain.

    ``mode='mapping'`` maps input lightness to output lightness.  ``mode='gain'``
    returns a lightness-dependent chroma multiplier.  PCHIP interpolation is
    shape-preserving and avoids overshoot around the toe, shoulder, and local
    saturation extrema.
    """

    x: tuple[float, ...]
    y: tuple[float, ...]
    mode: str
    interpolation: str = "pchip"

    @property
    def is_identity(self) -> bool:
        if self.mode == "mapping":
            return all(abs(px - py) <= 1e-8 for px, py in zip(self.x, self.y))
        return all(abs(py - 1.0) <= 1e-8 for py in self.y)

    def evaluate(self, values: torch.Tensor) -> torch.Tensor:
        if self.is_identity:
            return values if self.mode == "mapping" else torch.ones_like(values)
        dtype = values.dtype if values.is_floating_point() else torch.float32
        v = values.to(dtype=dtype)
        x = torch.tensor(self.x, device=v.device, dtype=dtype)
        y = torch.tensor(self.y, device=v.device, dtype=dtype)

        if self.interpolation == "linear" or len(self.x) == 2:
            idx = torch.searchsorted(x, v.contiguous(), right=True) - 1
            idx = idx.clamp(0, len(self.x) - 2)
            x0, x1 = x[idx], x[idx + 1]
            y0, y1 = y[idx], y[idx + 1]
            result = y0 + (v - x0) * ((y1 - y0) / (x1 - x0))
        elif self.interpolation == "pchip":
            tangents = _pchip_tangents(x, y)
            idx = (torch.searchsorted(x, v.contiguous(), right=True) - 1).clamp(0, len(self.x) - 2)
            x0, x1 = x[idx], x[idx + 1]
            y0, y1 = y[idx], y[idx + 1]
            h = x1 - x0
            t = (v - x0) / h
            t2, t3 = t.square(), t.square() * t
            h00 = 2.0 * t3 - 3.0 * t2 + 1.0
            h10 = t3 - 2.0 * t2 + t
            h01 = -2.0 * t3 + 3.0 * t2
            h11 = t3 - t2
            result = h00 * y0 + h10 * h * tangents[idx] + h01 * y1 + h11 * h * tangents[idx + 1]
            # Shape preservation per segment, including non-monotone gain curves.
            result = torch.maximum(torch.minimum(result, torch.maximum(y0, y1)), torch.minimum(y0, y1))
            left = y[0] + tangents[0] * (v - x[0])
            right = y[-1] + tangents[-1] * (v - x[-1])
            result = torch.where(v < x[0], left, torch.where(v > x[-1], right, result))
        else:
            raise CurveFormatError(f"Unsupported film response interpolation {self.interpolation!r}.")

        if self.mode == "gain":
            result = result.clamp(0.0, 2.0)
        return result


def _pchip_tangents(x: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
    """Fritsch-Carlson/PCHIP derivatives for shape-preserving cubic Hermite curves."""
    h = x[1:] - x[:-1]
    delta = (y[1:] - y[:-1]) / h
    tangent = torch.zeros_like(y)
    if y.numel() == 2:
        tangent[:] = delta[0]
        return tangent

    for index in range(1, y.numel() - 1):
        d0, d1 = delta[index - 1], delta[index]
        if float((d0 * d1).item()) <= 0.0:
            tangent[index] = 0.0
        else:
            h0, h1 = h[index - 1], h[index]
            w1 = 2.0 * h1 + h0
            w2 = h1 + 2.0 * h0
            tangent[index] = (w1 + w2) / (w1 / d0 + w2 / d1)

    # One-sided endpoint estimates with the standard 3*secant limiter.
    first = ((2.0 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
    if float((first * delta[0]).item()) <= 0.0:
        first = torch.zeros_like(first)
    elif float(delta[0].item() * delta[1].item()) < 0.0 and float(first.abs().item()) > 3.0 * float(delta[0].abs().item()):
        first = 3.0 * delta[0]
    last = ((2.0 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
    if float((last * delta[-1]).item()) <= 0.0:
        last = torch.zeros_like(last)
    elif float(delta[-1].item() * delta[-2].item()) < 0.0 and float(last.abs().item()) > 3.0 * float(delta[-1].abs().item()):
        last = 3.0 * delta[-1]
    tangent[0] = first
    tangent[-1] = last
    return tangent


def parse_film_response_curve(data: dict[str, Any], mode: str) -> FilmResponseCurve:
    """Validate and parse an emulsion response curve from a preset JSON object."""
    if mode not in {"mapping", "gain"}:
        raise CurveFormatError(f"Unsupported film response mode {mode!r}.")
    if not isinstance(data, dict):
        raise CurveFormatError(f"Film {mode} response must be an object.")
    interpolation = str(data.get("interpolation", "pchip")).lower()
    if interpolation not in {"pchip", "linear"}:
        raise CurveFormatError("Film response interpolation must be 'pchip' or 'linear'.")
    raw_points = data.get("points")
    if not isinstance(raw_points, list) or not 3 <= len(raw_points) <= 64:
        raise CurveFormatError("Film response requires between 3 and 64 control points.")

    points: list[tuple[float, float]] = []
    for index, point in enumerate(raw_points):
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise CurveFormatError(f"Film response point {index} must be [x, y].")
        px, py = float(point[0]), float(point[1])
        if not math.isfinite(px) or not math.isfinite(py):
            raise CurveFormatError(f"Film response point {index} contains NaN or infinity.")
        if not 0.0 <= px <= 1.0:
            raise CurveFormatError(f"Film response point {index} x must be within [0, 1].")
        if mode == "mapping" and not 0.0 <= py <= 1.0:
            raise CurveFormatError(f"Tone response point {index} y must be within [0, 1].")
        if mode == "gain" and not 0.0 <= py <= 2.0:
            raise CurveFormatError(f"Saturation response point {index} y must be within [0, 2].")
        points.append((px, py))

    points.sort(key=lambda item: item[0])
    if abs(points[0][0]) > 1e-8 or abs(points[-1][0] - 1.0) > 1e-8:
        raise CurveFormatError("Film response curves must include x=0 and x=1 endpoints.")
    for left, right in zip(points, points[1:]):
        if right[0] - left[0] <= 1e-7:
            raise CurveFormatError("Film response x coordinates must be unique and increasing.")
    if mode == "mapping" and any(right[1] < left[1] - 1e-8 for left, right in zip(points, points[1:])):
        raise CurveFormatError("Film tone response must be non-decreasing to avoid tonal inversions.")

    return FilmResponseCurve(
        x=tuple(point[0] for point in points),
        y=tuple(point[1] for point in points),
        mode=mode,
        interpolation=interpolation,
    )
