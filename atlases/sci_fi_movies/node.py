# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Sci-Fi Movies Atlas node."""
from __future__ import annotations
from pathlib import Path

from ..base import AtlasCollectionNode


class SciFiMovies(AtlasCollectionNode):
    """Select one of 150 high-variation science-fiction LCS interpretations."""

    COLLECTION_DIR = Path(__file__).resolve().parent
    DISPLAY_NAME = "Sci-Fi Movies"
    EXPECTED_COUNT = 150
    RETURN_TYPES = ("LCS_DESC",)
    RETURN_NAMES = ("Film Atlas",)
    FUNCTION = "emit"
    CATEGORY = "Zuanfilm/Emulsion/Atlases"


NODE_CLASS_MAPPINGS = {"ZuanfilmSciFiMovies": SciFiMovies}
NODE_DISPLAY_NAME_MAPPINGS = {"ZuanfilmSciFiMovies": "Sci-Fi Movies"}
