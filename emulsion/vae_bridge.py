# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""VAE-agnostic encode/decode bridge for LCS calibration.

The bridge centralizes ComfyUI VAE capability discovery, batch-preserving
encoding with a deterministic per-image fallback, decoder input adaptation,
and decoded-image layout normalization. It deliberately does not implement
or alter any LCS color, sharpness, or photographic transform mathematics.

Canonical tensor conventions used here:

* Image inputs to the public ComfyUI VAE wrapper: ``[B,H,W,C]`` (BHWC).
* Image latents: ``[B,C,H,W]`` (BCHW).
* Video latents: ``[B,C,T,H,W]`` (BCTHW).
* Decoder image outputs: normalized to ``[B*T,C,H,W]`` (BCHW), while the
  original sample batch and frame counts remain explicit in ``DecodedBatch``.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import inspect
import logging
from typing import Any

import torch

log = logging.getLogger("Zuanfilm.Emulsion")

_CHANNEL_COUNTS = (1, 3, 4)
_DECODER_ALTERNATIVES = (
    "decode_tiled", "decode_inner", "decode_batch", "decode_from_latents", "decode_stage_2",
)


@dataclass(frozen=True)
class VAECapabilities:
    """Safely observed capabilities and metadata for one connected VAE object."""

    vae_class: str
    vae_mro: str
    encode_callable: bool
    decode_callable: bool
    encode_attribute_type: str
    decode_attribute_type: str
    encode_attribute_error: str
    decode_attribute_error: str
    encode_method: str
    decode_method: str
    encode_signature: str
    decode_signature: str
    latent_dim: int | None
    not_video: bool | None
    latent_channels: int | None
    device: str
    dtype: str
    offload_device: str
    decoder_alternatives: str
    metadata_access_errors: str
    declared_encode_input_layout: str
    declared_decode_output_layout: str

    def summary(self) -> dict[str, Any]:
        return asdict(self)


def _safe_getattr(obj: Any, name: str) -> tuple[Any, str]:
    try:
        return getattr(obj, name), ""
    except AttributeError:
        return None, ""
    except Exception as exc:  # Dynamic ComfyUI wrappers may materialize lazily.
        return None, f"{type(exc).__name__}: {exc}"


def _safe_signature(value: Any) -> str:
    if not callable(value):
        return "not_callable"
    try:
        return str(inspect.signature(value))
    except Exception as exc:
        return f"unavailable:{type(exc).__name__}:{exc}"


def _method_name(value: Any) -> str:
    if value is None:
        return "missing"
    return str(getattr(value, "__qualname__", None) or getattr(value, "__name__", None) or type(value).__name__)


def _optional_int(value: Any) -> int | None:
    try:
        result = int(value)
        return result if result > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def inspect_vae_capabilities(vae: Any) -> VAECapabilities:
    """Discover public VAE behavior without making introspection mandatory.

    The bridge never infers latent dimensionality from channel count or model
    name. Optional attributes are observations, not assumptions; decoder
    tensor behavior is additionally verified from actual returned tensors.
    """
    encode, encode_error = _safe_getattr(vae, "encode")
    decode, decode_error = _safe_getattr(vae, "decode")
    metadata_errors: list[str] = []

    def read_optional(name: str) -> Any:
        value, error = _safe_getattr(vae, name)
        if error:
            metadata_errors.append(f"{name}={error}")
        return value

    latent_dim_value = read_optional("latent_dim")
    not_video_value = read_optional("not_video")
    channels_value = read_optional("latent_channels")
    if channels_value is None:
        channels_value = read_optional("z_channels")
    device_value = read_optional("device")
    dtype_value = read_optional("dtype")
    offload_value = read_optional("offload_device")
    encode_layout = read_optional("encode_input_layout")
    decode_layout = read_optional("decode_output_layout")
    if decode_layout is None:
        decode_layout = read_optional("output_layout")

    alternatives = []
    for name in _DECODER_ALTERNATIVES:
        method, error = _safe_getattr(vae, name)
        if callable(method):
            alternatives.append(f"{name}:{_method_name(method)}")
        elif error:
            alternatives.append(f"{name}:access_error={error}")

    return VAECapabilities(
        vae_class=f"{type(vae).__module__}.{type(vae).__qualname__}",
        vae_mro=" -> ".join(f"{c.__module__}.{c.__qualname__}" for c in type(vae).__mro__),
        encode_callable=callable(encode),
        decode_callable=callable(decode),
        encode_attribute_type=type(encode).__name__ if encode is not None else "missing",
        decode_attribute_type=type(decode).__name__ if decode is not None else "missing",
        encode_attribute_error=encode_error,
        decode_attribute_error=decode_error,
        encode_method=_method_name(encode),
        decode_method=_method_name(decode),
        encode_signature=_safe_signature(encode),
        decode_signature=_safe_signature(decode),
        latent_dim=_optional_int(latent_dim_value),
        not_video=not_video_value if isinstance(not_video_value, bool) else None,
        latent_channels=_optional_int(channels_value),
        device="not_exposed" if device_value is None else str(device_value),
        dtype="not_exposed" if dtype_value is None else str(dtype_value),
        offload_device="not_exposed" if offload_value is None else str(offload_value),
        decoder_alternatives=";".join(alternatives) if alternatives else "none_detected",
        metadata_access_errors=";".join(metadata_errors) if metadata_errors else "none",
        declared_encode_input_layout=str(encode_layout).upper() if encode_layout else "BHWC",
        declared_decode_output_layout=str(decode_layout).upper() if decode_layout else "auto",
    )


def _extract_tensor(result: Any, operation: str) -> torch.Tensor:
    if isinstance(result, (tuple, list)):
        if not result:
            raise TypeError(f"VAE {operation}() returned an empty tuple/list.")
        result = result[0]
    if not isinstance(result, torch.Tensor):
        raise TypeError(f"VAE {operation}() must return a tensor; got {type(result).__name__}.")
    return result


def _canonical_bhwc_images(images: torch.Tensor, layout: str = "BHWC") -> torch.Tensor:
    """Normalize a single image or image batch to the public ComfyUI BHWC API."""
    if not isinstance(images, torch.Tensor):
        raise TypeError("VAE bridge images must be a torch.Tensor.")
    if images.ndim == 3:
        images = images.unsqueeze(0)
    elif images.ndim != 4:
        raise ValueError(f"VAE image input must be HWC/BHWC or BCHW; got {tuple(images.shape)}.")

    layout = str(layout or "BHWC").upper()
    if layout == "BCHW":
        if images.shape[1] not in _CHANNEL_COUNTS:
            raise ValueError(f"Declared BCHW encoder input has no supported channel axis: {tuple(images.shape)}.")
        images = images.permute(0, 2, 3, 1)
    elif layout == "BHWC":
        if images.shape[-1] not in _CHANNEL_COUNTS:
            raise ValueError(f"Declared BHWC encoder input has no supported channel axis: {tuple(images.shape)}.")
    else:
        raise ValueError(f"Unsupported declared VAE encode input layout {layout!r}; use BHWC or BCHW.")
    if min(int(v) for v in images.shape) < 1:
        raise ValueError(f"VAE image input has an empty dimension: {tuple(images.shape)}.")
    return images.contiguous()


def canonicalize_latents(latents: torch.Tensor, expected_batch: int) -> torch.Tensor:
    """Validate encoded BCHW/BCTHW latents without dropping singleton time axes."""
    if latents.ndim == 3:
        if int(expected_batch) != 1:
            raise ValueError(
                "VAE encode() returned an unbatched [C,H,W] latent for a multi-image request; "
                f"expected_batch={expected_batch}."
            )
        latents = latents.unsqueeze(0)
    if latents.ndim not in (4, 5):
        raise ValueError(
            "VAE encode() must return BCHW image latents or BCTHW video latents; "
            f"got shape {tuple(latents.shape)}."
        )
    if min(int(v) for v in latents.shape) < 1:
        raise ValueError(f"VAE encode() returned an empty latent dimension: {tuple(latents.shape)}.")
    if int(latents.shape[0]) != int(expected_batch):
        raise ValueError(
            "VAE changed the encoder batch size: "
            f"expected {expected_batch}, received {int(latents.shape[0])}, latent_shape={tuple(latents.shape)}."
        )
    return latents


def encode_images(
    vae: Any,
    images: torch.Tensor,
    *,
    tracker: Any | None = None,
    diagnostics: dict | None = None,
    fallback: bool = True,
    operation: str = "vae.encode",
) -> torch.Tensor:
    """Encode BHWC image samples while preserving their independent identity.

    Known temporal VAEs (latent_dim=3, not_video=False) receive each still image
    independently from the outset. A multi-image BHWC batch would otherwise be
    interpreted by ComfyUI's temporal wrapper as one video sequence. Other VAEs
    retain the normal batched path, with single-image recovery for unexpected
    batch rejection or malformed output.
    """
    caps = inspect_vae_capabilities(vae)
    if not caps.encode_callable:
        raise RuntimeError(
            "Connected VAE has no callable encode() method: "
            f"vae_class={caps.vae_class}, attribute_type={caps.encode_attribute_type}, "
            f"attribute_error={caps.encode_attribute_error or 'none'}."
        )
    pixels = _canonical_bhwc_images(images, caps.declared_encode_input_layout)
    expected_batch = int(pixels.shape[0])
    encoder, _ = _safe_getattr(vae, "encode")

    def _encode_once(batch: torch.Tensor) -> torch.Tensor:
        if tracker is not None:
            tracker.before_encode()
        if diagnostics is not None:
            diagnostics["encode_calls_attempted"] = diagnostics.get("encode_calls_attempted", 0) + 1
        try:
            with torch.no_grad():
                result = encoder(batch)
            latent = _extract_tensor(result, "encode")
            if tracker is not None:
                tracker.after_encode(latent)
            return canonicalize_latents(latent, int(batch.shape[0]))
        except Exception:
            if diagnostics is not None:
                diagnostics["encode_calls_failed"] = diagnostics.get("encode_calls_failed", 0) + 1
            raise
        finally:
            if diagnostics is not None:
                # A returned call is counted separately from attempted/failed.
                pass

    # ComfyUI's 3D VAE wrapper maps a BHWC image batch to a temporal sequence
    # when latent_dim=3 and not_video=False. Wan-style encoders can downsample
    # that sequence's time axis, so four unrelated calibration stills may come
    # back as one source sample. This is a known input semantic, not a failed
    # batch attempt: dispatch images separately and concatenate only on the
    # returned latent batch axis.
    temporal_image_batch = caps.latent_dim == 3 and caps.not_video is False
    if temporal_image_batch and expected_batch > 1:
        reason = "temporal_vae_image_batch_semantics"
        if diagnostics is not None:
            diagnostics["encode_policy_splits"] = diagnostics.get("encode_policy_splits", 0) + 1
            diagnostics["encode_policy_single_calls"] = diagnostics.get("encode_policy_single_calls", 0) + expected_batch
            diagnostics["encode_policy_reason"] = reason
        if tracker is not None and hasattr(tracker, "record_encode_policy_split"):
            tracker.record_encode_policy_split(expected_batch, reason)
        log.debug(
            "[Zuanfilm.Emulsion][bridge][encode] ENCODE_POLICY mode=independent_images "
            "reason=%s operation=%s requested_batch=%d latent_dim=%d not_video=%s.",
            reason, operation, expected_batch, caps.latent_dim, caps.not_video,
        )
        singles: list[torch.Tensor] = []
        for index in range(expected_batch):
            try:
                single = _encode_once(pixels[index:index + 1])
            except Exception as exc:
                log.exception(
                    "[Zuanfilm.Emulsion][bridge][encode] POLICY_SINGLE_FAILED operation=%s "
                    "source_index=%d requested_batch=%d reason=%s.",
                    operation, index, expected_batch, reason,
                )
                raise RuntimeError(
                    "VAE bridge independent-image encoding failed for a temporal VAE. "
                    f"operation={operation}, source_index={index}, requested_batch={expected_batch}, "
                    f"reason={reason}, error={type(exc).__name__}: {exc}."
                ) from exc
            if diagnostics is not None:
                diagnostics["encode_calls_returned"] = diagnostics.get("encode_calls_returned", 0) + 1
            singles.append(single)
        try:
            combined = canonicalize_latents(torch.cat(singles, dim=0), expected_batch)
        except Exception as exc:
            raise RuntimeError(
                "VAE bridge could not combine independent temporal-VAE image latents while preserving "
                f"the source-image batch axis: {exc}"
            ) from exc
        if tracker is not None and hasattr(tracker, "record_encode_policy_complete"):
            tracker.record_encode_policy_complete(combined)
        log.debug(
            "[Zuanfilm.Emulsion][bridge][encode] ENCODE_POLICY_COMPLETE mode=independent_images "
            "operation=%s source_images=%d encoder_calls=%d latent_shape=%s temporal_frames=%d.",
            operation, expected_batch, expected_batch, tuple(int(v) for v in combined.shape),
            int(combined.shape[2]) if combined.ndim == 5 else 1,
        )
        return combined

    try:
        latent = _encode_once(pixels)
        if diagnostics is not None:
            diagnostics["encode_calls_returned"] = diagnostics.get("encode_calls_returned", 0) + 1
        return latent
    except Exception as batch_error:
        if not fallback or expected_batch <= 1:
            raise
        if diagnostics is not None:
            diagnostics["fallback_batches"] = diagnostics.get("fallback_batches", 0) + 1
        if tracker is not None and hasattr(tracker, "record_encode_batch_fallback"):
            tracker.record_encode_batch_fallback(batch_error)
        log.warning(
            "[Zuanfilm.Emulsion][bridge][encode] BATCH_REJECTED operation=%s requested_batch=%d "
            "reason=%s: %s; retrying each image independently.",
            operation, expected_batch, type(batch_error).__name__, batch_error,
        )
        singles: list[torch.Tensor] = []
        for index in range(expected_batch):
            if diagnostics is not None:
                diagnostics["fallback_single_calls"] = diagnostics.get("fallback_single_calls", 0) + 1
            if tracker is not None and hasattr(tracker, "record_encode_single_retry"):
                tracker.record_encode_single_retry()
            try:
                single = _encode_once(pixels[index:index + 1])
                if diagnostics is not None:
                    diagnostics["encode_calls_returned"] = diagnostics.get("encode_calls_returned", 0) + 1
            except Exception as single_error:
                log.exception(
                    "[Zuanfilm.Emulsion][bridge][encode] SINGLE_FAILED operation=%s source_index=%d "
                    "requested_batch=%d error_type=%s.",
                    operation, index, expected_batch, type(single_error).__name__,
                )
                raise RuntimeError(
                    "VAE bridge encoding failed for both batched and single-image execution. "
                    f"operation={operation}, requested_batch={expected_batch}, failed_single_index={index}, "
                    f"batched_error={type(batch_error).__name__}: {batch_error}, "
                    f"single_error={type(single_error).__name__}: {single_error}."
                ) from single_error
            singles.append(single)
        try:
            combined = torch.cat(singles, dim=0)
            combined = canonicalize_latents(combined, expected_batch)
        except Exception as exc:
            raise RuntimeError(
                "VAE bridge could not concatenate recovered single-image latents while preserving "
                f"the original sample count and temporal layout: {exc}"
            ) from exc
        if tracker is not None and hasattr(tracker, "record_encode_fallback_complete"):
            tracker.record_encode_fallback_complete(expected_batch, combined)
        log.info(
            "[Zuanfilm.Emulsion][bridge][encode] FALLBACK_COMPLETE operation=%s requested_batch=%d "
            "single_encodes=%d latent_shape=%s temporal_frames=%d.",
            operation, expected_batch, expected_batch, tuple(int(v) for v in combined.shape),
            int(combined.shape[2]) if combined.ndim == 5 else 1,
        )
        return combined


def pool_latent_windows(latents: torch.Tensor, patch_size: int) -> torch.Tensor:
    """Return one spatially pooled vector per source image, averaging video frames.

    The temporal axis is retained in ``latents`` and only reduced for this
    specific calibration statistic. The package-native patchification path
    supports odd spatial dimensions and restores input layouts when needed.
    """
    from .patches import patchify_latents

    latents = canonicalize_latents(latents, int(latents.shape[0]))
    patches, _layout = patchify_latents(latents, int(patch_size))
    means = patches.mean(dim=1)
    if latents.ndim == 5:
        batch, _channels, frames, _height, _width = latents.shape
        means = means.reshape(batch, frames, -1).mean(dim=1)
    return means.detach().to(device="cpu", dtype=torch.float32)


def prepare_decoder_latents(
    vae: Any, latents: torch.Tensor, *, capabilities: VAECapabilities | None = None
) -> tuple[torch.Tensor, str]:
    """Adapt still-image/video latents to the observed public decoder contract.

    ComfyUI's 3D still-image VAE wrappers advertise ``latent_dim=3`` and
    ``not_video=True`` while image-mode LCS latents remain BCHW. They require
    the explicit singleton temporal dimension. A 3D still-image VAE refuses
    multi-frame data; true-video wrappers retain BCTHW unchanged. A 2D decoder
    receiving a singleton-time tensor is normalized back to BCHW; multi-frame
    input is rejected rather than silently dropping frames.
    """
    if not isinstance(latents, torch.Tensor):
        raise TypeError("Decoder latents must be a torch.Tensor.")
    if latents.ndim == 3:
        latents = canonicalize_latents(latents, 1)
    elif latents.ndim in (4, 5):
        latents = canonicalize_latents(latents, int(latents.shape[0]))
    else:
        raise ValueError(
            "Decoder latents must be unbatched CHW, batched BCHW or video BCTHW; "
            f"got shape {tuple(latents.shape)}."
        )
    caps = capabilities or inspect_vae_capabilities(vae)
    source_shape = tuple(int(v) for v in latents.shape)
    if latents.ndim == 4 and caps.latent_dim == 3 and caps.not_video is True:
        return latents.unsqueeze(2), "BCHW_to_BC1HW_for_3d_still_vae"
    if latents.ndim == 5 and caps.latent_dim == 3 and caps.not_video is True:
        if int(latents.shape[2]) != 1:
            raise ValueError(
                "A 3D still-image VAE declaring not_video=True cannot consume a multi-frame BCTHW latent; "
                f"received {source_shape}."
            )
        return latents, "BC1HW_preserved_for_3d_still_vae"
    if latents.ndim == 5 and caps.latent_dim == 2:
        if int(latents.shape[2]) != 1:
            raise ValueError(
                "A 2D VAE decoder cannot consume a multi-frame BCTHW latent without an explicit frame policy; "
                f"received {source_shape}."
            )
        return latents[:, :, 0], "BC1HW_to_BCHW_for_2d_vae"
    return latents, "unchanged"


def _declared_output_layout(vae: Any) -> str:
    caps = inspect_vae_capabilities(vae)
    layout = caps.declared_decode_output_layout.upper().replace("_TO_", "")
    aliases = {
        "BHWC": "BHWC", "BCHW": "BCHW",
        "BTHWC": "BTHWC", "BCTHW": "BCTHW",
    }
    if layout == "AUTO":
        return "auto"
    if layout not in aliases:
        raise ValueError(
            "VAE declared an unsupported decode_output_layout. "
            f"Supported layouts are BHWC, BCHW, BTHWC and BCTHW; got {layout!r}."
        )
    return aliases[layout]


@dataclass(frozen=True)
class DecodedBatch:
    """Normalized decoded pixels plus the original image/video grouping."""

    pixels: torch.Tensor  # [B*T,C,H,W]
    raw: torch.Tensor
    layout: str
    batch_size: int
    frames_per_sample: int
    input_adapter: str


def normalize_decoded_output(
    decoded: torch.Tensor,
    *,
    expected_batch: int,
    declared_layout: str = "auto",
) -> DecodedBatch:
    """Normalize supported decoder output layouts without dropping frames."""
    if not isinstance(decoded, torch.Tensor):
        raise TypeError(f"VAE decode() must return a tensor; got {type(decoded).__name__}.")
    if not torch.isfinite(decoded).all().item():
        raise ValueError("VAE decode() produced NaN or infinite values.")
    layout = str(declared_layout or "auto").upper()
    if layout in ("", "AUTO"):
        layout = "auto"
    raw_shape = tuple(int(v) for v in decoded.shape)

    if decoded.ndim == 4:
        batch, a, b, c = raw_shape
        if batch != int(expected_batch):
            raise ValueError(
                f"VAE decoder changed batch size: expected {expected_batch}, received {batch}, shape={raw_shape}."
            )
        if layout == "auto":
            chw = a in _CHANNEL_COUNTS
            hwc = c in _CHANNEL_COUNTS
            if chw and hwc:
                # Resolve only when one candidate leaves both spatial axes in
                # the conventional image-size range. Otherwise require an
                # explicit declaration rather than guessing.
                if a > 4 and b > 4:
                    layout = "BHWC"
                elif b > 4 and c > 4:
                    layout = "BCHW"
                else:
                    raise ValueError(
                        "Ambiguous 4D VAE decoder output layout: expose "
                        "vae.decode_output_layout as BCHW or BHWC; "
                        f"shape={raw_shape}."
                    )
            elif hwc:
                layout = "BHWC"
            elif chw:
                layout = "BCHW"
            else:
                raise ValueError(f"VAE decoder output has no recognizable channel axis: {raw_shape}.")
        if layout == "BHWC":
            if c not in _CHANNEL_COUNTS:
                raise ValueError(f"Declared BHWC decoder output has invalid channel count: {raw_shape}.")
            pixels = decoded.permute(0, 3, 1, 2)
        elif layout == "BCHW":
            if a not in _CHANNEL_COUNTS:
                raise ValueError(f"Declared BCHW decoder output has invalid channel count: {raw_shape}.")
            pixels = decoded
        else:
            raise ValueError(f"Declared layout {layout!r} does not match a 4D decoder output.")
        frames = 1
    elif decoded.ndim == 5:
        batch, a, b, c, d = raw_shape
        if batch != int(expected_batch):
            raise ValueError(
                f"VAE decoder changed batch size: expected {expected_batch}, received {batch}, shape={raw_shape}."
            )
        if layout == "auto":
            bthwc = d in _CHANNEL_COUNTS
            bcthw = a in _CHANNEL_COUNTS
            if bthwc and bcthw:
                # A still-image 3D VAE returns B,1,H,W,C: axis 1 is the
                # singleton frame count, not a channel dimension. Prefer
                # BTHWC only when the two middle spatial dimensions are both
                # image-sized; otherwise the layout remains ambiguous.
                if b > 4 and c > 4:
                    layout = "BTHWC"
                else:
                    raise ValueError(
                        "Ambiguous 5D VAE decoder output layout: expose "
                        "vae.decode_output_layout as BCTHW or BTHWC; "
                        f"shape={raw_shape}."
                    )
            elif bthwc:
                layout = "BTHWC"
            elif bcthw:
                layout = "BCTHW"
            else:
                raise ValueError(f"VAE decoder output has no recognizable channel axis: {raw_shape}.")
        if layout == "BTHWC":
            if d not in _CHANNEL_COUNTS:
                raise ValueError(f"Declared BTHWC decoder output has invalid channel count: {raw_shape}.")
            batch, frames, height, width, channels = raw_shape
            pixels = decoded.reshape(batch * frames, height, width, channels).permute(0, 3, 1, 2)
        elif layout == "BCTHW":
            if a not in _CHANNEL_COUNTS:
                raise ValueError(f"Declared BCTHW decoder output has invalid channel count: {raw_shape}.")
            batch, channels, frames, height, width = raw_shape
            pixels = decoded.permute(0, 2, 1, 3, 4).reshape(batch * frames, channels, height, width)
        else:
            raise ValueError(f"Declared layout {layout!r} does not match a 5D decoder output.")
    else:
        raise ValueError(
            "VAE decode() must return BHWC, BCHW, BTHWC or BCTHW; "
            f"got shape {raw_shape}."
        )

    if pixels.shape[1] == 1:
        pixels = pixels.expand(-1, 3, -1, -1)
    elif pixels.shape[1] == 4:
        pixels = pixels[:, :3]
    pixels = pixels.to(torch.float32)
    minimum = float(pixels.amin().item())
    maximum = float(pixels.amax().item())
    if minimum < -0.05 and maximum <= 1.05:
        pixels = (pixels + 1.0) * 0.5
    pixels = pixels.clamp(0.0, 1.0)
    return DecodedBatch(
        pixels=pixels,
        raw=decoded,
        layout=f"{layout}_to_BCHW" if layout in ("BHWC", "BTHWC") else layout,
        batch_size=int(expected_batch),
        frames_per_sample=int(frames),
        input_adapter="unchanged",
    )


def decode_latents(
    vae: Any,
    latents: torch.Tensor,
    *,
    tracker: Any | None = None,
    operation: str = "vae.decode",
) -> DecodedBatch:
    """Decode an image/video latent batch through the public decoder contract."""
    caps = inspect_vae_capabilities(vae)
    if not caps.decode_callable:
        raise RuntimeError(
            "Connected VAE has no callable decode() method: "
            f"vae_class={caps.vae_class}, attribute_type={caps.decode_attribute_type}, "
            f"attribute_error={caps.decode_attribute_error or 'none'}, "
            f"alternatives={caps.decoder_alternatives}."
        )
    decoder, _ = _safe_getattr(vae, "decode")
    decoder_latents, adapter = prepare_decoder_latents(vae, latents, capabilities=caps)
    if adapter != "unchanged":
        log.info(
            "[Zuanfilm.Emulsion][bridge][decode] INPUT_ADAPTED operation=%s rule=%s source_shape=%s decoder_shape=%s.",
            operation, adapter, tuple(int(v) for v in latents.shape), tuple(int(v) for v in decoder_latents.shape),
        )
    if tracker is not None:
        tracker.before_decode(operation, decoder_latents)
    try:
        with torch.no_grad():
            decoded = _extract_tensor(decoder(decoder_latents), "decode")
        normalized = normalize_decoded_output(
            decoded,
            expected_batch=int(decoder_latents.shape[0]),
            declared_layout=caps.declared_decode_output_layout,
        )
    except Exception as exc:
        log.exception(
            "[Zuanfilm.Emulsion][bridge][decode] FAILED operation=%s vae=%s input_shape=%s "
            "decoder_shape=%s output_layout=%s error_type=%s.",
            operation, caps.vae_class, tuple(int(v) for v in latents.shape),
            tuple(int(v) for v in decoder_latents.shape), caps.declared_decode_output_layout,
            type(exc).__name__,
        )
        raise
    normalized = DecodedBatch(
        pixels=normalized.pixels,
        raw=normalized.raw,
        layout=normalized.layout,
        batch_size=normalized.batch_size,
        frames_per_sample=normalized.frames_per_sample,
        input_adapter=adapter,
    )
    if tracker is not None:
        tracker.after_decode(normalized.raw, normalized.pixels, normalized.layout)
        if hasattr(tracker, "record_decode_contract"):
            tracker.record_decode_contract(adapter, normalized.frames_per_sample)
    log.info(
        "[Zuanfilm.Emulsion][bridge][decode] OUTPUT_NORMALIZED operation=%s raw_shape=%s layout=%s "
        "normalized_shape=%s samples=%d frames_per_sample=%d.",
        operation, tuple(int(v) for v in decoded.shape), normalized.layout,
        tuple(int(v) for v in normalized.pixels.shape), normalized.batch_size,
        normalized.frames_per_sample,
    )
    return normalized


def mean_per_source_sample(values: torch.Tensor, batch_size: int) -> torch.Tensor:
    """Average any decoded frame-level vector back to one value per source sample."""
    values = values.reshape(-1)
    batch_size = int(batch_size)
    if batch_size < 1 or values.numel() % batch_size:
        raise ValueError(
            f"Decoded frame metrics cannot map to source batch {batch_size}: {values.numel()} values."
        )
    frames = values.numel() // batch_size
    return values.reshape(batch_size, frames).mean(dim=1)
