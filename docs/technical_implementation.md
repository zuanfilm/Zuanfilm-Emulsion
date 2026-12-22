# Zuanfilm Emulsion — Technical Implementation

**Public implementation reference · 0.9.33-alpha.1.post46 · Image workflow**

This document describes the production image-grading path shipped in the public GitHub distribution. It is aligned to the `0.9.33-alpha.1.post46` source tree and the public contracts `LCS_DESC@1.1.0`, `LCS_PROFILE@1.4.0`, `LCS_SHARPNESS_PROFILE@13.0.0`, `LCS_TONAL_COMPENSATION@1.3.0`, and `LCS_REPORT@1.3.0`.

The post45 release corrected a frontend combo-dropdown compatibility regression. Post46 updates documentation, adds ten workflow examples to the GitHub source archive and Comfy Registry package, and adds a repository-only project pitch; the grading, calibration, latent transforms and sampler contracts described below are unchanged.

The public package is intentionally an **image-only ComfyUI extension**. It registers one grading node, five built-in Atlas collection nodes, and one Atlas Switch. Multi-frame sequence processing is outside the public runtime contract. Research-only UI nodes, automated test suites, development tools, and calibration fixture examples are not included in this distribution. Ten user-facing ComfyUI workflow JSONs are included under `workflows/`; the independent `pitch.md` remains in the GitHub repository but is not part of the Comfy Registry pack. The MiniMax H3 Image entry in the compatibility record refers to a still-image workflow.

`README.md` is the user-facing installation and operation guide. `docs/architecture.md` describes component boundaries. `docs/vae-agnostic-bridge.md`, `docs/calibration-protocols.md`, `docs/texture.md`, and `docs/qwen-image-2.1.md` provide focused subsystem detail. This document consolidates the production runtime contracts and their interactions.

## 1. Public runtime boundary

### 1.1 Public ComfyUI graph

The standard workflow connects the `MODEL` and the exact `VAE` used by the model's image decode path to **Zuanfilm Emulsion**. An optional `Films Atlas` input accepts the portable `LCS_DESC` mapping emitted by a built-in or compatible external Atlas node. The node returns a modified `MODEL` and a `STRING` output named `report`.

The public registry contains seven classes:

| Node | Responsibility |
|---|---|
| Zuanfilm Emulsion | Unified image-grading, VAE-profile orchestration and sampler integration |
| Top Color Movie Films | Emits one of 100 portable movie-look descriptors |
| 90s Movie Films | Emits one of 100 portable movie-look descriptors |
| Top Horror Movies | Emits one of 100 portable movie-look descriptors |
| Top Action Movies | Emits one of 100 portable movie-look descriptors |
| Sci-Fi Movies | Emits one of 150 portable movie-look descriptors |
| Zuanfilm Atlas Switch | Selects one connected Atlas source and one descriptor without mutating it |

VAE color calibration and shared detail calibration are internal services called by Zuanfilm Emulsion. They are not separate nodes in the public picker. Diagnostic and research node registrations remain in the maintainer workspace, not in the public registry.

### 1.2 Sampler execution boundary

Zuanfilm Emulsion clones the connected ComfyUI model patcher and installs one post-CFG sampler callback. At each callback, the runtime:

1. Resolves the callback's sigma against the sampler's actual sigma schedule. It does not guess a step index when the schedule cannot be resolved.
2. Passes through callbacks outside the configured inclusive, zero-based `Start Step` / `End Step` window.
3. Obtains the active model's `latent_format` and converts the denoised prediction to the transform representation with `process_out()`.
4. Applies the calibrated LCS film/Atlas response and optional Anti-AI correction.
5. Applies Soft Focus and then Texture when either effect is active and its matching detail profile is available.
6. Converts the result back through `process_in()` and returns the modified denoised prediction to the sampler.

The runtime requires callable `process_out()` and `process_in()` methods on the active model's latent-format adapter. The adapter class name is reported as observed ComfyUI runtime context; it is not used as a substitute for VAE fingerprint identity.

The public grading path accepts still images only. After `process_out()`, the sampler hook accepts BCHW or a 5D latent with exactly one temporal frame. The canonical ComfyUI form is BCTHW with `T=1`; identifiable BTCHW and BTHWC singleton wrappers are also recognized using the connected VAE profile's channel count. Each accepted 5D wrapper is first reordered to canonical BCTHW, then the verified singleton temporal axis is squeezed so **all public photographic transforms receive BCHW**. Before `process_in()`, the hook restores the singleton axis and the exact original 5D axis order, preserving adapter expectations, batch, channels, spatial dimensions, dtype and device. A 5D tensor with more than one temporal frame is rejected explicitly. The public image path does not apply temporal filtering, frame-to-frame stabilization, video modulation or audio handling.

### 1.3 VAE bridge

`emulsion/vae_bridge.py` centralizes calibration-time encode/decode transport. It treats optional VAE wrapper metadata as observations and validates actual returned tensors before accepting them. The bridge accounts for image batch size, tensor rank, channel count and declared input/output layout.

For known 3D VAE wrappers that interpret a BHWC batch as a temporal sequence, calibration still images are sent individually and then reassembled along the source-image batch axis. An unexpected batch result is discarded before a bounded per-image recovery attempt. A failed or malformed individual sample prevents a partial batch from being retained.

When a still-image VAE declares a singleton temporal boundary, the bridge can add or remove that singleton dimension only where the declared contract authorizes it. It does not collapse a multi-frame sequence into one image. Decoded calibration output is normalized to the layout needed by measurement code while source batch and decoded-frame observations remain separately recorded. Decoder-like alternatives are recorded for diagnosis but are not invoked as a fallback merely because they exist.

## 2. VAE identity and calibration policy

### 2.1 Fingerprint-scoped profiles

Calibration is performed against the exact connected VAE, not a checkpoint label, filename, model family or latent channel count. The persistent fingerprint is derived deterministically from the VAE state: sorted tensor identities, shapes and dtypes, plus bounded evenly spaced tensor-value samples. It is a profile/cache identity, not a complete byte-for-byte checksum of every weight.

The public **Zuanfilm Emulsion** node exposes `MODEL`, `VAE` and optional `Films Atlas` inputs; it does **not** expose an `LCS_PROFILE` or semantic-hue calibration socket. The node calls the internal VAE calibration service itself. `calibration_policy_for_fingerprint()` selects the protocol from the exact VAE fingerprint, and the selected service either reuses a fully validated cache or performs the required measurement before the sampler hook is installed. This keeps calibration reproducible and prevents external profile injection from bypassing the profile/cache acceptance path.

A color profile is not silently transferred between different VAE fingerprints. The detail profile also depends on the identity of its source color profile. Same-process Python VAE object identity may appear in a runtime report to explain object continuity during one prompt; it is ephemeral diagnostic context, not a persistent cache key.

### 2.2 Production protocol selection

`emulsion/calibration_protocols.py` owns the fingerprint policy. The default for new or otherwise unreviewed VAE fingerprints is OKLCH V2. The standard OKLCH V2 protocol uses 512 deterministic training stimuli and 128 independent held-out stimuli. The exact Z-Image Turbo fingerprint `62c3219dde05b7ec` retains the legacy HSV protocol as an evidence-based exception. The exact Qwen Image 2.1 fingerprint `720bc47b46da9133` selects the supervised semantic-hue OKLCH V2 protocol.

The Qwen exception is selected by exact VAE fingerprint only. A different Qwen checkpoint, VAE file or VAE fingerprint is a separate calibration identity and follows the general fingerprint policy unless independently evaluated. The internal supervised semantic-hue method fits the three-axis latent basis to sRGB-derived OKLab targets, evaluates ridge/chroma candidates, compares PCA as a diagnostic baseline, and accepts a candidate only when semantic anchor geometry and independent holdout gates pass. It fails closed rather than persisting an unaccepted candidate. The details belong to the maintainer calibration record; the public runtime simply selects the protocol automatically and does not expose its profile as a graph socket.

### 2.3 Qwen Image 2.1 host evidence

The accepted Qwen Image 2.1 run used fingerprint `720bc47b46da9133`, 512 training stimuli and 128 disjoint holdout stimuli. The selected candidate was `supervised_oklab_ridge_1e-05_chroma_0.5`:

| Holdout diagnostic | Recorded result |
|---|---:|
| Chromatic samples used for hue statistics | 101 |
| Median semantic-hue error | 2.6549° |
| 95th-percentile semantic-hue error | 8.3644° |
| Maximum semantic-hue error | 19.1488° |
| Normalized OKLab target RMSE | 0.04136 |
| Cyclic semantic anchor geometry | Valid |
| PCA baseline semantic anchor geometry | Invalid |

The owner-provided final ComfyUI runtime report for the same workflow records `status=complete`, eight post-CFG callback invocations, two active sampling steps (6 and 7), zero failed steps, no runtime errors, and all four finite-value checks passing. The runtime adapter was `QwenImage21`; the observed latent shape was `[1,64,68,120]`, with float32 processing on CUDA. The report also records that the accepted profile was bound to the same connected VAE object used by the prompt.

These results establish host-functional calibration handoff and sampler execution for that exact workflow/VAE identity. The recorded post36 run used the then-current maintainer profile-handoff path. Post39 removes external profile injection from the public graph and invokes the same exact-fingerprint calibration service automatically; a fresh owner ComfyUI run of the no-socket public workflow is still recommended before claiming that revised graph contract has been rerun on the host. The results do not constitute a blanket guarantee for all Qwen variants, samplers, ComfyUI builds or scenes, and they do not replace matched photographic output review. In particular, the host run used Soft Focus strength zero; it does not validate experimental Qwen-specific Soft Focus gain experiments.

The report's canonical held-out projection residual is a latent-subspace projection diagnostic, not decoded-image color error, perceptual Delta E or a photographic quality score. The transform preserves the orthogonal source-latent residual. Decoder-backed tonal compensation for the tested profile remains explicitly `bounded_partial`; unsupported tone/strength regions are not filled by extrapolated corrections.

## 3. Composite color profile

### 3.1 `LCS_PROFILE@1.4.0`

The composite `LCS_PROFILE` contains the canonical film-color basis, center, anchors, VAE fingerprint and independently calibrated compensation subprofiles. The canonical film basis uses 2×2 latent patches. The compensation bundle provides patch-size-specific bases for 1×1, 2×2, 3×3 and 4×4 windows so Anti-AI geometry does not reuse a basis whose flattened feature dimension is different.

For a flattened latent patch feature vector `p`, calibrated mean `μ`, and orthonormal three-column basis `B`:

\[
 c=(p-\mu)B,\qquad r=p-(\mu+cB^T)
\]

`c` is the calibrated three-dimensional color coordinate. `r` is the orthogonal residual. A photographic response changes the calibrated coordinates and reconstruction restores the original residual:

\[
 p'=\mu+c'B^T+r
\]

This is an empirical decomposition for the connected VAE. It is not a universal RGB/OKLab coordinate system and does not imply that every natural-image property is perfectly disentangled from color.

### 3.2 Compensation geometry

The composite profile stores independent compensation subprofiles for patch dimensions 1 through 4. A patch with latent channel count `C` and spatial size `P×P` has feature width:

\[
 D=C\cdot P^2
\]

A basis for one feature width is never silently reused for another. Stride changes the density of spatial windows, not the feature width. Normalized overlap-add reconstructs only the calibrated correction field; it does not average full latent patches or orthogonal residuals together.

## 4. Film response and Anti-AI

### 4.1 Film and Atlas response

The canonical film response operates on overlapping 2×2 spatial windows with stride 1. For each window it projects into the calibrated LCS, resolves lightness from the measured black/white anchors, separates the neutral axis from chroma, and evaluates the selected emulsion or portable `LCS_DESC` response. The manual controls refine the selected look rather than replacing its stock-specific response.

The runtime reconstructs only the LCS correction. A coverage-corrected normalized overlap-add combines neighboring window deltas and adds the resulting correction to the original latent. The source's orthogonal latent residual is not reconstructed from the local windows and remains carried by the input tensor.

`Film Strength` has one continuous global mapping in both Film Emulsions and Films Atlas modes: UI `0…100` maps linearly to `0…2×`. UI 50 is the nominal `1×` response. An emulsion or Atlas descriptor may impose a lower authored ceiling; no descriptor can exceed the global `2×` maximum.

### 4.2 Anti-AI stage

Anti-AI is a separate source-normalization correction in the calibrated LCS color coordinates. Its UI range `0…100` maps linearly to internal blend strength `0…1`; zero is an exact bypass. The selected `antiAI_space` controls only Anti-AI's patch geometry and does not change the canonical 2×2 film-transform geometry.

Supported geometries use patch sizes 1–4 with stride from 1 through the patch size. The default is 1×1 / stride 1. Each patch size resolves its own matching compensation subprofile from `LCS_PROFILE`. Where windows overlap, only the correction delta is normalized-overlap-added; original patches and orthogonal residuals are not averaged.

The current full-strength correction uses lightness retention `0.97`, zero global lightness offset, a restrained midtone pull of `0.055` around `0.50` with Gaussian sigma `0.30`, and chroma retention `0.90`. Public intensity blends the complete correction delta rather than changing those internal coefficients independently.

## 5. User controls and sampling window

`emulsion/controls.py` is the source of truth for the control-scale contract. `CONTROL_SCALE_VERSION` is 6, the global Film Strength maximum is `2.0`, and the default Film Strength UI value is 50.

| Control | UI range | Resolved range | Neutral / behavior |
|---|---:|---:|---|
| Film Strength | `0…100` | `0…2×` | `50 = 1×`; zero bypasses the selected look response |
| Contrast | `−100…+100` | gain `0.50…1.50` | `0 = 1.00` |
| Exposure | `−100…+100` | LCS lightness offset `−0.30…+0.30` | `0 = 0` |
| Saturation | `−100…+100` | gain `0.50…1.50` | `0 = 1.00` |
| Temperature | `−100…+100` | calibrated offset `−0.25…+0.25` | `0 = 0`; cool/warm direction |
| Tint | `−100…+100` | calibrated offset `−0.25…+0.25` | `0 = 0`; green/magenta direction |
| Soft Focus | `0…100` | non-negative UI intensity mapped to internal magnitude `0…10` | Exact bypass at zero; uses the calibrated negative-displacement response |
| Texture | `0…100` | `0…5` | Exact bypass at zero; modulates calibrated latent detail bands |
| Anti-AI | `0…100` | `0…1` | Exact bypass at zero |

Signed controls are piecewise-linear around zero. The historical `brightness` Python keyword remains a compatibility alias for Exposure; new callers should use `exposure`. Saved workflow control-scale markers 1–6 remain supported. The temporary v5 Film Strength scale is migrated to v6 coordinates and capped at the global 2× maximum.

`Start Step` and `End Step` define an inclusive, zero-based sampler window. The defaults are 5 and 6. Emulsion resolves the active sigma schedule from the callback rather than assuming a fixed number of steps. Callbacks outside the configured window pass through without applying the grading transform.

## 6. Soft Focus and Texture

### 6.1 Shared detail profile

Soft Focus and Texture are independent controls backed by one VAE-specific `LCS_SHARPNESS_PROFILE@13.0.0`. The shared profile is created only when at least one control is nonzero and no matching profile is available, or when `Cache Mode = recalibrate`. With both controls at zero, the detail profile is deferred and neither transform runs.

Detail calibration uses deterministic sinusoidal gratings and mixed-frequency texture stimuli to estimate the connected VAE's microtexture, fine-detail and medium-structure directions. The profile is tied to both the exact VAE fingerprint and the source color-profile identity. Decoder-backed probes measure representative frequency/detail retention and bounded runtime headroom where a usable decoder is available.

### 6.2 Soft Focus

Soft Focus retains the calibrated negative latent-displacement response. Its non-negative UI control maps to the established negative internal displacement magnitude. A separate decoder-backed tonal response surface (`LCS_TONAL_COMPENSATION@1.3.0`) measures safe compensation across lightness and strength positions. Corrections are limited to measured safe support; unsupported bins remain inactive. A `bounded_partial` result means only the validated subset is available and must not be described as a complete decoder-verified response.

A zero value is an exact bypass. Soft Focus does not add random noise, synthesize grain or invoke a decoded-RGB blur kernel.

### 6.3 Texture

Texture enhances the existing VAE-specific microtexture, fine-detail and medium-structure directions. The runtime extracts the calibrated bands from latent feature maps and applies a deterministic, spatially varying multiplicative modulation. It does not add independent random noise or create grain on otherwise flat content. Texture is independent of Soft Focus and may be applied after it; when both controls are active the order is Soft Focus followed by Texture.

The shared internal profile retains the historical `LCS_SHARPNESS_PROFILE` name. The public user-facing controls are named **Soft Focus** and **Texture**.

## 7. Cache and report lifecycle

### 7.1 Cache policy

One `Cache Mode` controls the required calibration services:

- `use_cache` loads valid artifacts that match their VAE fingerprint, schema, protocol and upstream profile identities. Missing or invalid artifacts are generated and saved.
- `recalibrate` bypasses matching cached artifacts and rebuilds each stage required by the current control values. With Soft Focus and Texture both at zero, detail calibration remains deferred even under normal operation unless it is specifically required by the implementation path.

Color and detail profiles live beneath `data/cache/` inside the custom-node installation. Keep this folder between ComfyUI sessions. Deleting it, changing the connected VAE identity, changing a relevant schema/dependency, or explicitly selecting `recalibrate` can cause the affected calibration stage to run again. Numeric grading-slider changes do not themselves change the VAE profile identity.

### 7.2 Configuration snapshot and final runtime report

The public `report` STRING output is an in-memory configuration/calibration snapshot using `LCS_REPORT@1.3.0`. It is created before KSampler runs, so it records the selected mode/look, normalized UI controls, resolved settings, calibration/profile state, VAE fingerprint and sampling window. It cannot predict whether future sampler callbacks will execute.

**Local JSON report persistence is disabled by default.** The `report` socket remains available as an in-memory value. Users may explicitly enable local writes by setting `ZUANFILM_EMULSION_WRITE_REPORTS=1` before starting ComfyUI. Only then are the pre-sampler configuration JSON and terminal runtime JSON written beneath the resolved report directory (normally `ComfyUI/output/ZuanfilmEmulsion/reports/` when launched from the ComfyUI root). Set `ZUANFILM_EMULSION_REPORT_DIR` to override it. The final artifact records callback counts, active/skipped/failed steps, runtime adapter and latent context, finite-value checks, stage timings and terminal finalization status. See `docs/privacy-and-local-data.md` for exactly what is stored and how to opt in.

The `sharpness` timing field is retained as a legacy aggregate of Soft Focus plus Texture. When Soft Focus is zero, the aggregate can equal the Texture timing; this is expected and does not mean the Texture stage ran twice.

## 8. Compatibility and acceptance boundary

The project records nine successful ComfyUI workflow identities across seven connected-VAE fingerprints: MiniMax H3 Image, Qwen Image 2.1, Krea 2 Turbo FP8, Anima, Z-Image Turbo, FLUX.2 Klein, Ideogram 4, Ideogram 4.6, and Moss / Kromoss BF16. The exact checkpoints, VAE fingerprints and observed latent-format adapter names are summarized in the README compatibility table.

These are recorded workflow tests, not universal model-family certifications. A different VAE fingerprint, sampler, ComfyUI build, resolution or conditioning route may require separate verification. The strongest compatibility claim requires the exact workflow's VAE profile, model latent-format round trip, executed sampler callback, finite-value checks, warm-cache reuse and matched decoded-image review.

A successful CPU regression test establishes mechanics, not ComfyUI host compatibility or photographic acceptance. A successful host runtime report establishes that the selected code path executed for that workflow; it does not by itself prove visual fidelity for every scene or effect. Review matched outputs for neutrals, skin, saturated colors, shadows, highlights, smooth gradients, fine texture and edge behavior.

## 9. Public/maintainer boundary

The public GitHub source contains production runtime modules, internal production calibration services, Atlas descriptors, schemas, frontend assets and user-facing documentation. Additional host-validation research, temporal experiments, diagnostic utilities, automated regression suites, development tools and calibration fixture examples are kept in the maintainer workspace. They are not imported or registered by the public package.

The public sampler path is spatial and still-image only. It accepts BCHW and single-frame 5D latent wrappers, canonicalizes their spatial layout for the existing transforms, then restores the source model-adapter layout before returning. Any multi-frame sequence is rejected; no temporal filtering or frame-to-frame processing is performed.
