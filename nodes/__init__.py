# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Public production node registration; Atlas nodes are merged at package root."""

from .zuanfilm_emulsion import ZuanfilmEmulsion

NODE_CLASS_MAPPINGS = {
    "ZuanfilmEmulsion": ZuanfilmEmulsion,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ZuanfilmEmulsion": "Zuanfilm Emulsion",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
