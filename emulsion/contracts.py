# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Versioned, model-agnostic data contracts for Zuanfilm.Emulsion Control."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import weakref

import torch

PROFILE_SCHEMA = "LCS_PROFILE@1.4.0"
LEGACY_PROFILE_SCHEMAS = ("LCS_PROFILE@1.3.0", "LCS_PROFILE@1.2.0", "LCS_PROFILE@1.1.0")
PROFILE_VERSION = "1.4.0"
PATCH_SIZE = 2
LCS_DIMENSION = 3


@dataclass(frozen=True)
class LCSProfile:
    """Calibration data tied to one exact VAE fingerprint.

    `basis` maps flattened 2x2 latent patches (D = latent_channels * 4)
    into a three-dimensional color subspace.  The profile is intentionally
    independent of any diffusion model's sigma/timestep parameterization.
    """

    basis: torch.Tensor                 # [D, 3], orthonormal columns
    mean: torch.Tensor                  # [D]
    anchor_lcs: torch.Tensor             # [8, 3]: R, B, G, M, C, Y, black, white
    explained_variance: torch.Tensor    # [3], ratios against total PCA variance
    chroma_reference_radius: float
    latent_channels: int
    patch_size: int
    vae_fingerprint: str
    sample_count: int
    image_size: int
    heldout_color_reconstruction_error: float = 0.0
    calibration_method: str = "solid_color_pca_v1"
    profile_schema: str = PROFILE_SCHEMA
    # Internal composite component. The public ComfyUI contract remains one
    # LCS_PROFILE socket; geometry-specific compensation bases travel inside it.
    compensation_profile: "LCSCompensationProfile | None" = field(default=None, repr=False, compare=False)
    # Runtime-only identity binding. It is intentionally excluded from the
    # safetensors profile and lets downstream ComfyUI nodes recognize the exact
    # VAE object that produced this profile without re-hashing mutable live
    # state after dynamic VAE encode/offload cycles.
    _runtime_vae_ref: Any = field(default=None, repr=False, compare=False)
    _hue_geometry_cache: Any = field(default=None, repr=False, compare=False)
    # Versioned stimulus provenance. Legacy profiles retain the empty defaults.
    stimulus_seed: int | None = None
    # VAE sampling RNG provenance is distinct from deterministic RGB stimulus
    # construction. These fields are required for newly written OKLCH V2 @1.4.0
    # profiles; older @1.3.0 OKLCH profiles remain readable without them.
    vae_sampling_seed: int | None = None
    holdout_vae_sampling_seed: int | None = None
    holdout_count: int = 0
    stimulus_manifest_sha256: str = ""
    # Holdout-validated OKLCH V2 semantic-hue search evidence (when applicable).
    semantic_hue_diagnostics: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)

    def bind_runtime_vae(self, vae: Any) -> None:
        """Bind this in-memory profile to the exact ComfyUI VAE object.

        Persisted profiles do not retain Python objects; the calibration node
        rebinds a loaded profile to the currently connected VAE after checking
        its checkpoint fingerprint once.
        """
        try:
            reference = weakref.ref(vae)
        except TypeError:
            # Unusual proxy objects may not support weak references. Retain a
            # callable strong reference only for this prompt's in-memory graph.
            reference = lambda vae=vae: vae
        object.__setattr__(self, "_runtime_vae_ref", reference)
        if self.compensation_profile is not None:
            self.compensation_profile.bind_runtime_vae(vae)

    def is_bound_to_runtime_vae(self, vae: Any) -> bool:
        reference = self._runtime_vae_ref
        return callable(reference) and reference() is vae

    def validate(self) -> None:
        supported_schemas = (PROFILE_SCHEMA, *LEGACY_PROFILE_SCHEMAS)
        if self.profile_schema not in supported_schemas:
            raise ValueError(
                f"Unsupported profile schema {self.profile_schema!r}; "
                f"expected one of {supported_schemas}."
            )
        if self.patch_size != PATCH_SIZE:
            raise ValueError(f"Unsupported patch size {self.patch_size}; expected {PATCH_SIZE}.")
        if self.basis.ndim != 2 or self.basis.shape[1] != LCS_DIMENSION:
            raise ValueError("LCS profile basis must have shape [D, 3].")
        expected_dim = self.latent_channels * self.patch_size * self.patch_size
        if self.basis.shape[0] != expected_dim:
            raise ValueError(
                f"Profile basis width {self.basis.shape[0]} does not match "
                f"latent_channels * patch_size² ({expected_dim})."
            )
        if self.mean.shape != (expected_dim,):
            raise ValueError(f"Profile mean must have shape [{expected_dim}].")
        if self.anchor_lcs.shape != (8, 3):
            raise ValueError("Profile anchors must have shape [8, 3].")
        if self.explained_variance.shape != (3,):
            raise ValueError("Explained variance must have shape [3].")
        tensors = (self.basis, self.mean, self.anchor_lcs, self.explained_variance)
        if not all(torch.isfinite(t).all().item() for t in tensors):
            raise ValueError("LCS profile contains NaN or infinite values.")
        gram = self.basis.to(torch.float64).T @ self.basis.to(torch.float64)
        identity = torch.eye(3, dtype=torch.float64, device=gram.device)
        if (gram - identity).abs().max().item() > 1e-3:
            raise ValueError("LCS profile basis is not orthonormal within tolerance.")
        if torch.any(self.explained_variance < 0).item() or torch.any(self.explained_variance > 1.0 + 1e-5).item():
            raise ValueError("Explained-variance ratios must be within [0, 1].")
        if not torch.isfinite(torch.tensor(self.chroma_reference_radius)):
            raise ValueError("Chroma reference radius must be finite.")
        if self.chroma_reference_radius <= 1e-8:
            raise ValueError("Chroma reference radius is degenerate; saturation is undefined.")
        if not torch.isfinite(torch.tensor(float(self.heldout_color_reconstruction_error))):
            raise ValueError("Held-out color reconstruction error must be finite.")
        if self.heldout_color_reconstruction_error < 0.0:
            raise ValueError("Held-out color reconstruction error cannot be negative.")
        if not self.calibration_method:
            raise ValueError("Calibration method identifier is required.")
        if self.stimulus_seed is not None and not (0 <= int(self.stimulus_seed) <= 2_147_483_647):
            raise ValueError("Stimulus seed must be between 0 and 2147483647.")
        for seed_name, seed_value in (
            ("VAE sampling seed", self.vae_sampling_seed),
            ("Holdout VAE sampling seed", self.holdout_vae_sampling_seed),
        ):
            if seed_value is not None and not (0 <= int(seed_value) <= 2_147_483_647):
                raise ValueError(f"{seed_name} must be between 0 and 2147483647.")
        if int(self.holdout_count) < 0:
            raise ValueError("Holdout count cannot be negative.")
        if not isinstance(self.semantic_hue_diagnostics, dict):
            raise ValueError("Semantic hue diagnostics must be a JSON-compatible mapping.")
        if self.stimulus_manifest_sha256 and (
            len(self.stimulus_manifest_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in self.stimulus_manifest_sha256.lower())
        ):
            raise ValueError("Stimulus manifest SHA-256 must be a 64-character hexadecimal digest.")
        if self.calibration_method.startswith("oklch_v2_"):
            if self.sample_count != 512 or self.holdout_count != 128:
                raise ValueError("OKLCH V2 production profiles require 512 training and 128 holdout stimuli.")
            if self.stimulus_seed is None or not self.stimulus_manifest_sha256:
                raise ValueError("OKLCH V2 profiles require stimulus seed and manifest SHA-256 provenance.")
            if self.profile_schema == PROFILE_SCHEMA and (
                self.vae_sampling_seed is None or self.holdout_vae_sampling_seed is None
            ):
                raise ValueError(
                    "LCS_PROFILE@1.4.0 OKLCH V2 profiles require training and holdout VAE sampling seeds."
                )
        if len(self.vae_fingerprint) < 8:
            raise ValueError("VAE fingerprint is missing or invalid.")
        if self.compensation_profile is not None:
            if not isinstance(self.compensation_profile, LCSCompensationProfile):
                raise TypeError("LCS_PROFILE compensation component must be an LCSCompensationProfile bundle.")
            self.compensation_profile.validate(
                expected_fingerprint=self.vae_fingerprint,
                expected_channels=self.latent_channels,
            )

    def hue_geometry(self):
        """Return cached circular hue geometry derived from the profile anchors."""
        geometry = self._hue_geometry_cache
        if geometry is None:
            from .hue import build_hue_geometry

            geometry = build_hue_geometry(self.anchor_lcs)
            object.__setattr__(self, "_hue_geometry_cache", geometry)
        return geometry

    def tensors(self, device: torch.device | str, dtype: torch.dtype = torch.float32) -> dict[str, torch.Tensor]:
        """Return the math tensors on the requested device/dtype."""
        return {
            "basis": self.basis.to(device=device, dtype=dtype),
            "mean": self.mean.to(device=device, dtype=dtype),
            "anchor_lcs": self.anchor_lcs.to(device=device, dtype=dtype),
        }

    def summary(self) -> dict[str, Any]:
        try:
            hue_diagnostics = self.hue_geometry().diagnostics
        except (ValueError, RuntimeError) as exc:
            hue_diagnostics = {"cyclic_order_valid": False, "error": str(exc)}
        return {
            "schema": self.profile_schema,
            "vae_fingerprint": self.vae_fingerprint,
            "latent_channels": self.latent_channels,
            "patch_dimension": int(self.basis.shape[0]),
            "patch_size": self.patch_size,
            "explained_variance_top3": float(self.explained_variance.sum().item()),
            "explained_variance_components": [float(v) for v in self.explained_variance.tolist()],
            "chroma_reference_radius": float(self.chroma_reference_radius),
            "sample_count": self.sample_count,
            "image_size": self.image_size,
            "heldout_color_reconstruction_error": float(self.heldout_color_reconstruction_error),
            "color_geometry_diagnostics": {
                "canonical_dimension": 3,
                "heldout_relative_projection_residual": float(self.heldout_color_reconstruction_error),
                "metric_scope": "held_out_3d_lcs_subspace_projection_residual_not_decoded_image_error",
                "orthogonal_residual_policy": "preserved_not_reconstructed",
                "top3_explained_variance": float(self.explained_variance.sum().item()),
            },
            "calibration_method": self.calibration_method,
            "stimulus_seed": self.stimulus_seed,
            "vae_sampling_seed": self.vae_sampling_seed,
            "holdout_vae_sampling_seed": self.holdout_vae_sampling_seed,
            "holdout_count": int(self.holdout_count),
            "stimulus_manifest_sha256": self.stimulus_manifest_sha256,
            "hue_anchor_diagnostics": hue_diagnostics,
            "semantic_hue_calibration": dict(self.semantic_hue_diagnostics),
            "compensation_patch_sizes": (
                sorted(int(size) for size in self.compensation_profile.profiles)
                if self.compensation_profile is not None else []
            ),
        }


COMPENSATION_PROFILE_SCHEMA = "LCS_COMPENSATION_PROFILE@1.0.0"
COMPENSATION_PATCH_SIZES = (1, 2, 3, 4)


@dataclass(frozen=True)
class LCSCompensationSubprofile:
    """VAE-calibrated color subspace for one compensation patch dimension."""

    basis: torch.Tensor
    mean: torch.Tensor
    anchor_lcs: torch.Tensor
    explained_variance: torch.Tensor
    chroma_reference_radius: float
    latent_channels: int
    patch_size: int
    vae_fingerprint: str
    sample_count: int
    image_size: int
    heldout_color_reconstruction_error: float = 0.0
    calibration_method: str = "solid_color_pca_v1+heldout_hsv_v1"

    def validate(self, expected_fingerprint: str | None = None) -> None:
        if self.patch_size not in COMPENSATION_PATCH_SIZES:
            raise ValueError(
                f"Unsupported compensation patch size {self.patch_size}; "
                f"expected one of {COMPENSATION_PATCH_SIZES}."
            )
        expected_dim = int(self.latent_channels) * self.patch_size * self.patch_size
        if self.basis.ndim != 2 or tuple(self.basis.shape) != (expected_dim, 3):
            raise ValueError(
                f"Compensation basis must have shape [{expected_dim}, 3]; got {tuple(self.basis.shape)}."
            )
        if self.mean.shape != (expected_dim,):
            raise ValueError(f"Compensation mean must have shape [{expected_dim}].")
        if self.anchor_lcs.shape != (8, 3):
            raise ValueError("Compensation anchors must have shape [8, 3].")
        if self.explained_variance.shape != (3,):
            raise ValueError("Compensation explained variance must have shape [3].")
        tensors = (self.basis, self.mean, self.anchor_lcs, self.explained_variance)
        if not all(torch.isfinite(tensor).all().item() for tensor in tensors):
            raise ValueError("Compensation profile contains NaN or infinite values.")
        gram = self.basis.to(torch.float64).T @ self.basis.to(torch.float64)
        identity = torch.eye(3, dtype=torch.float64, device=gram.device)
        if (gram - identity).abs().max().item() > 1e-3:
            raise ValueError("Compensation basis is not orthonormal within tolerance.")
        if torch.any(self.explained_variance < 0).item() or torch.any(self.explained_variance > 1.0 + 1e-5).item():
            raise ValueError("Compensation explained-variance ratios must be within [0, 1].")
        if not torch.isfinite(torch.tensor(float(self.chroma_reference_radius))) or self.chroma_reference_radius <= 1e-8:
            raise ValueError("Compensation chroma reference radius is invalid.")
        if not torch.isfinite(torch.tensor(float(self.heldout_color_reconstruction_error))) or self.heldout_color_reconstruction_error < 0.0:
            raise ValueError("Compensation held-out reconstruction error is invalid.")
        if len(self.vae_fingerprint) < 8:
            raise ValueError("Compensation VAE fingerprint is missing or invalid.")
        if expected_fingerprint is not None and self.vae_fingerprint != expected_fingerprint:
            raise ValueError(
                "Compensation profile VAE fingerprint does not match the connected LCS_PROFILE. "
                f"Compensation={self.vae_fingerprint}, color={expected_fingerprint}."
            )

    def tensors(self, device: torch.device | str, dtype: torch.dtype = torch.float32) -> dict[str, torch.Tensor]:
        return {
            "basis": self.basis.to(device=device, dtype=dtype),
            "mean": self.mean.to(device=device, dtype=dtype),
            "anchor_lcs": self.anchor_lcs.to(device=device, dtype=dtype),
        }


@dataclass(frozen=True)
class LCSCompensationProfile:
    """Bundle of VAE-calibrated compensation subspaces for patch sizes 1–4.

    Stride is deliberately not part of the color basis: patch size determines
    the feature dimension. Stride changes spatial sampling density and overlap
    reconstruction, not the per-window color-coordinate contract.
    """

    profiles: dict[int, LCSCompensationSubprofile]
    vae_fingerprint: str
    latent_channels: int
    sample_count: int
    image_size: int
    profile_schema: str = COMPENSATION_PROFILE_SCHEMA
    _runtime_vae_ref: Any = field(default=None, repr=False, compare=False)

    def bind_runtime_vae(self, vae: Any) -> None:
        try:
            reference = weakref.ref(vae)
        except TypeError:
            reference = lambda vae=vae: vae
        object.__setattr__(self, "_runtime_vae_ref", reference)

    def is_bound_to_runtime_vae(self, vae: Any) -> bool:
        reference = self._runtime_vae_ref
        return callable(reference) and reference() is vae

    def for_patch_size(self, patch_size: int) -> LCSCompensationSubprofile:
        patch_size = int(patch_size)
        try:
            subprofile = self.profiles[patch_size]
        except KeyError as exc:
            raise ValueError(
                f"Compensation profile does not contain patch size {patch_size}. "
                f"Available sizes: {sorted(self.profiles)}. Re-run Zuanfilm Emulsion with Cache Mode set to recalibrate."
            ) from exc
        subprofile.validate(expected_fingerprint=self.vae_fingerprint)
        return subprofile

    def validate(self, expected_fingerprint: str | None = None, expected_channels: int | None = None) -> None:
        if self.profile_schema != COMPENSATION_PROFILE_SCHEMA:
            raise ValueError(
                f"Unsupported compensation profile schema {self.profile_schema!r}; "
                f"expected {COMPENSATION_PROFILE_SCHEMA!r}."
            )
        if len(self.vae_fingerprint) < 8:
            raise ValueError("Compensation bundle VAE fingerprint is missing or invalid.")
        if expected_fingerprint is not None and self.vae_fingerprint != expected_fingerprint:
            raise ValueError(
                "Compensation bundle belongs to a different VAE than the connected LCS_PROFILE. "
                f"Compensation={self.vae_fingerprint}, color={expected_fingerprint}."
            )
        if expected_channels is not None and int(self.latent_channels) != int(expected_channels):
            raise ValueError(
                f"Compensation latent channels {self.latent_channels} do not match color profile channels {expected_channels}."
            )
        if not self.profiles:
            raise ValueError("Compensation profile bundle is empty.")
        for patch_size, subprofile in self.profiles.items():
            if int(patch_size) != subprofile.patch_size:
                raise ValueError("Compensation profile key does not match its patch-size metadata.")
            if subprofile.latent_channels != self.latent_channels:
                raise ValueError("Compensation subprofiles disagree on latent channel count.")
            subprofile.validate(expected_fingerprint=self.vae_fingerprint)

    def summary(self) -> dict[str, Any]:
        return {
            "schema": self.profile_schema,
            "vae_fingerprint": self.vae_fingerprint,
            "latent_channels": int(self.latent_channels),
            "patch_sizes": sorted(int(size) for size in self.profiles),
            "sample_count": int(self.sample_count),
            "image_size": int(self.image_size),
        }
