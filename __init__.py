# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Zuanfilm Emulsion — VAE-calibrated grading and built-in look Atlases."""

from .emulsion.version import __version__

from .nodes import NODE_CLASS_MAPPINGS as _CORE_NODE_CLASS_MAPPINGS
from .nodes import NODE_DISPLAY_NAME_MAPPINGS as _CORE_NODE_DISPLAY_MAPPINGS
from .atlases import NODE_CLASS_MAPPINGS as _ATLAS_NODE_CLASS_MAPPINGS
from .atlases import NODE_DISPLAY_NAME_MAPPINGS as _ATLAS_NODE_DISPLAY_MAPPINGS

NODE_CLASS_MAPPINGS = {**_CORE_NODE_CLASS_MAPPINGS, **_ATLAS_NODE_CLASS_MAPPINGS}
NODE_DISPLAY_NAME_MAPPINGS = {**_CORE_NODE_DISPLAY_MAPPINGS, **_ATLAS_NODE_DISPLAY_MAPPINGS}
if len(NODE_CLASS_MAPPINGS) != len(_CORE_NODE_CLASS_MAPPINGS) + len(_ATLAS_NODE_CLASS_MAPPINGS):
    raise RuntimeError("Duplicate Zuanfilm Emulsion/Atlas node registration key.")

WEB_DIRECTORY = "./web/js"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY", "__version__"]
