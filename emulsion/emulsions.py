# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Versioned film-emulsion preset contracts and JSON library loader."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .film_response import FilmResponseCurve, parse_film_response_curve
from .hue import HueResponseGrid, parse_hue_response
from .descriptors import list_lcs_descriptors, load_lcs_descriptor
from .controls import MAX_FILM_STRENGTH

EMULSION_SCHEMA = "LCS_FILM_EMULSION_PRESET@1.2.0"
EMULSION_SCHEMA_HUE = "LCS_FILM_EMULSION_PRESET@1.3.0"
SUPPORTED_EMULSION_SCHEMAS = {EMULSION_SCHEMA, EMULSION_SCHEMA_HUE}
EMULSION_TYPE = "LCS_FILM_EMULSION"
EMULSION_SELECTION_SCHEMA = "LCS_FILM_EMULSION@1.0.0"
_PRESET_DIR = Path(__file__).resolve().parents[1] / "presets" / "film_stocks"
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]{1,63}$")


@dataclass(frozen=True)
class FilmStockPreset:
    id: str
    name: str
    film_family: str
    stock_speed: str
    description: str
    parameters: dict[str, float]
    tone_response: FilmResponseCurve
    saturation_response: FilmResponseCurve
    approximation_basis: tuple[str, ...]
    provenance: dict[str, Any]
    hue_response: HueResponseGrid | None = None
    global_tint: float = 0.0
    schema: str = EMULSION_SCHEMA
    # Per-stock ceiling for the shared 0..4 experimental strength domain.
    # Most looks retain the full 4x range; selected radical profiles can cap
    # earlier without changing the global Film Strength control mapping.
    max_strength: float = 4.0

    def validate(self) -> None:
        if self.schema not in SUPPORTED_EMULSION_SCHEMAS:
            raise ValueError(f"Unsupported film preset schema {self.schema!r}.")
        if not math.isfinite(float(self.global_tint)) or not -1.0 <= self.global_tint <= 1.0:
            raise ValueError("Film preset global_tint must be finite and within [-1, 1].")
        if not math.isfinite(float(self.max_strength)) or not 0.0 < self.max_strength <= 4.0:
            raise ValueError("Film preset max_strength must be finite and within (0, 4].")
        if self.hue_response is not None:
            if self.schema != EMULSION_SCHEMA_HUE:
                raise ValueError("Hue-aware presets must use LCS_FILM_EMULSION_PRESET@1.3.0.")
            self.hue_response.validate()
        if not _ID_RE.fullmatch(self.id):
            raise ValueError(f"Invalid film preset id {self.id!r}.")
        if not self.name.strip():
            raise ValueError("Film preset name cannot be empty.")
        required = {"contrast", "brightness", "saturation", "temperature"}
        if set(self.parameters) != required:
            raise ValueError(f"Film preset parameters must be exactly {sorted(required)}.")
        p = self.parameters
        if not all(math.isfinite(float(v)) for v in p.values()):
            raise ValueError("Film preset parameters must all be finite.")
        if not 0.0 <= p["contrast"] <= 2.5:
            raise ValueError("Film preset contrast must be within [0, 2.5].")
        if not -0.5 <= p["brightness"] <= 0.5:
            raise ValueError("Film preset brightness must be within [-0.5, 0.5].")
        if not 0.0 <= p["saturation"] <= 2.0:
            raise ValueError("Film preset saturation must be within [0, 4].")
        if not -1.0 <= p["temperature"] <= 1.0:
            raise ValueError("Film preset temperature must be within [-1, 1].")
        if (abs(p["contrast"] - 1.0) > 1e-8 or abs(p["brightness"]) > 1e-8
                or abs(p["saturation"] - 1.0) > 1e-8):
            raise ValueError(
                "Preset schemas 1.2.0 and 1.3.0 require neutral preset-level contrast, brightness and saturation; "
                "use the Zuanfilm Emulsion node refinements instead."
            )
        if self.tone_response.mode != "mapping":
            raise ValueError("Film tone response must be a lightness mapping curve.")
        if self.saturation_response.mode != "gain":
            raise ValueError("Film saturation response must be a chroma-gain curve.")


@dataclass(frozen=True)
class FilmEmulsionSelection:
    preset: FilmStockPreset
    strength: float = 1.0
    type_name: str = EMULSION_TYPE
    schema: str = EMULSION_SELECTION_SCHEMA

    @property
    def effective_strength(self) -> float:
        """Clamp to both the shared 2x runtime maximum and any lower profile ceiling."""
        return min(
            float(self.strength), float(self.preset.max_strength), MAX_FILM_STRENGTH
        )

    def validate(self) -> None:
        self.preset.validate()
        if not math.isfinite(float(self.strength)) or not 0.0 <= self.strength <= 4.0:
            raise ValueError("Film emulsion strength must be finite and within [0, 4].")
        if self.type_name != EMULSION_TYPE:
            raise ValueError(f"Invalid film emulsion type {self.type_name!r}.")
        if self.schema != EMULSION_SELECTION_SCHEMA:
            raise ValueError(f"Unsupported film emulsion selection schema {self.schema!r}.")


def list_film_stocks() -> list[tuple[int, str, str]]:
    """Return the Neutral utility choice followed by available film emulsions.

    The bundled film library is sourced from canonical LCS_DESC descriptors.
    Neutral is a separate identity utility preset, while legacy preset files
    remain readable as a fallback for user and third-party extensions.
    """
    rows: list[tuple[int, str, str]] = []
    canonical_ids: set[str] = set()
    for sort_order, descriptor_id, name, category in list_lcs_descriptors():
        try:
            descriptor = load_lcs_descriptor(descriptor_id)
            if category != "film_emulsion" and descriptor.metadata.get("film_emulsion_selector") is not True:
                continue
            legacy_id = str(descriptor.metadata.get("legacy_id", descriptor.id.rsplit(".", 1)[-1]))
            rows.append((sort_order, legacy_id, name))
            canonical_ids.add(legacy_id)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    # Backward-compatible custom/third-party preset packs remain discoverable.
    # Bundled legacy duplicates are skipped because LCS_DESC is canonical.
    if _PRESET_DIR.is_dir():
        for path in _PRESET_DIR.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                preset_id = str(data["id"])
                if data.get("schema") in SUPPORTED_EMULSION_SCHEMAS and preset_id not in canonical_ids:
                    rows.append((int(data.get("sort_order", 9999)), preset_id, str(data["name"])))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return sorted(rows, key=lambda row: (row[0], row[2].casefold()))


def resolve_film_stock_id(selection: str) -> str:
    """Resolve a user-facing stock label or stable id to its preset id."""
    if not isinstance(selection, str):
        raise ValueError("Film stock selection must be text.")
    for _, preset_id, display_name in list_film_stocks():
        if selection == preset_id or selection == display_name:
            return preset_id
    raise ValueError(f"Unknown Zuanfilm.Emulsion stock selection {selection!r}.")


def load_film_stock(preset_id: str) -> FilmStockPreset:
    if not isinstance(preset_id, str) or not _ID_RE.fullmatch(preset_id):
        raise ValueError("Film stock must be selected by a valid preset id.")
    # Canonical bundled film library: LCS_DESC@1.1.0. The legacy FilmStockPreset
    # adapter is kept for existing Zuanfilm.Emulsion nodes and saved workflow semantics.
    for _, descriptor_id, _, category in list_lcs_descriptors():
        descriptor = load_lcs_descriptor(descriptor_id)
        if category != "film_emulsion" and descriptor.metadata.get("film_emulsion_selector") is not True:
            continue
        legacy_id = str(descriptor.metadata.get("legacy_id", descriptor.id.rsplit(".", 1)[-1]))
        if preset_id in {legacy_id, descriptor.id}:
            return descriptor.to_film_stock_preset()
    path = _PRESET_DIR / f"{preset_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Unknown Zuanfilm.Emulsion stock preset {preset_id!r}.") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Film preset {preset_id!r} contains invalid JSON.") from exc
    if data.get("schema") not in SUPPORTED_EMULSION_SCHEMAS:
        raise ValueError(f"Film preset {preset_id!r} has an unsupported schema.")
    preset = FilmStockPreset(
        id=data["id"], name=data["name"], film_family=data["film_family"],
        stock_speed=data["stock_speed"], description=data["description"],
        parameters={key: float(value) for key, value in data["parameters"].items()},
        tone_response=parse_film_response_curve(data["tone_response"], mode="mapping"),
        saturation_response=parse_film_response_curve(data["saturation_response"], mode="gain"),
        approximation_basis=tuple(data.get("approximation_basis", [])),
        provenance=dict(data.get("provenance", {})),
        hue_response=parse_hue_response(data.get("hue_response")),
        schema=data["schema"],
        max_strength=float(data.get("max_strength", 4.0)),
    )
    preset.validate()
    if preset.id != preset_id:
        raise ValueError("Film preset filename and internal id do not match.")
    return preset
