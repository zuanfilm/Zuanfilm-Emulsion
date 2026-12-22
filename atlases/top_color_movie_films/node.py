# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Top Color Movie Films Atlas node."""
from __future__ import annotations
from pathlib import Path

from ..base import AtlasCollectionNode


class TopColorMovieFilms(AtlasCollectionNode):
    """Select one of 100 curated movie-color interpretations as LCS_DESC."""

    COLLECTION_DIR = Path(__file__).resolve().parent
    DISPLAY_NAME = "Top Color Movie Films"
    EXPECTED_COUNT = 100
    RETURN_TYPES = ("LCS_DESC",)
    RETURN_NAMES = ("Film Atlas",)
    FUNCTION = "emit"
    CATEGORY = "Zuanfilm/Emulsion/Atlases"


NODE_CLASS_MAPPINGS = {"ZuanfilmTopColorMovieFilms": TopColorMovieFilms}
NODE_DISPLAY_NAME_MAPPINGS = {"ZuanfilmTopColorMovieFilms": "Top Color Movie Films"}
