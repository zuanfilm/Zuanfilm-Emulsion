# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Zuanfilm Atlas Switch: select one connected LCS_DESC without alteration.

The switch is a typed pass-through. It does not parse, normalize, merge,
copy, or rewrite an Atlas descriptor. Dynamic input_N sockets are managed by
the frontend; the flexible optional-input mapping lets ComfyUI resolve those
incrementally-created sockets during prompt validation and execution.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

_INPUT_KEY = re.compile(r"\binput_(\d+)\b", re.IGNORECASE)
log = logging.getLogger("Zuanfilm.Emulsion.AtlasSwitch")

_ATLAS_IDS = {
    "ZuanfilmTopColorMovieFilms": "top_color_movie_films",
    "ZuanfilmNinetiesMovieFilms": "nineties_movie_films",
    "ZuanfilmTopHorrorMovies": "top_horror_movies",
    "ZuanfilmTopActionMovies": "top_action_movies",
    "ZuanfilmSciFiMovies": "sci_fi_movies",
}


class DynamicAtlasInputDict(dict):
    """ComfyUI flexible-input mapping for incrementally-created Atlas sockets."""

    def __contains__(self, key: object) -> bool:
        if isinstance(key, str) and _INPUT_KEY.fullmatch(key):
            return True
        return super().__contains__(key)

    def __getitem__(self, key: str):
        try:
            return super().__getitem__(key)
        except KeyError:
            match = _INPUT_KEY.fullmatch(key) if isinstance(key, str) else None
            if match:
                index = match.group(1)
                return ("LCS_DESC", {
                    "forceInput": True,
                    "display_name": f"Atlas input {index}",
                    "tooltip": "Connect any Zuanfilm or external Atlas exposing the LCS_DESC contract.",
                })
            raise


class ZuanfilmAtlasSwitch:
    """Select one connected LCS_DESC source and forward its exact payload."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                # STRING is intentional: the set of legal values depends on the
                # current graph connections and cannot be enumerated statically
                # during ComfyUI prompt validation. The frontend replaces this
                # with a native combo populated from live connected Atlas nodes.
                "selected_atlas": ("STRING", {
                    "default": "input_1",
                    "multiline": False,
                    "display_name": "Selected Atlas",
                    "tooltip": "Choose one connected Atlas. Options come from live source-node titles.",
                }),
                # Hidden, serialized graph metadata is populated by the frontend.
                # Existing workflows receive safe defaults and remain routable.
                "selected_source_node_id": ("STRING", {"default": "", "hidden": True}),
                "selected_source_node_type": ("STRING", {"default": "", "hidden": True}),
                "selected_source_atlas_id": ("STRING", {"default": "", "hidden": True}),
                "switch_node_id": ("STRING", {"default": "", "hidden": True}),
                "switch_event_sequence": ("STRING", {"default": "[]", "hidden": True}),
            },
            "optional": DynamicAtlasInputDict({
                "input_1": ("LCS_DESC", {
                    "forceInput": True,
                    "display_name": "Atlas input 1",
                    "tooltip": "Connect a Zuanfilm or external LCS_DESC Atlas. Connecting this socket adds another input.",
                }),
            }),
        }

    @classmethod
    def VALIDATE_INPUTS(cls, input_types):
        # Dynamic Atlas labels are frontend-populated strings. Accept the
        # stable input_N suffix here and let execute() report stale selections.
        return True

    RETURN_TYPES = ("LCS_DESC",)
    RETURN_NAMES = ("Film Atlas",)
    FUNCTION = "execute"
    CATEGORY = "Zuanfilm/Emulsion/Atlases"

    @staticmethod
    def _selected_key(value: Any) -> str | None:
        matches = list(_INPUT_KEY.finditer(str(value or "")))
        if not matches:
            return None
        return f"input_{matches[-1].group(1)}"

    def execute(
        self,
        selected_atlas="input_1",
        selected_source_node_id="",
        switch_node_id="",
        selected_source_node_type="",
        selected_source_atlas_id="",
        switch_event_sequence="[]",
        **kwargs,
    ):
        selected_key = self._selected_key(selected_atlas)
        if selected_key is None:
            raise ValueError(
                "Zuanfilm Atlas Switch has no valid selection. Connect one or more LCS_DESC Atlases, then select a source."
            )

        descriptor = kwargs.get(selected_key)
        if descriptor is None:
            raise ValueError(
                f"Zuanfilm Atlas Switch selected {selected_key}, but that socket is not connected. Choose a connected Atlas source."
            )
        if not isinstance(descriptor, dict):
            raise TypeError(
                f"Zuanfilm Atlas Switch expected an LCS_DESC mapping at {selected_key}; received {type(descriptor).__name__}."
            )

        identity = descriptor.get("identity")
        identity = identity if isinstance(identity, dict) else {}
        selection_label = str(selected_atlas or selected_key)
        source_label = re.sub(r"\s*\(input_\d+\)\s*$", "", selection_label).strip()
        if not source_label or source_label == selected_key:
            source_label = str(identity.get("atlas_name") or identity.get("collection") or selected_key)

        connected_keys = sorted(
            [
                key for key, value in kwargs.items()
                if _INPUT_KEY.fullmatch(str(key)) and value is not None
            ],
            key=lambda item: int(_INPUT_KEY.fullmatch(item).group(1)),
        )
        selected_descriptor = {
            "id": identity.get("id"),
            "name": identity.get("name"),
            "category": identity.get("category"),
            "version": identity.get("version"),
            "sort_order": identity.get("sort_order"),
        }
        try:
            frontend_events = json.loads(str(switch_event_sequence or "[]"))
        except (TypeError, ValueError, json.JSONDecodeError):
            frontend_events = []
        if not isinstance(frontend_events, list):
            frontend_events = []
        source_node_type = str(selected_source_node_type or "") or None
        atlas_id = str(selected_source_atlas_id or "") or (
            _ATLAS_IDS.get(source_node_type, "") if source_node_type else ""
        ) or (
            re.sub(r"[^a-z0-9]+", "_", source_node_type.lower()).strip("_") if source_node_type else "external_atlas"
        )
        events = [
            dict(event) for event in frontend_events
            if isinstance(event, dict)
        ][-100:]
        now = datetime.now(timezone.utc).isoformat()
        events.append({
            "sequence": len(events) + 1,
            "event": "atlas_source_resolved",
            "selected_input": selected_key,
            "source_node_id": str(selected_source_node_id or "") or None,
            "source_node_type": source_node_type,
            "atlas_id": atlas_id,
            "source_label": source_label,
            "timestamp_utc": now,
        })
        events.append({
            "sequence": len(events) + 1,
            "event": "descriptor_forwarded",
            "descriptor_id": selected_descriptor.get("id"),
            "descriptor_name": selected_descriptor.get("name"),
            "atlas_id": atlas_id,
            "source_node_id": str(selected_source_node_id or "") or None,
            "source_node_type": source_node_type,
            "output_contract": "LCS_DESC",
            "pass_through": True,
            "descriptor_mutated": False,
            "timestamp_utc": now,
        })
        report = {
            "schema": "ZUANFILM_ATLAS_SWITCH_REPORT@1.0.0",
            "node": "Zuanfilm Atlas Switch",
            "switch_node_id": str(switch_node_id or "") or None,
            "status": "success",
            "selected_input": selected_key,
            "selected_source_node_id": str(selected_source_node_id or "") or None,
            "selected_source_node_type": source_node_type,
            "selected_atlas_id": atlas_id,
            "selected_source_label": source_label,
            "descriptor_schema": descriptor.get("schema"),
            "selected_descriptor": selected_descriptor,
            "connected_input_keys": connected_keys,
            "events": events,
            "pass_through": True,
            "descriptor_mutated": False,
            "output_contract": "LCS_DESC",
            "selection_semantics": "select_one_connected_descriptor; no parsing, copying, merging, normalization, or grading",
        }
        # Provenance is retained in the ComfyUI terminal log rather than exposed
        # as a second graph socket. The selected descriptor itself remains the
        # exact original object: no copy, normalization, or metadata injection.
        log.info(
            "[Zuanfilm.Emulsion][atlas_switch][report] %s",
            json.dumps(report, ensure_ascii=False, separators=(",", ":"), default=str),
        )
        return (descriptor,)


NODE_CLASS_MAPPINGS = {"ZuanfilmAtlasSwitch": ZuanfilmAtlasSwitch}
NODE_DISPLAY_NAME_MAPPINGS = {"ZuanfilmAtlasSwitch": "Zuanfilm Atlas Switch"}
