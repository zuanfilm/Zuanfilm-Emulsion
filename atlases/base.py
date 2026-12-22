# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Shared implementation for built-in LCS_DESC Atlas collection nodes."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_.-]{1,127}$")


class AtlasCollectionNode:
    """Base class for a single curated LCS_DESC collection.

    Subclasses declare a collection directory, public display name and expected
    catalog size. Each collection remains data-only and VAE/model agnostic.
    """

    COLLECTION_DIR: Path
    DISPLAY_NAME: str
    EXPECTED_COUNT: int
    SELECTOR_LABEL: str = "film"
    DESCRIPTOR_SCHEMA: str = "LCS_DESC@1.1.0"
    CATEGORY: str = "Zuanfilm/Emulsion/Atlases"

    @classmethod
    def _catalog(cls) -> list[dict[str, Any]]:
        path = cls.COLLECTION_DIR / "catalog.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"{cls.DISPLAY_NAME} catalog could not be read: {exc}") from exc
        if not isinstance(data, list) or len(data) != cls.EXPECTED_COUNT:
            raise RuntimeError(f"{cls.DISPLAY_NAME} expected exactly {cls.EXPECTED_COUNT} catalog entries.")
        ids: set[str] = set()
        labels: set[str] = set()
        files: set[str] = set()
        for index, item in enumerate(data, start=1):
            if not isinstance(item, dict):
                raise RuntimeError(f"{cls.DISPLAY_NAME} catalog entry {index} must be an object.")
            entry_id, label, filename = item.get("id"), item.get("label"), item.get("file")
            if not isinstance(entry_id, str) or not _ID_PATTERN.fullmatch(entry_id):
                raise RuntimeError(f"{cls.DISPLAY_NAME} catalog entry {index} has an invalid descriptor id.")
            if not isinstance(label, str) or not label.strip():
                raise RuntimeError(f"{cls.DISPLAY_NAME} catalog entry {index} has an empty label.")
            if not isinstance(filename, str) or Path(filename).name != filename or not filename.endswith(".json"):
                raise RuntimeError(f"{cls.DISPLAY_NAME} catalog entry {index} has an unsafe preset filename.")
            if entry_id in ids or label in labels or filename in files:
                raise RuntimeError(f"{cls.DISPLAY_NAME} catalog entry {index} duplicates an id, label or filename.")
            ids.add(entry_id)
            labels.add(label)
            files.add(filename)
        return data

    @classmethod
    def INPUT_TYPES(cls):
        items = cls._catalog()
        return {"required": {cls.SELECTOR_LABEL: ([item["label"] for item in items], {
            "default": items[0]["label"],
            "tooltip": (
                f"Choose a curated {cls.DISPLAY_NAME} reference. The output is a portable "
                f"{cls.DESCRIPTOR_SCHEMA} mapping, not an original studio LUT or frame-exact grade."
            ),
        })}}

    def emit(self, **kwargs):
        selected_label = kwargs.get(self.SELECTOR_LABEL)
        selected = next((item for item in self._catalog() if item["label"] == selected_label), None)
        if selected is None:
            raise ValueError(f"Unknown {self.DISPLAY_NAME} selection: {selected_label!r}")
        preset_dir = (self.COLLECTION_DIR / "presets").resolve()
        path = (preset_dir / selected["file"]).resolve()
        if preset_dir not in path.parents:
            raise ValueError(f"{self.DISPLAY_NAME} preset path escaped the collection directory.")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"{self.DISPLAY_NAME} preset {selected['id']!r} could not be read: {exc}") from exc
        if not isinstance(payload, dict) or payload.get("schema") != self.DESCRIPTOR_SCHEMA:
            raise ValueError(f"{self.DISPLAY_NAME} preset {selected['id']!r} is not a {self.DESCRIPTOR_SCHEMA} mapping.")
        identity = payload.get("identity")
        if not isinstance(identity, dict) or identity.get("id") != selected["id"]:
            raise ValueError(f"{self.DISPLAY_NAME} catalog/preset identity mismatch for {selected['id']!r}.")
        return (payload,)

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        selected_label = kwargs.get(cls.SELECTOR_LABEL)
        selected = next((item for item in cls._catalog() if item["label"] == selected_label), None)
        if selected is None:
            return float("nan")
        path = cls.COLLECTION_DIR / "presets" / selected["file"]
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return float("nan")
