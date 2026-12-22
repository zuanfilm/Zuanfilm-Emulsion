# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Fingerprint-scoped production calibration protocol policy.

OKLCH V2 is the production default for every connected VAE fingerprint. The
only initial exception is the exact Z-Image identity whose alpha.18 comparison
showed a small regression on the shared held-out residual metric. This is a
calibration policy, not a model-name allowlist: checkpoint and runtime-adapter
labels never select a path. Profiles and caches remain isolated by exact VAE
fingerprint regardless of protocol.
"""
from __future__ import annotations

from dataclasses import dataclass

LEGACY_HSV_PROTOCOL = "legacy_hsv_v1"
OKLCH_V2_PROTOCOL = "oklch_v2"
OKLCH_V2_SEMANTIC_HUE_PROTOCOL = "oklch_v2_semantic_hue"

LEGACY_CALIBRATION_METHOD = "solid_color_pca_v1+heldout_hsv_v1"
OKLCH_V2_CALIBRATION_METHOD = "oklch_v2_512+heldout_oklch_v2_128_v1"
OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD = "oklch_v2_semantic_hue_512+heldout_oklch_v2_128_v1"

OKLCH_V2_TRAINING_COUNT = 512
OKLCH_V2_HOLDOUT_COUNT = 128
OKLCH_V2_STIMULUS_SEED = 20261207
OKLCH_V2_VAE_SAMPLING_SEED = 27
OKLCH_V2_HOLDOUT_SEED_OFFSET = 1
OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED = (
    OKLCH_V2_VAE_SAMPLING_SEED + OKLCH_V2_HOLDOUT_SEED_OFFSET
) % 2_147_483_648


@dataclass(frozen=True)
class CalibrationPolicy:
    protocol: str
    reason: str

    @property
    def uses_oklch_v2(self) -> bool:
        return self.protocol in {OKLCH_V2_PROTOCOL, OKLCH_V2_SEMANTIC_HUE_PROTOCOL}

    @property
    def uses_semantic_hue(self) -> bool:
        return self.protocol == OKLCH_V2_SEMANTIC_HUE_PROTOCOL

    @property
    def calibration_method(self) -> str:
        return (OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD if self.uses_semantic_hue
                else OKLCH_V2_CALIBRATION_METHOD if self.uses_oklch_v2 else LEGACY_CALIBRATION_METHOD)


# Exact connected VAE fingerprints from the owner's seven alpha.18 reports.
# Krea2 and Anima intentionally share one VAE identity/fingerprint.
OKLCH_V2_EVALUATED_FINGERPRINTS = frozenset({
    "501dc0b0f51450e4",  # MiniMax H3 Image report identity
    "33299cc0f2e5a5a7",  # Krea2 / Anima shared VAE identity
    "8efa3a3c9ef3b613",  # Kromoss BF16 report identity
    "369ae6b0004c376e",  # Ideogram 4 report identity
})

# This exact fingerprint did not beat its active production baseline on the
# common held-out projection-residual metric. Preserve legacy HSV calibration.
LEGACY_HSV_EXCEPTION_FINGERPRINTS = frozenset({
    "62c3219dde05b7ec",  # Z-Image Turbo
})

# Qwen Image 2.1 requires a supervised semantic OKLab projection. The exact
# fingerprint is selected by VAE identity, never by checkpoint/model labels.
OKLCH_V2_SEMANTIC_HUE_FINGERPRINTS = frozenset({
    "720bc47b46da9133",  # Qwen Image 2.1 BF16
})


def calibration_policy_for_fingerprint(fingerprint: str) -> CalibrationPolicy:
    """Use OKLCH V2 by default; retain legacy only for exact measured exceptions."""
    fingerprint = str(fingerprint).strip().lower()
    if fingerprint in OKLCH_V2_SEMANTIC_HUE_FINGERPRINTS:
        return CalibrationPolicy(
            protocol=OKLCH_V2_SEMANTIC_HUE_PROTOCOL,
            reason="exact_fingerprint_requires_holdout_validated_semantic_oklab_hue_projection",
        )
    if fingerprint in OKLCH_V2_EVALUATED_FINGERPRINTS:
        return CalibrationPolicy(
            protocol=OKLCH_V2_PROTOCOL,
            reason="exact_fingerprint_approved_by_alpha18_cross_vae_evaluation",
        )
    if fingerprint in LEGACY_HSV_EXCEPTION_FINGERPRINTS:
        return CalibrationPolicy(
            protocol=LEGACY_HSV_PROTOCOL,
            reason="exact_fingerprint_retained_on_legacy_after_non_improving_shared_holdout_result",
        )
    return CalibrationPolicy(
        protocol=OKLCH_V2_PROTOCOL,
        reason="default_oklch_v2_for_unreviewed_fingerprint_exact_identity_isolated",
    )


# Backward-compatible name for callers that imported the early 0.9.3 symbol.
# This set documents measured identities; it is not a protocol allowlist.
OKLCH_V2_APPROVED_FINGERPRINTS = OKLCH_V2_EVALUATED_FINGERPRINTS


__all__ = [
    "LEGACY_HSV_PROTOCOL", "OKLCH_V2_PROTOCOL",
    "LEGACY_CALIBRATION_METHOD", "OKLCH_V2_CALIBRATION_METHOD",
    "OKLCH_V2_SEMANTIC_HUE_PROTOCOL", "OKLCH_V2_SEMANTIC_HUE_CALIBRATION_METHOD",
    "OKLCH_V2_TRAINING_COUNT", "OKLCH_V2_HOLDOUT_COUNT",
    "OKLCH_V2_STIMULUS_SEED", "OKLCH_V2_VAE_SAMPLING_SEED",
    "OKLCH_V2_HOLDOUT_SEED_OFFSET", "OKLCH_V2_HOLDOUT_VAE_SAMPLING_SEED",
    "OKLCH_V2_EVALUATED_FINGERPRINTS", "OKLCH_V2_SEMANTIC_HUE_FINGERPRINTS",
    "OKLCH_V2_APPROVED_FINGERPRINTS",
    "LEGACY_HSV_EXCEPTION_FINGERPRINTS", "CalibrationPolicy",
    "calibration_policy_for_fingerprint",
]
