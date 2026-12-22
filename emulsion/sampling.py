# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Model-agnostic sampling-step lookup and latent-format conversion."""
from __future__ import annotations

from dataclasses import dataclass
import torch


@dataclass(frozen=True)
class ModelLatentLayout:
    """Reversible adapter between a model latent layout and image-space BCHW.

    Public photographic transforms operate on BCHW. Some ComfyUI model adapters
    wrap still images in a five-dimensional tensor with a temporal axis of
    length one. Such tensors are first reordered to canonical BCTHW, then only
    that verified singleton temporal axis is squeezed for the image transforms.
    The inverse operation restores the singleton axis and original axis order
    before ``process_in``.
    """

    name: str
    to_canonical: tuple[int, ...] | None = None
    from_canonical: tuple[int, ...] | None = None
    singleton_time_axis: bool = False

    def normalize(self, latents: torch.Tensor) -> torch.Tensor:
        canonical = (
            latents
            if self.to_canonical is None
            else latents.permute(self.to_canonical).contiguous()
        )
        if self.singleton_time_axis:
            if canonical.ndim != 5 or int(canonical.shape[2]) != 1:
                raise ValueError(
                    "Singleton-time adapter expected canonical BCTHW with T=1; "
                    f"received {tuple(canonical.shape)}."
                )
            return canonical.squeeze(2).contiguous()
        return canonical

    def restore(self, latents: torch.Tensor) -> torch.Tensor:
        restored = latents
        if self.singleton_time_axis:
            if restored.ndim != 4:
                raise ValueError(
                    "Image transforms must return BCHW before restoring the model's singleton-time axis; "
                    f"received {tuple(restored.shape)}."
                )
            restored = restored.unsqueeze(2).contiguous()
        if self.from_canonical is not None:
            restored = restored.permute(self.from_canonical).contiguous()
        return restored


def normalize_still_image_latents(
    latents: torch.Tensor, *, expected_channels: int
) -> tuple[torch.Tensor, ModelLatentLayout]:
    """Return a BCHW view/copy plus a lossless model-layout restoration record.

    Accepted inputs:
      * BCHW, unchanged.
      * 5D still-image wrappers with exactly one singleton temporal axis and a
        unique channel axis matching the connected VAE profile.

    Five-dimensional wrappers are normalized to BCTHW, squeezed only at T=1,
    processed as BCHW by the public image transforms, and restored losslessly
    before ``process_in``. Multi-frame video tensors and ambiguous layouts are
    rejected; no frame or spatial dimension is dropped.
    """
    if not isinstance(latents, torch.Tensor):
        raise TypeError("Model latent adapter must return a torch.Tensor.")
    if latents.ndim == 0:
        raise ValueError("Model latent adapter returned a scalar; still-image latents need batch/spatial axes.")
    if min(int(value) for value in latents.shape) < 1:
        raise ValueError(f"Model latent adapter returned an empty dimension: {tuple(latents.shape)}.")

    if latents.ndim == 4:
        layout = ModelLatentLayout("BCHW")
        return layout.normalize(latents), layout

    if latents.ndim != 5:
        raise ValueError(
            "Still-image latent adapter must return BCHW or a 5D singleton-frame latent; "
            f"received rank {latents.ndim}, shape {tuple(latents.shape)}."
        )

    channels = int(expected_channels)
    if channels < 1:
        raise ValueError(f"Connected VAE profile has an invalid latent channel count: {channels}.")
    shape = tuple(int(value) for value in latents.shape)

    # Prefer the standard ComfyUI BCTHW convention when axis 1 matches the
    # profile channels and axis 2 is the singleton temporal dimension.
    if shape[1] == channels and shape[2] == 1:
        layout = ModelLatentLayout(
            "BCTHW_singleton_time",
            singleton_time_axis=True,
        )
        return layout.normalize(latents), layout

    # Identify noncanonical 5D layouts only when the connected VAE channel
    # count uniquely identifies C and exactly one remaining dimension is T=1.
    channel_axes = [axis for axis in range(1, 5) if shape[axis] == channels]
    if len(channel_axes) == 1:
        channel_axis = channel_axes[0]
        temporal_axes = [
            axis for axis in range(1, 5)
            if axis != channel_axis and shape[axis] == 1
        ]
        if len(temporal_axes) == 1:
            temporal_axis = temporal_axes[0]
            spatial_axes = [
                axis for axis in range(1, 5)
                if axis not in (channel_axis, temporal_axis)
            ]
            to_canonical = (0, channel_axis, temporal_axis, *spatial_axes)
            inverse = [0] * 5
            for canonical_axis, source_axis in enumerate(to_canonical):
                inverse[source_axis] = canonical_axis
            layout = ModelLatentLayout(
                name=f"5D_singleton_time_axis{temporal_axis}_channel_axis{channel_axis}",
                to_canonical=tuple(to_canonical),
                from_canonical=tuple(inverse),
                singleton_time_axis=True,
            )
            return layout.normalize(latents), layout

    if not channel_axes:
        detail = f"no axis matches connected VAE channel count {channels}"
    elif len(channel_axes) > 1:
        detail = f"ambiguous channel axes for connected VAE channel count {channels}: {channel_axes}"
    else:
        channel_axis = channel_axes[0]
        if channel_axis == 1:
            raise ValueError(
                "The public Zuanfilm Emulsion node does not accept multi-frame BCTHW latent sequences; "
                f"received shape {shape}. A still-image wrapper must have T=1."
            )
        detail = "no unique singleton temporal axis outside the channel dimension"
    raise ValueError(
        "Unsupported or ambiguous 5D still-image latent layout. Expected one singleton temporal axis "
        "and one channel axis matching the connected VAE profile "
        f"({channels} channels); received shape {shape}; {detail}. "
        "Multi-frame sequences are not supported by the public image pipeline."
    )


def find_step_index(sigma, sigmas) -> int | None:
    """Resolve the active sigma to its index in ComfyUI's actual sample schedule."""
    if sigma is None or sigmas is None:
        return None
    try:
        schedule = torch.as_tensor(sigmas, dtype=torch.float32, device="cpu").flatten()
        current = torch.as_tensor(sigma, dtype=torch.float32, device="cpu").flatten()
    except Exception:
        return None
    if schedule.numel() == 0 or current.numel() == 0:
        return None
    value = current[0]
    matches = torch.isclose(schedule, value, rtol=1e-3, atol=1e-5).nonzero(as_tuple=False)
    if matches.numel():
        return int(matches[0, 0].item())
    # Do not guess an index when the callback sigma does not belong to the sampler-provided schedule.
    return None


def sample_sigmas_from_args(args: dict):
    model_options = args.get("model_options") or {}
    transformer_options = model_options.get("transformer_options") or {}
    schedule = transformer_options.get("sample_sigmas")
    return schedule if schedule is not None else args.get("sigmas")


def latent_format_from_model(model):
    """Resolve the active ComfyUI latent adapter through known sampler wrappers.

    A MODEL socket normally supplies a ModelPatcher, but a sampler post-CFG
    callback receives KSamplerX0Inpaint -> CFGGuider -> BaseModel. The latent
    format belongs to that BaseModel. Traverse only ComfyUI's known wrapper
    attributes and prefer ModelPatcher.get_model_object() wherever available.
    """
    if model is None:
        raise RuntimeError("No active ComfyUI model was supplied; LCS cannot safely map VAE space.")

    queue = [("callback_model", model, 0)]
    visited = set()
    invalid_candidates = []
    lookup_errors = []
    max_depth = 4

    while queue:
        source, candidate, depth = queue.pop(0)
        if candidate is None or id(candidate) in visited:
            continue
        visited.add(id(candidate))

        get_model_object = getattr(candidate, "get_model_object", None)
        if callable(get_model_object):
            try:
                latent_format = get_model_object("latent_format")
                if latent_format is not None:
                    if callable(getattr(latent_format, "process_out", None)) and callable(getattr(latent_format, "process_in", None)):
                        return latent_format
                    invalid_candidates.append(
                        f"{source}.get_model_object('latent_format')={type(latent_format).__name__}"
                    )
            except Exception as exc:  # Version-specific wrappers may not expose this on every layer.
                lookup_errors.append(f"{source}.get_model_object: {type(exc).__name__}: {exc}")

        latent_format = getattr(candidate, "latent_format", None)
        if latent_format is not None:
            has_out = callable(getattr(latent_format, "process_out", None))
            has_in = callable(getattr(latent_format, "process_in", None))
            if has_out and has_in:
                return latent_format
            invalid_candidates.append(
                f"{source}.latent_format={type(latent_format).__name__} (process_out={has_out}, process_in={has_in})"
            )

        if depth < max_depth:
            # These are the known ComfyUI model-wrapper links used by MODEL patchers and sampler callbacks.
            for attribute in ("inner_model", "model_patcher", "model"):
                child = getattr(candidate, attribute, None)
                if child is not None and child is not candidate:
                    queue.append((f"{source}.{attribute}", child, depth + 1))

    details = []
    if invalid_candidates:
        details.append("invalid candidates: " + "; ".join(invalid_candidates))
    if lookup_errors:
        details.append("lookup errors: " + "; ".join(lookup_errors))
    suffix = " " + " | ".join(details) if details else ""
    raise RuntimeError(
        "Could not resolve a usable ComfyUI latent_format. Expected a MODEL ModelPatcher, "
        "a direct BaseModel, or the sampler callback chain KSamplerX0Inpaint -> CFGGuider -> BaseModel; "
        f"received outer={type(model).__name__}.{suffix} "
        "LCS cannot safely map VAE space without process_out() and process_in()."
    )
