# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Small, allocation-conscious 2x2 latent patch transforms."""
from __future__ import annotations

from dataclasses import dataclass

import torch
import torch.nn.functional as F


@dataclass(frozen=True)
class OverlapPatchLayout:
    """Layout metadata for stride-one overlapping 2x2 latent windows.

    No spatial padding is used: an HxW latent map produces an
    (H-1)x(W-1) window grid. Border cells receive fewer contributions, and
    normalized overlap-add divides by their actual coverage count.
    """

    original_ndim: int
    original_shape: tuple[int, ...]
    batch_for_patches: int
    channels: int
    frames: int
    height: int
    width: int
    grid_height: int
    grid_width: int
    padded_height: int
    padded_width: int
    patch_size: int = 2
    stride: int = 1


def _window_grid(length: int, patch_size: int, stride: int) -> tuple[int, int]:
    """Return a full-coverage window count and padded spatial length."""
    if length < patch_size:
        raise ValueError(
            f"Patch size {patch_size} requires latent length >= {patch_size}; got {length}."
        )
    count = ((length - patch_size + stride - 1) // stride) + 1
    padded = (count - 1) * stride + patch_size
    return count, padded


def patchify_latents_spatial(
    latents: torch.Tensor, patch_size: int = 2, stride: int = 1
) -> tuple[torch.Tensor, OverlapPatchLayout]:
    """Extract general sliding latent windows as ``[B*, L, C*P²]``.

    The spatial grid is padded only on the bottom/right, using replicate
    padding, when needed to ensure that every latent cell is covered by at
    least one window. Stride may equal patch size (non-overlap) or be smaller
    (overlap). The resulting layout can be reconstructed by normalized
    overlap-add without changing identity inputs.
    """
    if not isinstance(latents, torch.Tensor):
        raise TypeError("Latents must be a torch.Tensor.")
    if latents.ndim not in (3, 4, 5):
        raise ValueError(f"Expected a 3D, 4D or 5D latent tensor; got shape {tuple(latents.shape)}.")
    patch_size, stride = int(patch_size), int(stride)
    if patch_size not in (1, 2, 3, 4):
        raise ValueError("Patch size must be one of 1, 2, 3 or 4.")
    if stride < 1 or stride > patch_size:
        raise ValueError("Stride must satisfy 1 <= stride <= patch_size.")

    original_shape = tuple(int(v) for v in latents.shape)
    if latents.ndim == 3:
        x = latents.unsqueeze(0)
        original_ndim = 3
        batch, channels, height, width = x.shape
        frames = 1
    elif latents.ndim == 4:
        x = latents
        original_ndim = 4
        batch, channels, height, width = x.shape
        frames = 1
    else:
        batch, channels, frames, height, width = latents.shape
        x = latents.permute(0, 2, 1, 3, 4).reshape(batch * frames, channels, height, width)
        original_ndim = 5

    if min(batch, channels, frames, height, width) < 1:
        raise ValueError(f"Latent tensor has an empty dimension: {original_shape}.")

    grid_height, padded_height = _window_grid(height, patch_size, stride)
    grid_width, padded_width = _window_grid(width, patch_size, stride)
    pad_bottom, pad_right = padded_height - height, padded_width - width
    if pad_bottom or pad_right:
        x = F.pad(x, (0, pad_right, 0, pad_bottom), mode="replicate")

    columns = F.unfold(x, kernel_size=patch_size, stride=stride)
    patches = columns.transpose(1, 2).contiguous()
    expected_windows = grid_height * grid_width
    if patches.shape[1] != expected_windows:
        raise RuntimeError(
            f"Unexpected spatial-window count {patches.shape[1]}; expected {expected_windows}."
        )

    layout = OverlapPatchLayout(
        original_ndim=original_ndim,
        original_shape=original_shape,
        batch_for_patches=int(x.shape[0]),
        channels=int(channels),
        frames=int(frames),
        height=int(height),
        width=int(width),
        grid_height=grid_height,
        grid_width=grid_width,
        padded_height=padded_height,
        padded_width=padded_width,
        patch_size=patch_size,
        stride=stride,
    )
    return patches, layout


def unpatchify_latents_spatial(
    patches: torch.Tensor, layout: OverlapPatchLayout
) -> torch.Tensor:
    """Reconstruct sliding windows by normalized overlap-add and crop padding."""
    if patches.ndim != 3:
        raise ValueError(f"Expected [B,L,D] spatial patches; got {tuple(patches.shape)}.")
    expected_l = layout.grid_height * layout.grid_width
    expected_d = layout.channels * layout.patch_size * layout.patch_size
    if (
        patches.shape[0] != layout.batch_for_patches
        or patches.shape[1] != expected_l
        or patches.shape[2] != expected_d
    ):
        raise ValueError(
            "Spatial patch tensor does not match its layout: "
            f"got {tuple(patches.shape)}, expected "
            f"({layout.batch_for_patches}, {expected_l}, {expected_d})."
        )

    columns = patches.transpose(1, 2).contiguous()
    folded = F.fold(
        columns,
        output_size=(layout.padded_height, layout.padded_width),
        kernel_size=layout.patch_size,
        stride=layout.stride,
    )
    coverage_columns = torch.ones(
        (layout.batch_for_patches, layout.patch_size * layout.patch_size, expected_l),
        device=patches.device,
        dtype=patches.dtype,
    )
    coverage = F.fold(
        coverage_columns,
        output_size=(layout.padded_height, layout.padded_width),
        kernel_size=layout.patch_size,
        stride=layout.stride,
    )
    rebuilt = folded / coverage.clamp_min(1.0)
    rebuilt = rebuilt[..., : layout.height, : layout.width]

    if layout.original_ndim == 3:
        return rebuilt.squeeze(0)
    if layout.original_ndim == 4:
        return rebuilt
    batch, channels, frames, height, width = layout.original_shape
    return rebuilt.reshape(batch, frames, channels, height, width).permute(0, 2, 1, 3, 4)



def spatial_window_weights(layout: OverlapPatchLayout, *, device=None, dtype=torch.float32) -> torch.Tensor:
    """Return coverage-corrected weights for patch-level global statistics.

    Each original latent cell contributes a total weight of exactly one across
    all windows that contain it. Replicated bottom/right padding contributes no
    statistical weight. The result has shape ``[B*, L]`` and is appropriate for
    weighted global pivots such as the film Contrast pivot.
    """
    if not isinstance(layout, OverlapPatchLayout):
        raise TypeError("Expected an OverlapPatchLayout.")
    windows = layout.grid_height * layout.grid_width
    kernel_area = layout.patch_size * layout.patch_size
    ones = torch.ones(
        (layout.batch_for_patches, kernel_area, windows),
        device=device,
        dtype=dtype,
    )
    coverage = F.fold(
        ones,
        output_size=(layout.padded_height, layout.padded_width),
        kernel_size=layout.patch_size,
        stride=layout.stride,
    )
    valid = torch.zeros(
        (layout.batch_for_patches, 1, layout.padded_height, layout.padded_width),
        device=coverage.device,
        dtype=coverage.dtype,
    )
    valid[..., :layout.height, :layout.width] = 1.0
    inverse_coverage = valid / coverage.clamp_min(1.0)
    contributions = F.unfold(
        inverse_coverage,
        kernel_size=layout.patch_size,
        stride=layout.stride,
    )
    weights = contributions.sum(dim=1)
    if weights.shape != (layout.batch_for_patches, windows):
        raise RuntimeError("Spatial window weights do not match the patch layout.")
    if not torch.isfinite(weights).all() or bool((weights <= 0).any()):
        raise RuntimeError("Spatial window weights must be finite and strictly positive.")
    return weights

def patchify_latents_overlapping(
    latents: torch.Tensor, patch_size: int = 2, stride: int = 1
) -> tuple[torch.Tensor, OverlapPatchLayout]:
    """Backward-compatible name for the general sliding-window extractor."""
    return patchify_latents_spatial(latents, patch_size=patch_size, stride=stride)


def unpatchify_latents_overlapping(
    patches: torch.Tensor, layout: OverlapPatchLayout
) -> torch.Tensor:
    """Backward-compatible name for normalized sliding-window reconstruction."""
    return unpatchify_latents_spatial(patches, layout)


@dataclass(frozen=True)
class PatchLayout:
    original_ndim: int
    original_shape: tuple[int, ...]
    batch_for_patches: int
    channels: int
    frames: int
    height: int
    width: int
    padded_height: int
    padded_width: int
    grid_height: int
    grid_width: int


def patchify_latents(latents: torch.Tensor, patch_size: int = 2) -> tuple[torch.Tensor, PatchLayout]:
    """Convert CxHxW, BxCxHxW or BxCxTxHxW to [B*, L, C*P²].

    For 5D inputs, batch and time are independently represented as B*T.
    Odd spatial dimensions are replicate-padded and cropped on reconstruction.
    """
    patch_size = int(patch_size)
    if patch_size not in (1, 2, 3, 4):
        raise ValueError("Patch size must be one of 1, 2, 3 or 4.")
    if not isinstance(latents, torch.Tensor):
        raise TypeError("Latents must be a torch.Tensor.")
    if latents.ndim not in (3, 4, 5):
        raise ValueError(f"Expected a 3D, 4D or 5D latent tensor; got shape {tuple(latents.shape)}.")

    original_shape = tuple(int(v) for v in latents.shape)
    if latents.ndim == 3:
        x = latents.unsqueeze(0)
        original_ndim = 3
        batch, channels, height, width = x.shape
        frames = 1
    elif latents.ndim == 4:
        x = latents
        original_ndim = 4
        batch, channels, height, width = x.shape
        frames = 1
    else:
        batch, channels, frames, height, width = latents.shape
        x = latents.permute(0, 2, 1, 3, 4).reshape(batch * frames, channels, height, width)
        original_ndim = 5

    if min(batch, channels, frames, height, width) < 1:
        raise ValueError(f"Latent tensor has an empty dimension: {original_shape}.")

    pad_h = (-height) % patch_size
    pad_w = (-width) % patch_size
    if pad_h or pad_w:
        x = F.pad(x, (0, pad_w, 0, pad_h), mode="replicate")

    padded_height, padded_width = int(x.shape[-2]), int(x.shape[-1])
    grid_height = padded_height // patch_size
    grid_width = padded_width // patch_size
    # [B,C,Hg,P,Wg,P] -> [B,Hg,Wg,C,P,P] -> [B,L,D]
    patches = (
        x.reshape(x.shape[0], channels, grid_height, patch_size, grid_width, patch_size)
        .permute(0, 2, 4, 1, 3, 5)
        .reshape(x.shape[0], grid_height * grid_width, channels * patch_size * patch_size)
    )
    layout = PatchLayout(
        original_ndim=original_ndim,
        original_shape=original_shape,
        batch_for_patches=int(x.shape[0]),
        channels=int(channels),
        frames=int(frames),
        height=int(height),
        width=int(width),
        padded_height=padded_height,
        padded_width=padded_width,
        grid_height=grid_height,
        grid_width=grid_width,
    )
    return patches, layout


def unpatchify_latents(patches: torch.Tensor, layout: PatchLayout, patch_size: int = 2) -> torch.Tensor:
    """Invert :func:`patchify_latents`, restoring the exact original shape."""
    if patches.ndim != 3:
        raise ValueError(f"Expected [B,L,D] patches; got {tuple(patches.shape)}.")
    expected_l = layout.grid_height * layout.grid_width
    expected_d = layout.channels * patch_size * patch_size
    if patches.shape[0] != layout.batch_for_patches or patches.shape[1] != expected_l or patches.shape[2] != expected_d:
        raise ValueError(
            "Patch tensor does not match its layout: "
            f"got {tuple(patches.shape)}, expected "
            f"({layout.batch_for_patches}, {expected_l}, {expected_d})."
        )

    x = (
        patches.reshape(
            layout.batch_for_patches,
            layout.grid_height,
            layout.grid_width,
            layout.channels,
            patch_size,
            patch_size,
        )
        .permute(0, 3, 1, 4, 2, 5)
        .reshape(layout.batch_for_patches, layout.channels, layout.padded_height, layout.padded_width)
    )
    x = x[..., : layout.height, : layout.width]

    if layout.original_ndim == 3:
        return x.squeeze(0)
    if layout.original_ndim == 4:
        return x
    batch, channels, frames, height, width = layout.original_shape
    return x.reshape(batch, frames, channels, height, width).permute(0, 2, 1, 3, 4)
