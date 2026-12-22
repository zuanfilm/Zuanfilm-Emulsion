# VAE-Agnostic Bridge

**Public transport contract · Still-image calibration**

`emulsion/vae_bridge.py` centralizes the public VAE encode/decode boundary used by VAE color, Soft Focus and Texture calibration. It is a capability-driven transport adapter, not a model-family allowlist and not a video-processing engine.

## 1. Scope and boundary

The public Zuanfilm Emulsion grading pipeline accepts still-image latents. After the active model's latent-format `process_out()` call, the runtime accepts BCHW or a 5D tensor with exactly one temporal frame. Canonical BCTHW singleton wrappers and uniquely identifiable 5D wrappers with the singleton time axis in another position are first converted to canonical BCTHW, then the verified `T=1` axis is squeezed. The public photographic transforms therefore always receive BCHW. The exact original 5D layout is restored before `process_in()`. Multi-frame/video latent tensors are rejected before the photographic transform.

Some still-image VAEs expose their image through a 3D wrapper with a singleton temporal dimension. That wrapper is a transport representation for one image; it does not indicate multi-frame support. The sampler adapter applies the same principle to model `process_out()` results: a single-frame 5D wrapper is accepted regardless of VAE label, reduced to BCHW only for the still-image transform, and restored before `process_in()`, while a multi-frame sequence remains unsupported. The VAE bridge may also restore `[B,C,1,H,W]` at the decoder boundary when `latent_dim=3` and `not_video=True`, then normalizes the decoded still-image batch for calibration metrics.

## 2. Capability discovery

The bridge records callable status for public `encode()` and `decode()` methods and observes optional metadata when available:

- `latent_dim` and `not_video`;
- latent channel count (`latent_channels` or `z_channels`);
- device and exposed dtype;
- declared encode input and decode output layouts.

Metadata is diagnostic context. Actual tensors determine whether a call is accepted. Missing optional metadata is recorded as unknown; the bridge does not invent a layout from a filename, class name or channel count.

## 3. Encode behavior

Calibration stimuli are still images in BHWC layout unless an explicit input-layout declaration authorizes a different representation. The bridge validates that `encode()` returns a tensor with a supported image representation and preserves the requested source-image batch.

For a known 3D wrapper where a BHWC input batch could be interpreted as one temporal sequence, independent calibration stills are encoded separately. Each result is checked before the results are concatenated along the source-image batch axis. For other VAEs, the bridge may use a normal batch encode and, after a bounded failure or malformed result, retry the source images individually. A rejected batch is discarded; partial results are not combined with recovered outputs.

## 4. Decode behavior

Decoder-backed Soft Focus and Texture measurements use the public `vae.decode()` method. A singleton temporal axis is added or removed only when the VAE's declared still-image contract authorizes it. Ambiguous layouts require an explicit declaration; ambiguous tensors are not guessed into BCHW.

Returned decoded images are normalized into the layout expected by calibration metrics. Source-image batch and any singleton wrapper dimension remain distinct observations during validation. A multi-frame decoded sequence is not treated as a still image or flattened into a synthetic image batch.

Decoder-like alternatives such as tiled decode may be recorded for observability, but the bridge does not call an alternative merely because the method exists. Its signature, layout and semantics would require an independently validated contract.

## 5. Failure and fallback policy

A missing decoder can leave the color profile available while decoder-dependent detail/tonal measurements are marked unavailable or use a clearly labeled, bounded geometry estimate where the implementation permits it. Estimated or partial results are not called decoder-verified. Encode/decode exceptions, malformed ranks, empty dimensions, mismatched batch counts and non-finite measurements are recorded with the affected operation and status.

The bridge changes tensor transport only. It does not modify PCA or supervised semantic-hue fitting, film response equations, Anti-AI coefficients, Soft Focus direction, Texture bands, VAE weights or sampler scheduling.

## 6. Profile isolation

Every VAE color profile is bound to the exact connected VAE fingerprint. The shared detail profile is bound to both that fingerprint and the source color-profile identity. The cache policy checks these identities and schema versions before reusing an artifact. Similar filenames, channel counts or class names are not a basis for profile reuse.

For current production calibration counts and the Qwen Image 2.1 exact-fingerprint semantic-hue route, see [Calibration Protocols](calibration-protocols.md) and [Qwen Image 2.1](qwen-image-2.1.md).
