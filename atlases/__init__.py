# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Built-in descriptor Atlas collections for Zuanfilm Emulsion."""
from __future__ import annotations

from .top_color_movie_films.node import NODE_CLASS_MAPPINGS as _TOP_COLOR_CLASS_MAPPINGS
from .top_color_movie_films.node import NODE_DISPLAY_NAME_MAPPINGS as _TOP_COLOR_DISPLAY_MAPPINGS
from .nineties_movie_films.node import NODE_CLASS_MAPPINGS as _NINETIES_CLASS_MAPPINGS
from .nineties_movie_films.node import NODE_DISPLAY_NAME_MAPPINGS as _NINETIES_DISPLAY_MAPPINGS
from .top_horror_movies.node import NODE_CLASS_MAPPINGS as _HORROR_CLASS_MAPPINGS
from .top_horror_movies.node import NODE_DISPLAY_NAME_MAPPINGS as _HORROR_DISPLAY_MAPPINGS
from .top_action_movies.node import NODE_CLASS_MAPPINGS as _ACTION_CLASS_MAPPINGS
from .top_action_movies.node import NODE_DISPLAY_NAME_MAPPINGS as _ACTION_DISPLAY_MAPPINGS
from .sci_fi_movies.node import NODE_CLASS_MAPPINGS as _SCI_FI_CLASS_MAPPINGS
from .sci_fi_movies.node import NODE_DISPLAY_NAME_MAPPINGS as _SCI_FI_DISPLAY_MAPPINGS
from .switch import NODE_CLASS_MAPPINGS as _SWITCH_CLASS_MAPPINGS
from .switch import NODE_DISPLAY_NAME_MAPPINGS as _SWITCH_DISPLAY_MAPPINGS

NODE_CLASS_MAPPINGS = {**_TOP_COLOR_CLASS_MAPPINGS, **_NINETIES_CLASS_MAPPINGS, **_HORROR_CLASS_MAPPINGS, **_ACTION_CLASS_MAPPINGS, **_SCI_FI_CLASS_MAPPINGS, **_SWITCH_CLASS_MAPPINGS}
NODE_DISPLAY_NAME_MAPPINGS = {**_TOP_COLOR_DISPLAY_MAPPINGS, **_NINETIES_DISPLAY_MAPPINGS, **_HORROR_DISPLAY_MAPPINGS, **_ACTION_DISPLAY_MAPPINGS, **_SCI_FI_DISPLAY_MAPPINGS, **_SWITCH_DISPLAY_MAPPINGS}

if len(NODE_CLASS_MAPPINGS) != len(NODE_DISPLAY_NAME_MAPPINGS):
    raise RuntimeError("Atlas node class/display-name registrations are inconsistent.")

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
