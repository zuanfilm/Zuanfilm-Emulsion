# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""VAE-calibrated circular hue geometry and smooth film hue responses.

Hue is defined by the six calibrated chromatic anchors in semantic order:
red -> yellow -> green -> cyan -> blue -> magenta -> red.
The physical angles are measured from each profile's anchor geometry; they are
not assumed to be equally spaced in the latent color plane.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import torch

HUE_RESPONSE_SCHEMA = "LCS_HUE_RESPONSE@1.1.0"
PREVIOUS_HUE_RESPONSE_SCHEMA = "LCS_HUE_RESPONSE@1.0.0"
LEGACY_HUE_RESPONSE_SCHEMA = "LCS_FILM_HUE_RESPONSE@1.0.0"
SUPPORTED_HUE_RESPONSE_SCHEMAS = {HUE_RESPONSE_SCHEMA, PREVIOUS_HUE_RESPONSE_SCHEMA, LEGACY_HUE_RESPONSE_SCHEMA}
HUE_ORDER = ("red", "yellow", "green", "cyan", "blue", "magenta")
# LCS_PROFILE anchor order is [red, blue, green, magenta, cyan, yellow, black, white].
_HUE_ANCHOR_INDICES = (0, 5, 2, 4, 1, 3)
_TWO_PI = 2.0 * math.pi


@dataclass(frozen=True)
class HueGeometry:
    """Profile-derived mapping between LCS chroma-plane angles and hue turns."""

    e1: torch.Tensor                         # [3], red direction
    e2: torch.Tensor                         # [3], calibrated positive hue direction
    anchor_angles: torch.Tensor              # [7], unwrapped [red .. magenta .. red+2pi]
    diagnostics: dict[str, Any]

    @property
    def valid(self) -> bool:
        return bool(self.diagnostics.get("cyclic_order_valid", False))

    def hue_from_chroma(self, chroma: torch.Tensor) -> torch.Tensor:
        """Map a chroma vector to normalized semantic hue turns in [0, 1)."""
        c1 = (chroma * self.e1.to(device=chroma.device, dtype=chroma.dtype)).sum(dim=-1)
        c2 = (chroma * self.e2.to(device=chroma.device, dtype=chroma.dtype)).sum(dim=-1)
        angle = torch.remainder(torch.atan2(c2, c1), _TWO_PI)
        anchors = self.anchor_angles.to(device=angle.device, dtype=angle.dtype)
        # Six cyclic intervals; anchor_angles[0] is red=0 and [-1] is red+2pi.
        index = torch.bucketize(angle.contiguous(), anchors[1:-1].contiguous())
        left = anchors[index]
        right = anchors[index + 1]
        fraction = ((angle - left) / (right - left).clamp_min(1e-8)).clamp(0.0, 1.0)
        return (index.to(angle.dtype) + fraction) / 6.0

    def angle_from_hue(self, hue: torch.Tensor) -> torch.Tensor:
        """Map semantic hue turns back to the profile's physical chroma angle."""
        h = torch.remainder(hue, 1.0)
        scaled = h * 6.0
        index = torch.floor(scaled).to(torch.long).clamp(0, 5)
        fraction = scaled - index.to(scaled.dtype)
        anchors = self.anchor_angles.to(device=h.device, dtype=h.dtype)
        left, right = anchors[index], anchors[index + 1]
        return left + fraction * (right - left)


def build_hue_geometry(anchor_lcs: torch.Tensor) -> HueGeometry:
    """Build and diagnose the six-anchor circular hue map for an LCS profile.

    The two possible orientations of the chroma plane are tested. The
    orientation that preserves the intended semantic color order with the
    smallest maximum arc is selected. A poor/degenerate ordering is reported
    but not silently repaired; hue-aware presets reject invalid geometry.
    """
    anchors = torch.as_tensor(anchor_lcs, dtype=torch.float64, device="cpu")
    if anchors.shape != (8, 3) or not torch.isfinite(anchors).all():
        raise ValueError("Hue calibration requires eight finite LCS anchors with shape [8, 3].")

    black, white = anchors[6], anchors[7]
    axis = white - black
    axis_norm = axis.norm()
    if float(axis_norm) <= 1e-10:
        raise ValueError("LCS black/white anchors do not define a usable hue lightness axis.")
    axis_unit = axis / axis_norm

    chromatic = anchors[list(_HUE_ANCHOR_INDICES)]
    anchor_l = ((chromatic - black) * axis).sum(dim=-1) / axis.square().sum().clamp_min(1e-12)
    neutral = black + anchor_l[:, None] * axis
    chromas = chromatic - neutral
    radii = chromas.norm(dim=-1)
    if float(radii.min()) <= 1e-8:
        raise ValueError("At least one chromatic LCS anchor is degenerate; hue is undefined.")

    e1 = chromas[0] / radii[0]
    e2_base = torch.linalg.cross(axis_unit, e1)
    e2_norm = e2_base.norm()
    if float(e2_norm) <= 1e-10:
        raise ValueError("Cannot construct an orthogonal LCS chroma-plane frame.")
    e2_base = e2_base / e2_norm

    candidates = []
    for sign in (1.0, -1.0):
        e2 = e2_base * sign
        angles = torch.remainder(torch.atan2(chromas @ e2, chromas @ e1), _TWO_PI)
        # Anchor order is R, Y, G, C, B, M. Every forward gap must be positive.
        gaps = torch.remainder(torch.roll(angles, shifts=-1, dims=0) - angles, _TWO_PI)
        candidates.append((float(gaps.max()), -float(gaps.min()), e2, angles, gaps))
    _, _, e2, angles, gaps = min(candidates, key=lambda item: (item[0], item[1]))

    # The red anchor is the angular origin by construction. Rebuild a strictly
    # increasing unwrapped sequence from measured inter-anchor arcs.
    angles = torch.remainder(angles - angles[0], _TWO_PI)
    gaps = torch.remainder(torch.roll(angles, shifts=-1, dims=0) - angles, _TWO_PI)
    unwrapped = torch.cat((torch.zeros(1, dtype=torch.float64), torch.cumsum(gaps[:-1], dim=0), torch.tensor([_TWO_PI], dtype=torch.float64)))
    gap_degrees = gaps * (180.0 / math.pi)
    min_gap = float(gap_degrees.min())
    max_gap = float(gap_degrees.max())
    # A 5-degree minimum rejects nearly coincident anchors; a 175-degree
    # maximum rejects an implausibly collapsed/ambiguous semantic wheel.
    cyclic_valid = min_gap >= 5.0 and max_gap <= 175.0
    radius_ratio = float((radii.min() / radii.max().clamp_min(1e-12)).item())
    diagnostics = {
        "hue_order": list(HUE_ORDER),
        "cyclic_order_valid": cyclic_valid,
        "minimum_anchor_gap_degrees": min_gap,
        "maximum_anchor_gap_degrees": max_gap,
        "mean_anchor_gap_degrees": float(gap_degrees.mean()),
        "anchor_gap_std_degrees": float(gap_degrees.std(unbiased=False)),
        "minimum_chroma_anchor_radius": float(radii.min()),
        "maximum_chroma_anchor_radius": float(radii.max()),
        "anchor_radius_ratio": radius_ratio,
    }
    return HueGeometry(
        e1=e1.to(torch.float32),
        e2=e2.to(torch.float32),
        anchor_angles=unwrapped.to(torch.float32),
        diagnostics=diagnostics,
    )


def _finite_table(name: str, values: Any, rows: int, columns: int, minimum: float, maximum: float) -> tuple[tuple[float, ...], ...]:
    if not isinstance(values, list) or len(values) != rows:
        raise ValueError(f"Hue response {name} must contain exactly {rows} hue rows.")
    result = []
    for row_index, row in enumerate(values):
        if not isinstance(row, list) or len(row) != columns:
            raise ValueError(f"Hue response {name}[{row_index}] must contain {columns} lightness values.")
        converted = tuple(float(value) for value in row)
        if not all(math.isfinite(value) and minimum <= value <= maximum for value in converted):
            raise ValueError(f"Hue response {name}[{row_index}] values must be finite and within [{minimum}, {maximum}].")
        result.append(converted)
    return tuple(result)


@dataclass(frozen=True)
class HueResponseGrid:
    """Periodic PCHIP hue response with linear interpolation over lightness."""

    lightness_anchors: tuple[float, ...]
    tone_offset: tuple[tuple[float, ...], ...]   # normalized lightness delta
    hue_shift: tuple[tuple[float, ...], ...]     # canonical hue turns
    chroma_gain: tuple[tuple[float, ...], ...]   # multiplicative
    temperature_bias: tuple[tuple[float, ...], ...]  # warm/cool axis displacement
    tint_bias: tuple[tuple[float, ...], ...]          # green/magenta axis displacement
    enabled: bool = True
    neutral_fade_start: float = 0.02
    neutral_fade_end: float = 0.12
    skin_protection_enabled: bool = False
    skin_hue_center: float = 0.10
    skin_hue_half_width: float = 0.085
    skin_protection_strength: float = 0.60
    channel_interaction_enabled: bool = False
    channel_interaction_matrix: tuple[tuple[float, ...], ...] = ()
    schema: str = HUE_RESPONSE_SCHEMA

    @property
    def is_identity(self) -> bool:
        if any(abs(v) > 1e-8 for row in self.tone_offset for v in row):
            return False
        if any(abs(v) > 1e-8 for row in self.hue_shift for v in row):
            return False
        if any(abs(v - 1.0) > 1e-8 for row in self.chroma_gain for v in row):
            return False
        if any(abs(v) > 1e-8 for row in self.temperature_bias for v in row):
            return False
        if any(abs(v) > 1e-8 for row in self.tint_bias for v in row):
            return False
        return True

    def validate(self) -> None:
        if self.schema not in SUPPORTED_HUE_RESPONSE_SCHEMAS:
            raise ValueError(f"Unsupported hue-response schema {self.schema!r}.")
        if not isinstance(self.enabled, bool):
            raise ValueError("Hue response enabled must be boolean.")
        if len(self.lightness_anchors) < 3 or len(self.lightness_anchors) > 16:
            raise ValueError("Hue response needs 3–16 lightness anchors.")
        if any(not math.isfinite(v) or not 0.0 <= v <= 1.0 for v in self.lightness_anchors):
            raise ValueError("Hue-response lightness anchors must be finite and within [0, 1].")
        if abs(self.lightness_anchors[0]) > 1e-8 or abs(self.lightness_anchors[-1] - 1.0) > 1e-8:
            raise ValueError("Hue-response lightness anchors must include 0 and 1 endpoints.")
        if any(b - a <= 1e-7 for a, b in zip(self.lightness_anchors, self.lightness_anchors[1:])):
            raise ValueError("Hue-response lightness anchors must be strictly increasing.")
        columns = len(self.lightness_anchors)
        for name, table, lo, hi in (
            ("tone_offset", self.tone_offset, -0.10, 0.10),
            ("hue_shift", self.hue_shift, -0.08, 0.08),
            ("chroma_gain", self.chroma_gain, 0.5, 1.5),
            ("temperature_bias", self.temperature_bias, -0.10, 0.10),
            ("tint_bias", self.tint_bias, -0.10, 0.10),
        ):
            if len(table) != 6 or any(len(row) != columns for row in table):
                raise ValueError(f"Hue response {name} must have shape [6, {columns}].")
            if any(not math.isfinite(float(v)) or not lo <= float(v) <= hi for row in table for v in row):
                raise ValueError(f"Hue response {name} values must be within [{lo}, {hi}].")
        if not (0.0 <= self.neutral_fade_start < self.neutral_fade_end <= 2.0):
            raise ValueError("Neutral protection requires 0 <= fade_start < fade_end <= 2.")
        if not 0.0 <= self.skin_hue_center < 1.0:
            raise ValueError("Skin protection hue center must be in [0, 1).")
        if not 0.005 <= self.skin_hue_half_width <= 0.5:
            raise ValueError("Skin protection half-width must be within [0.005, 0.5].")
        if not 0.0 <= self.skin_protection_strength <= 1.0:
            raise ValueError("Skin protection strength must be within [0, 1].")
        if not isinstance(self.channel_interaction_enabled, bool):
            raise ValueError("channel_interaction.enabled must be a JSON boolean.")
        if self.channel_interaction_enabled:
            matrix = self.channel_interaction_matrix
            if len(matrix) != 6 or any(len(row) != 6 for row in matrix):
                raise ValueError("channel_interaction.matrix must have shape [6, 6].")
            if any(not math.isfinite(float(v)) or float(v) < 0.0 or float(v) > 1.0 for row in matrix for v in row):
                raise ValueError("channel_interaction.matrix values must be within [0, 1].")
            if any(abs(sum(row) - 1.0) > 1e-4 for row in matrix):
                raise ValueError("Every channel_interaction.matrix row must sum to 1.")

    def evaluate(self, lightness: torch.Tensor, hue: torch.Tensor) -> dict[str, torch.Tensor]:
        """Evaluate all four response grids at broadcast-compatible L and hue."""
        lightness, hue = torch.broadcast_tensors(lightness, hue)
        device, dtype = lightness.device, lightness.dtype
        anchors = torch.tensor(self.lightness_anchors, device=device, dtype=dtype)
        clamped_l = lightness.clamp(0.0, 1.0).reshape(-1)
        index = (torch.searchsorted(anchors, clamped_l.contiguous(), right=True) - 1).clamp(0, len(self.lightness_anchors) - 2)
        t = ((clamped_l - anchors[index]) / (anchors[index + 1] - anchors[index])).clamp(0.0, 1.0)
        result: dict[str, torch.Tensor] = {}
        hue_flat = torch.remainder(hue, 1.0).reshape(-1)
        for name in ("tone_offset", "hue_shift", "chroma_gain", "temperature_bias", "tint_bias"):
            table = torch.tensor(getattr(self, name), device=device, dtype=dtype)
            if self.channel_interaction_enabled:
                coupling = torch.tensor(self.channel_interaction_matrix, device=device, dtype=dtype)
                table = coupling @ table
            values = table[:, index] * (1.0 - t.unsqueeze(0)) + table[:, index + 1] * t.unsqueeze(0)
            values = values.transpose(0, 1).reshape(*lightness.shape, 6)
            result[name] = _periodic_pchip(values, hue_flat.reshape(lightness.shape))
        return result

    def neutral_weight(self, normalized_chroma: torch.Tensor) -> torch.Tensor:
        """Smoothly fade hue-dependent behavior near the neutral axis."""
        t = ((normalized_chroma - self.neutral_fade_start) / (self.neutral_fade_end - self.neutral_fade_start)).clamp(0.0, 1.0)
        return t.square() * (3.0 - 2.0 * t)

    def skin_mask(self, hue: torch.Tensor) -> torch.Tensor:
        """Return a smooth [0, 1] skin-hue membership mask."""
        if not self.skin_protection_enabled:
            return torch.zeros_like(hue)
        distance = torch.remainder(hue - self.skin_hue_center + 0.5, 1.0) - 0.5
        distance = distance.abs()
        inner = self.skin_hue_half_width * 0.65
        outer = self.skin_hue_half_width
        edge = ((distance - inner) / max(outer - inner, 1e-8)).clamp(0.0, 1.0)
        return 1.0 - edge.square() * (3.0 - 2.0 * edge)

    def skin_weight(self, hue: torch.Tensor) -> torch.Tensor:
        """Return the remaining strength for positive hue-selective changes."""
        return 1.0 - self.skin_protection_strength * self.skin_mask(hue)

    def effect_weight(self, hue: torch.Tensor, normalized_chroma: torch.Tensor) -> torch.Tensor:
        """Weight hue rotation/tone/temperature edits by neutrality and skin protection."""
        hue, normalized_chroma = torch.broadcast_tensors(hue, normalized_chroma)
        return self.neutral_weight(normalized_chroma) * self.skin_weight(hue)


def _periodic_pchip(values: torch.Tensor, hue: torch.Tensor) -> torch.Tensor:
    """Periodic six-anchor shape-preserving cubic interpolation along hue."""
    hue = torch.remainder(hue, 1.0)
    scaled = hue * 6.0
    index = torch.floor(scaled).to(torch.long).clamp(0, 5)
    t = scaled - index.to(scaled.dtype)
    next_values = torch.roll(values, shifts=-1, dims=-1)
    previous_values = torch.roll(values, shifts=1, dims=-1)
    d_previous = (values - previous_values) * 6.0
    d_next = (next_values - values) * 6.0
    same_sign = d_previous * d_next > 0.0
    denominator = d_previous + d_next
    tangents = torch.where(
        same_sign,
        2.0 * d_previous * d_next / torch.where(denominator.abs() > 1e-12, denominator, torch.ones_like(denominator)),
        torch.zeros_like(values),
    )
    y0 = values.gather(-1, index.unsqueeze(-1)).squeeze(-1)
    y1 = next_values.gather(-1, index.unsqueeze(-1)).squeeze(-1)
    m0 = tangents.gather(-1, index.unsqueeze(-1)).squeeze(-1)
    m1 = torch.roll(tangents, shifts=-1, dims=-1).gather(-1, index.unsqueeze(-1)).squeeze(-1)
    t2, t3 = t.square(), t.square() * t
    h00 = 2.0 * t3 - 3.0 * t2 + 1.0
    h10 = t3 - 2.0 * t2 + t
    h01 = -2.0 * t3 + 3.0 * t2
    h11 = t3 - t2
    h = 1.0 / 6.0
    output = h00 * y0 + h10 * h * m0 + h01 * y1 + h11 * h * m1
    return torch.maximum(torch.minimum(output, torch.maximum(y0, y1)), torch.minimum(y0, y1))


def parse_hue_response(data: dict[str, Any] | None) -> HueResponseGrid | None:
    """Parse an optional versioned hue-response block from an LCS descriptor or legacy preset."""
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ValueError("Film preset hue_response must be an object.")
    if data.get("schema") not in SUPPORTED_HUE_RESPONSE_SCHEMAS:
        raise ValueError(f"Unsupported hue-response schema {data.get('schema')!r}.")
    if data.get("hue_order", list(HUE_ORDER)) != list(HUE_ORDER):
        raise ValueError(f"Hue response hue_order must be {list(HUE_ORDER)}.")
    lightness_anchors = tuple(float(v) for v in data.get("lightness_anchors", []))
    if len(lightness_anchors) < 3:
        raise ValueError("Hue response lightness_anchors must contain at least three values.")
    n = len(lightness_anchors)
    tone_offset = _finite_table("tone_offset", data.get("tone_offset"), 6, n, -0.10, 0.10)
    hue_shift = _finite_table("hue_shift", data.get("hue_shift"), 6, n, -0.08, 0.08)
    interpolation = str(data.get("interpolation", "periodic_pchip_lightness_linear"))
    if interpolation != "periodic_pchip_lightness_linear":
        raise ValueError("Hue response interpolation must be 'periodic_pchip_lightness_linear'.")
    chroma_gain = _finite_table("chroma_gain", data.get("chroma_gain"), 6, n, 0.5, 1.5)
    temperature_bias = _finite_table("temperature_bias", data.get("temperature_bias"), 6, n, -0.10, 0.10)
    hue_schema = data.get("schema")
    if hue_schema == HUE_RESPONSE_SCHEMA:
        if "tint_bias" not in data:
            raise ValueError("LCS_HUE_RESPONSE@1.1.0 requires tint_bias.")
        tint_bias = _finite_table("tint_bias", data.get("tint_bias"), 6, n, -0.10, 0.10)
    else:
        if "tint_bias" in data:
            raise ValueError("tint_bias requires LCS_HUE_RESPONSE@1.1.0.")
        tint_bias = tuple(tuple(0.0 for _ in range(n)) for _ in range(6))
    neutral = data.get("neutral_protection", {})
    skin = data.get("skin_protection", {})
    interaction = data.get("channel_interaction", {})
    if not isinstance(neutral, dict) or not isinstance(skin, dict) or not isinstance(interaction, dict):
        raise ValueError("Hue response neutral_protection, skin_protection and channel_interaction must be objects.")
    interaction_enabled = interaction.get("enabled", False)
    if not isinstance(interaction_enabled, bool):
        raise ValueError("channel_interaction.enabled must be a JSON boolean.")
    skin_enabled = skin.get("enabled", False)
    if not isinstance(skin_enabled, bool):
        raise ValueError("skin_protection.enabled must be a JSON boolean.")
    raw_matrix = interaction.get("matrix", [[1.0 if i == j else 0.0 for j in range(6)] for i in range(6)])
    matrix = _finite_table("channel_interaction.matrix", raw_matrix, 6, 6, 0.0, 1.0)
    enabled = data.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValueError("Hue response enabled must be a JSON boolean.")
    response = HueResponseGrid(
        lightness_anchors=lightness_anchors,
        tone_offset=tone_offset,
        hue_shift=hue_shift,
        chroma_gain=chroma_gain,
        temperature_bias=temperature_bias,
        tint_bias=tint_bias,
        enabled=enabled,
        neutral_fade_start=float(neutral.get("fade_start", 0.02)),
        neutral_fade_end=float(neutral.get("fade_end", 0.12)),
        skin_protection_enabled=skin_enabled,
        skin_hue_center=float(skin.get("hue_center", 0.10)),
        skin_hue_half_width=float(skin.get("half_width", 0.085)),
        skin_protection_strength=float(skin.get("strength", 0.60)),
        schema=str(hue_schema),
    )
    response.validate()
    return response


def hue_calibration_diagnostics(anchor_lcs: torch.Tensor) -> dict[str, Any]:
    """Public diagnostic helper used by calibration reports and tests."""
    return build_hue_geometry(anchor_lcs).diagnostics
