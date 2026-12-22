# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Generic, versioned LCS color-response descriptors for Atlas interoperability.

The descriptor stores normalized response data only. It never embeds a VAE
basis, latent vector, model-specific timestep table, or optical kernel.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .film_response import parse_film_response_curve
from .hue import HUE_RESPONSE_SCHEMA, parse_hue_response

LCS_DESC_SCHEMA = "LCS_DESC@1.1.0"
PREVIOUS_LCS_DESC_SCHEMA = "LCS_DESC@1.0.0"
SUPPORTED_LCS_DESC_SCHEMAS = {LCS_DESC_SCHEMA, PREVIOUS_LCS_DESC_SCHEMA}
LCS_DESC_TYPE = "LCS_DESC"
LCS_DESC_COORDINATES = "LCS_PROFILE_RELATIVE_HUE@1.0.0"
SUPPORTED_CATEGORIES = {
    "film_emulsion", "cinema_look", "photography_look",
    "lighting_look", "creative_color",
}
EVIDENCE_CLASSES = {"measured", "reconstructed", "interpreted", "original", "approximate"}
_ID_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,127}$")
_DESC_DIR = Path(__file__).resolve().parents[1] / "presets" / "lcs_desc"


@dataclass(frozen=True)
class LCSDescriptor:
    """Portable color-response descriptor consumable by independent Atlases.

    Tone/chroma curves use normalized LCS lightness and chroma gain. Optional
    hue grids use semantic hue turns derived from the connected LCS_PROFILE's
    own six chromatic anchors. No VAE-specific basis is stored here.
    """

    id: str
    name: str
    category: str
    description: str
    tags: tuple[str, ...]
    tone_response: Any
    chroma_response: Any
    global_temperature: float
    global_tint: float
    hue_response: Any | None
    evidence_class: str
    evidence: dict[str, Any]
    compatibility: dict[str, Any]
    metadata: dict[str, Any]
    links: dict[str, Any]
    descriptor_version: str = "1.0.0"
    sort_order: int = 9999
    schema: str = LCS_DESC_SCHEMA

    def validate(self) -> None:
        if self.schema not in SUPPORTED_LCS_DESC_SCHEMAS:
            raise ValueError(
                f"Unsupported LCS descriptor schema {self.schema!r}; "
                f"supported schemas are {sorted(SUPPORTED_LCS_DESC_SCHEMAS)}."
            )
        if not _ID_RE.fullmatch(self.id):
            raise ValueError(f"Invalid LCS descriptor id {self.id!r}.")
        if not self.name.strip():
            raise ValueError("LCS descriptor name cannot be empty.")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", self.descriptor_version):
            raise ValueError("LCS descriptor identity.version must be a semantic version string.")
        if self.category not in SUPPORTED_CATEGORIES:
            raise ValueError(f"Unsupported LCS descriptor category {self.category!r}.")
        if self.evidence_class not in EVIDENCE_CLASSES:
            raise ValueError(f"Unsupported descriptor evidence class {self.evidence_class!r}.")
        if not isinstance(self.evidence, dict) or not isinstance(self.compatibility, dict):
            raise ValueError("Descriptor evidence and compatibility must be objects.")
        required = set(self.compatibility.get("required_capabilities", []))
        if "lcs3d" not in required:
            raise ValueError("Every LCS_DESC requires the lcs3d capability.")
        if self.compatibility.get("vae_fingerprint_bound") is not False:
            raise ValueError("LCS_DESC must explicitly set vae_fingerprint_bound to false.")
        if self.compatibility.get("model_specific_values_embedded") is not False:
            raise ValueError("LCS_DESC must explicitly set model_specific_values_embedded to false.")
        if not isinstance(self.evidence.get("sources", []), list):
            raise ValueError("evidence.sources must be an array.")
        if not isinstance(self.evidence.get("validation", {}), dict):
            raise ValueError("evidence.validation must be an object.")
        if not math.isfinite(float(self.global_temperature)) or not -1.0 <= self.global_temperature <= 1.0:
            raise ValueError("Descriptor global_temperature must be finite and within [-1, 1].")
        if not math.isfinite(float(self.global_tint)) or not -1.0 <= self.global_tint <= 1.0:
            raise ValueError("Descriptor global_tint must be finite and within [-1, 1].")
        if self.schema == PREVIOUS_LCS_DESC_SCHEMA and abs(float(self.global_tint)) > 1e-8:
            raise ValueError("LCS_DESC@1.0.0 cannot encode global_tint; use LCS_DESC@1.1.0.")
        if self.tone_response.mode != "mapping":
            raise ValueError("Descriptor tone_response must be a normalized lightness mapping.")
        if self.chroma_response.mode != "gain":
            raise ValueError("Descriptor chroma_response must be a normalized chroma gain.")
        if not isinstance(self.metadata, dict) or not isinstance(self.links, dict):
            raise ValueError("Descriptor metadata and links must be objects.")
        optical_ids = self.links.get("optical_descriptors", [])
        if not isinstance(optical_ids, list) or not all(isinstance(x, str) and x for x in optical_ids):
            raise ValueError("links.optical_descriptors must be an array of non-empty descriptor ids.")
        if self.hue_response is not None:
            self.hue_response.validate()
            if self.schema == LCS_DESC_SCHEMA and self.hue_response.schema != HUE_RESPONSE_SCHEMA:
                raise ValueError("LCS_DESC@1.1.0 hue_response must use LCS_HUE_RESPONSE@1.1.0.")
            if self.schema == PREVIOUS_LCS_DESC_SCHEMA and self.hue_response.schema == HUE_RESPONSE_SCHEMA:
                raise ValueError("LCS_DESC@1.0.0 cannot contain LCS_HUE_RESPONSE@1.1.0.")
            required = set(self.compatibility.get("required_capabilities", []))
            if "valid_six_anchor_hue_ring" not in required:
                raise ValueError("Hue-aware descriptors must require valid_six_anchor_hue_ring capability.")

    def to_mapping(self) -> dict[str, Any]:
        """Return the public JSON-compatible LCS_DESC payload.

        ComfyUI Atlas nodes exchange this mapping rather than this package's
        Python dataclass, keeping the contract independent of Zuanfilm.Emulsion internals.
        """
        def curve_payload(curve):
            return {
                "interpolation": curve.interpolation,
                "points": [[float(x), float(y)] for x, y in zip(curve.x, curve.y)],
            }

        response: dict[str, Any] = {
            "tone_response": curve_payload(self.tone_response),
            "chroma_response": curve_payload(self.chroma_response),
            "global_temperature": float(self.global_temperature),
        }
        if self.schema == LCS_DESC_SCHEMA:
            response["global_tint"] = float(self.global_tint)
        if self.hue_response is not None:
            hue = self.hue_response
            response["hue_response"] = {
                "schema": hue.schema,
                "enabled": bool(hue.enabled),
                "hue_order": ["red", "yellow", "green", "cyan", "blue", "magenta"],
                "interpolation": "periodic_pchip_lightness_linear",
                "lightness_anchors": list(hue.lightness_anchors),
                "tone_offset": [list(row) for row in hue.tone_offset],
                "hue_shift": [list(row) for row in hue.hue_shift],
                "chroma_gain": [list(row) for row in hue.chroma_gain],
                "temperature_bias": [list(row) for row in hue.temperature_bias],
                "neutral_protection": {
                    "fade_start": float(hue.neutral_fade_start),
                    "fade_end": float(hue.neutral_fade_end),
                },
                "skin_protection": {
                    "enabled": bool(hue.skin_protection_enabled),
                    "hue_center": float(hue.skin_hue_center),
                    "half_width": float(hue.skin_hue_half_width),
                    "strength": float(hue.skin_protection_strength),
                },
                "channel_interaction": {
                    "enabled": bool(hue.channel_interaction_enabled),
                    "matrix": [list(row) for row in hue.channel_interaction_matrix]
                    if hue.channel_interaction_matrix else [[1.0 if i == j else 0.0 for j in range(6)] for i in range(6)],
                },
            }
            if hue.schema == HUE_RESPONSE_SCHEMA:
                response["hue_response"]["tint_bias"] = [list(row) for row in hue.tint_bias]
        return {
            "schema": self.schema,
            "identity": {
                "id": self.id, "name": self.name, "category": self.category,
                "version": self.descriptor_version, "sort_order": int(self.sort_order),
            },
            "description": self.description,
            "tags": list(self.tags),
            "coordinate_system": LCS_DESC_COORDINATES,
            "compatibility": dict(self.compatibility),
            "response": response,
            "evidence": dict(self.evidence),
            "metadata": dict(self.metadata),
            "links": dict(self.links),
        }

    def to_film_stock_preset(self):
        """Adapt an LCS_DESC response to the shared latent color evaluator.

        Portable descriptor metadata carries only an optional, look-specific
        lower response ceiling. The shared runtime applies the global 2x limit
        consistently to Film Emulsions, built-in Atlases and external descriptors.
        """
        from .emulsions import EMULSION_SCHEMA, EMULSION_SCHEMA_HUE, FilmStockPreset

        declared_max_strength = float(self.metadata.get("max_strength", 4.0))
        if not math.isfinite(declared_max_strength) or not 0.0 < declared_max_strength <= 4.0:
            raise ValueError("LCS_DESC metadata.max_strength must be finite and within (0, 4].")

        legacy_id = str(self.metadata.get("legacy_id", self.id.rsplit(".", 1)[-1]))
        film_family = str(self.metadata.get("film_family", self.category))
        stock_speed = str(self.metadata.get("stock_speed", "n/a"))
        basis = tuple(str(x) for x in self.tags)
        provenance = {
            "kind": self.evidence_class,
            "evidence": dict(self.evidence),
            "compatibility": dict(self.compatibility),
            "not_measured_stock_profile": self.evidence_class != "measured",
            "lcs_desc_schema": self.schema,
        }
        preset = FilmStockPreset(
            id=legacy_id,
            name=self.name,
            film_family=film_family,
            stock_speed=stock_speed,
            description=self.description,
            # LCS_DESC owns the color-response curves; interactive grading
            # refinements remain consumer/evaluator controls, not descriptor data.
            parameters={
                "contrast": 1.0,
                "brightness": 0.0,
                "saturation": 1.0,
                "temperature": float(self.global_temperature),
            },
            global_tint=float(self.global_tint),
            tone_response=self.tone_response,
            saturation_response=self.chroma_response,
            approximation_basis=basis,
            provenance=provenance,
            hue_response=self.hue_response,
            schema=EMULSION_SCHEMA_HUE if self.hue_response is not None else EMULSION_SCHEMA,
            max_strength=declared_max_strength,
        )
        preset.validate()
        return preset

    def summary(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "evidence_class": self.evidence_class,
            "required_capabilities": list(self.compatibility.get("required_capabilities", [])),
            "has_hue_response": self.hue_response is not None and self.hue_response.enabled,
            "linked_optical_descriptors": list(self.links.get("optical_descriptors", [])),
        }


def parse_lcs_descriptor(data: dict[str, Any]) -> LCSDescriptor:
    """Parse and strictly validate LCS_DESC@1.0.0 and @1.1.0 mappings."""
    actual = data.get("schema") if isinstance(data, dict) else type(data).__name__
    if not isinstance(data, dict) or actual not in SUPPORTED_LCS_DESC_SCHEMAS:
        raise ValueError(
            f"Unsupported LCS descriptor schema {actual!r}; "
            f"supported schemas are {sorted(SUPPORTED_LCS_DESC_SCHEMAS)}."
        )
    identity = data.get("identity", {})
    evidence = data.get("evidence", {})
    response = data.get("response", {})
    compatibility = data.get("compatibility", {})
    if not all(isinstance(x, dict) for x in (identity, evidence, response, compatibility)):
        raise ValueError("LCS descriptor identity, evidence, response and compatibility must be objects.")
    if data.get("coordinate_system") != LCS_DESC_COORDINATES:
        raise ValueError(f"LCS descriptor coordinate_system must be {LCS_DESC_COORDINATES!r}.")
    required = compatibility.get("required_capabilities")
    if not isinstance(required, list) or not all(isinstance(x, str) and x for x in required):
        raise ValueError("compatibility.required_capabilities must be an array of non-empty strings.")
    tags = data.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(x, str) for x in tags):
        raise ValueError("LCS descriptor tags must be an array of strings.")
    metadata = data.get("metadata", {})
    links = data.get("links", {})
    if not isinstance(metadata, dict) or not isinstance(links, dict):
        raise ValueError("LCS descriptor metadata and links must be objects.")
    # Descriptor data describes the look itself. Contrast/brightness/saturation
    # sliders are evaluator controls and deliberately do not belong to LCS_DESC.
    allowed_top_level = {
        "schema", "identity", "description", "tags", "coordinate_system",
        "compatibility", "response", "evidence", "metadata", "links",
    }
    unexpected = set(data) - allowed_top_level
    if unexpected:
        raise ValueError(f"Unexpected LCS_DESC top-level fields: {sorted(unexpected)}.")
    allowed_response_keys = {"tone_response", "chroma_response", "global_temperature", "hue_response"}
    if actual == LCS_DESC_SCHEMA:
        allowed_response_keys.add("global_tint")
        if "global_tint" not in response:
            raise ValueError("LCS_DESC@1.1.0 response requires global_tint.")
    unexpected_response = set(response) - allowed_response_keys
    if unexpected_response:
        raise ValueError(f"Unexpected LCS descriptor response fields: {sorted(unexpected_response)}.")
    response_hue = response.get("hue_response")
    hue_response = parse_hue_response(response_hue) if response_hue is not None else None
    tone = parse_film_response_curve(response.get("tone_response"), mode="mapping")
    chroma = parse_film_response_curve(response.get("chroma_response"), mode="gain")
    result = LCSDescriptor(
        id=str(identity.get("id", "")),
        name=str(identity.get("name", "")),
        category=str(identity.get("category", "")),
        description=str(data.get("description", "")),
        tags=tuple(tags),
        tone_response=tone,
        chroma_response=chroma,
        global_temperature=float(response.get("global_temperature", 0.0)),
        global_tint=float(response.get("global_tint", 0.0)),
        hue_response=hue_response,
        evidence_class=str(evidence.get("class", "")),
        evidence=dict(evidence),
        compatibility=dict(compatibility),
        metadata=dict(metadata),
        links=dict(links),
        descriptor_version=str(identity.get("version", "1.0.0")),
        sort_order=int(identity.get("sort_order", 9999)),
        schema=str(data["schema"]),
    )
    result.validate()
    return result


def list_lcs_descriptors(category: str | None = None) -> list[tuple[int, str, str, str]]:
    """Return (sort_order, id, name, category) for all valid descriptors."""
    rows: list[tuple[int, str, str, str]] = []
    if not _DESC_DIR.is_dir():
        return rows
    for path in _DESC_DIR.rglob("*.json"):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            descriptor = parse_lcs_descriptor(raw)
            if category is None or descriptor.category == category:
                rows.append((descriptor.sort_order, descriptor.id, descriptor.name, descriptor.category))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return sorted(rows, key=lambda row: (row[0], row[2].casefold()))


def load_lcs_descriptor(descriptor_id: str) -> LCSDescriptor:
    if not isinstance(descriptor_id, str) or not _ID_RE.fullmatch(descriptor_id):
        raise ValueError("LCS descriptor must be selected by a valid stable id.")
    for path in _DESC_DIR.rglob(f"{descriptor_id}.json"):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"LCS descriptor {descriptor_id!r} contains invalid JSON.") from exc
        descriptor = parse_lcs_descriptor(raw)
        if descriptor.id != descriptor_id:
            continue
        return descriptor
    raise ValueError(f"Unknown LCS descriptor {descriptor_id!r}.")


def descriptor_display_label(descriptor_id: str) -> str:
    descriptor = load_lcs_descriptor(descriptor_id)
    category = descriptor.category.replace("_", " ").title()
    base = f"[{category}] {descriptor.name}"
    duplicates = [
        row for row in list_lcs_descriptors(descriptor.category)
        if row[2] == descriptor.name
    ]
    return f"{base} ({descriptor.id})" if len(duplicates) > 1 else base


def list_lcs_descriptor_labels() -> list[str]:
    """Return category-qualified, collision-safe labels for ComfyUI dropdowns."""
    return [descriptor_display_label(descriptor_id) for _, descriptor_id, _, _ in list_lcs_descriptors()]


def resolve_lcs_descriptor_id(selection: str) -> str:
    if not isinstance(selection, str):
        raise ValueError("LCS descriptor selection must be text.")
    rows = list_lcs_descriptors()
    id_matches = [descriptor_id for _, descriptor_id, _, _ in rows if selection == descriptor_id]
    if len(id_matches) == 1:
        return id_matches[0]
    label_matches = [descriptor_id for _, descriptor_id, _, _ in rows if selection == descriptor_display_label(descriptor_id)]
    if len(label_matches) == 1:
        return label_matches[0]
    name_matches = [descriptor_id for _, descriptor_id, name, _ in rows if selection == name]
    if len(name_matches) == 1:
        return name_matches[0]
    if len(name_matches) > 1:
        raise ValueError(f"LCS descriptor name {selection!r} is ambiguous; use its category-qualified label or stable id.")
    raise ValueError(f"Unknown LCS descriptor selection {selection!r}.")
