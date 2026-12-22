# Cross-VAE Soft Focus Response Calibration

## Purpose

Zuanfilm Emulsion must preserve one photographic Soft Focus intent across different open VAEs without assuming their latent coordinate systems are interchangeable. The VAE Bridge discovers and adapts to the connected VAE; calibration then derives that VAE's own latent direction and measures its decoded response.

This work extends the existing calibration layer. It is not a parallel model-integration framework and does not replace the original negative Soft Focus algorithm.

## Protected implementation boundaries

## Runtime scope hard lock

The current experimental non-unit negative Soft intensity gain is restricted to the Qwen Image 2.1 adapter **and** its exact calibrated VAE identity. It is not a generic VAE feature. The fixed 8× value is for host visual validation only; production acceptance remains pending. H3 Image, Z-image, Krea2, every other known or future/custom VAE, and the generic bridge/adapter/fallback path retain the current negative Soft implementation at exactly `1×`. The generic VAE discovery, adaptation, calibration and execution path must remain unchanged. Cross-VAE reference measurements may inform the Qwen target only; they never authorize runtime gain on the reference VAEs.

- `_negative_soft_focus_delta()` remains the original calibrated negative displacement. This response-calibration work measures its decoded effect; it does not replace, retrain or otherwise rewrite its direction calculation.
- Soft Focus remains separate from Texture. Texture uses its independent three-band latent-detail implementation; both sliders are non-negative and can be active together.
- Soft Focus and Texture each retain an exact identity bypass at zero.
- Anti-AI and its `antiAI_space` geometry remain independent. Film Emulsions and their patch geometry are also separate.
- Negative tonal compensation remains a separate spatially uniform neutral-axis correction. Response measurements described here isolate the displacement and do not apply tonal compensation.
- Decoder correction remains bounded by `±0.05` of the calibrated black-to-white neutral-anchor span. Estimated geometry fallback remains bounded by `±0.005` of the normalized tone coordinate. The 97% target remains a mean decoded-lightness-retention target, not a texture-retention guarantee.

## Measurement contract

The diagnostic uses nine deterministic neutral sinusoidal grating probes:

- Frequencies: 1, 4 and 8 cycles per image.
- Orientations: 0°, 45° and 90°.
- Input modulation amplitude: 0.22 around a neutral mean of 0.5.
- The current Soft Focus UI strengths are 25, 50, 75 and 100 (runtime displacement strengths −2.5, −5.0, −7.5 and −10.0). Earlier host records used the former signed Soft / Sharp convention.

For each connected VAE, the same probe images are encoded through that VAE's own public encoder. Baseline latents are decoded, then the original negative displacement is independently applied to copies of those same latents at each strength and decoded again. No tonal correction is applied during these measurements.

For VAE `v`, frequency/orientation probe `p` and requested strength `s`, the measured response is:

\[
R_v(p,s)=\frac{MTF_{v,\mathrm{soft}}(p,s)}{MTF_{v,\mathrm{baseline}}(p)}
\]

`MTF` is the decoded luminance modulation amplitude measured with a least-squares cosine/sine fit. Ratios are retained per probe; frequency summaries use the median across valid orientations. Probes whose baseline MTF is effectively zero are marked invalid rather than divided by an unstable denominator.

This first diagnostic contract measures grating MTF response. It is not a complete perceptual blur metric and is not a substitute for photographic A/B review. Texture-probe attenuation can be added as a separate measured quantity after this first stage is validated.

## Persistence and execution

The measurements are stored in an independent JSON sidecar under the calibration cache. The identity includes:

- response contract schema;
- connected VAE fingerprint;
- canonical LCS color-profile fingerprint;
- calibrated negative-direction fingerprint;
- probe image size, frequency/orientation set, strengths and input amplitude;
- for the exact Qwen Image 2.1 VAE fingerprint, the offline gain candidate set `(1×, 2×, 4×, 6×, 8×)`.

Changing the VAE, canonical color basis, negative direction or measurement contract creates a different sidecar identity. This sidecar diagnostic is independent of the main `LCS_SHARPNESS_PROFILE@13.0.0` / `LCS_TONAL_COMPENSATION@1.3.0` calibration. The current report contract is `LCS_REPORT@1.3.0`.

Zuanfilm Emulsion requests this measurement only when Soft Focus is nonzero. A valid sidecar is reused under `use_cache`; `recalibrate` rebuilds it. If the VAE lacks public encode/decode capability, or the diagnostic encounters a measurement failure, the status is reported and the original Soft Focus runtime continues without a diagnostic-derived adjustment.

`report` exposes the nested `negative_soft_focus_response` metadata under calibration orchestration. The diagnostic explicitly records `diagnostic_only=true`, `runtime_mapping_applied=false` and `runtime_gain=1.0`. For the exact Qwen Image 2.1 VAE fingerprint `720bc47b46da9133`, the sidecar additionally sweeps candidate per-callback gains `(1×, 2×, 4×, 6×, 8×)` offline. It records decoded MTF response plus mean-luminance shift, clipping fractions and finite-output observations for each requested strength/gain pair. The 1× rows reuse the standard response measurements; greater-than-1× rows are generated by scaling the original calibrated displacement in the diagnostic copy only.

## Experimental runtime stage: Qwen-only 8× per-callback intensity gain

The exact Qwen Image 2.1 VAE now has an experimental generation path using an 8× scalar gain on the original negative Soft displacement. The gain is applied after `_negative_soft_focus_delta()` has produced its VAE-calibrated, projected displacement:

\[\Delta z_{\mathrm{effective,Qwen}}=8\,\Delta z_{\mathrm{original,Qwen}}\]

The original direction, projection, fixed 2×2 / stride-1 normalized overlap-add, and `_negative_soft_focus_delta()` implementation are unchanged. The 8× gain does not alter Texture or zero bypass.

### Three-part activation gate

A non-unit gain is permitted only when all conditions hold:

1. The live latent-format adapter class name is exactly `QwenImage21`.
2. Both the color profile and sharpness profile carry the exact host-observed Qwen Image 2.1 VAE fingerprint `720bc47b46da9133`.
3. The current `LCS_NEGATIVE_SOFT_RESPONSE@1.2.0` sidecar contains completed, finite decoder records for all nine probes at all four requested strengths at 8×.

If any check fails, runtime resolves to exactly `1×`. Matching latent channels, 2D shape, model family or a partial response record cannot authorize the exception. H3 Image, Z-image, Krea2, every other known or future/custom VAE, and the generic VAE Bridge/adapter/fallback path retain their original implementation at `1×`.

### Tonal-compensation boundary

The current decoder-measured tonal table is `LCS_TONAL_COMPENSATION@1.3.0` nested in `LCS_SHARPNESS_PROFILE@13.0.0`. It measures absolute Soft strengths `(1.0, 2.5, 5.0, 10.0)`, adding a decoder-backed low-strength anchor near the commonly used `1.1` setting. Runtime passes the absolute effective displacement strength through a safety-mask-aware lookup in both tone and strength dimensions. A cell is eligible only when its decoded response passes texture/tail/clipping checks and at least 90% mean-lightness retention; the 97% retention target remains the full-success threshold. Unsupported tone/strength regions taper to zero, the upper end clamps to the strongest measured row, and no unsafe coefficient is interpolated across a failed region. The spatially uniform per-source correction remains bounded by `±0.05`, and the estimated geometry fallback remains bounded by `±0.005`. The four-row grid has a 466-sample tracked worst-case adaptive calibration budget; this is a measurement ceiling, not a promise that every VAE will pass every cell.

For UI Soft `−100`, the effective displacement magnitude is internal `80.0`, while tonal lookup uses the strongest existing measured row at `10.0`. Therefore **the full 8× tonal response is not calibrated**, and the 97% decoded mean-lightness target is not claimed for this experimental run. The maximum existing correction is applied to reduce obvious drift without relaxing any safety bound. This package is for a controlled photographic comparison, not a production acceptance or release claim.

Runtime telemetry records the adapter, VAE fingerprint, configured gain, requested/effective strength, tonal maximum, whether the tonal lookup clamps, and `production_accepted=false`. `report` records the policy and response-record authorization available at node configuration time.

### Offline evidence and temporal response

The Qwen sidecar still records the `1×/2×/4×/6×/8×` per-displacement sweep, decoded MTF, mean-luminance shift, clipping and finite-output observations. This sweep describes one application, not accumulated diffusion trajectory response. Keep gain and temporal window separate as `R_Qwen(p,s,g,W)` where `W` contains inclusive callback indices and their actual sigmas; do not assume linear accumulation across callbacks.

This experimental runtime stage must be visually checked in ComfyUI. Compare a matched 1× baseline against 8× with the same prompt, seed, sampler, scheduler, resolution, VAE, emulsion and manual controls. Inspect fur/skin microtexture, high-frequency detail, shadows/highlights, clipping, global lightness shift and temporal stability. Save the full console output, `report`, response sidecar and generated image.

## Cross-VAE reference strategy

H3 Image, Z-image and Krea2 are the current visually validated reference VAEs for the original negative Soft Focus behavior. They are reference-only for this task and remain at their original `1×` runtime intensity. Their visual validation is valuable, but it must not be described as measured MTF data: numerical response curves still need to be collected through the same diagnostic contract.

After reference measurements and photographic review are available, a reference response can be constructed from confidence-weighted robust statistics, for example a weighted median across accepted VAEs:

\[
R_{\mathrm{ref}}(p,s)=\operatorname{weighted\ median}_{v\in\mathcal{V}_{\mathrm{accepted}}}R_v(p,s)
\]

The weighting must reflect measurement validity, repeatability and probe coverage. A VAE is included only after its response has been measured and its photographic behavior accepted. Do not substitute latent-space directions, latent coefficients, channel-wise parameters or calibration tensors from one VAE into another.

The current experiment uses a fixed `8×` Qwen-only per-callback gain behind the strict adapter/profile/response gate described above. A future response-calibrated Qwen-specific monotonic mapping may replace that fixed experimental value after reference and tonal calibration are complete:

\[
s_{\mathrm{effective,Qwen}}=g_{\mathrm{Qwen}}(s_{\mathrm{requested}})
\]

Such a mapping would match Qwen's decoded response to the accepted reference intent while preserving the original displacement algorithm. It is a future calibration stage, not part of the current fixed 8× preview. Do not replace the experimental fixed gain with an automatically fitted mapping until reference numeric measurements, Qwen stability checks, effective-strength tonal calibration and host photographic acceptance justify its bounds. No runtime gain is applied to H3, Z-image, Krea2 or any other VAE. If Qwen cannot safely reach the reference response, report the limitation rather than applying an excessive correction.

## Current status

- Implemented: per-VAE decoder-measured grating MTF diagnostic sidecar for the original negative displacement; fingerprinted cache; `report` metadata; Qwen-only experimental fixed 8× runtime gain behind the strict three-part identity/response gate.
- Implemented for the exact Qwen VAE fingerprint `720bc47b46da9133` only: offline 1×/2×/4×/6×/8× response sweep and an experimental 8× generation gain gated by the live `QwenImage21` adapter, both exact profile fingerprints and a complete finite 8× response record.
- Automated coverage: decoder-backed 64-channel synthetic tests exercise the base response, gain sweep, exact runtime gate, effective-strength tonal lookup and the unchanged 1× fallback for other adapters. These tests prove mechanics and identity isolation, not Qwen photographic acceptance.
- Pending: host photographic review of the enabled Qwen 8× generation gain, including tonal drift/clipping and matched 1× comparison; separate effective-strength tonal calibration remains required before production acceptance. Numerical H3 Image, Z-image and Krea2 reference curves are still pending, and those VAEs remain at their original 1× runtime behavior.
- Qwen 8× is an experimental visual-validation path only; production acceptance remains open until matched host images and effective-strength tonal safety are reviewed.


## Qwen 8× temporal-window host result — 2026-11-15

The user compared two real Qwen Image 2.1 Turbo generations with the experimental 8× per-callback gain, Soft Focus UI `100` (formerly Soft / Sharp `−100`), `cache_mode=use_cache`, Neutral emulsion and Anti-AI `0`:

- `start_step=4`, `end_step=6`: three inclusive interventions at sigmas `0.6659669`, `0.5446741`, `0.3992449`; visually too aggressive.
- `start_step=5`, `end_step=6`: two inclusive interventions at sigmas `0.5446741`, `0.3992449`; user-preferred result, retaining more facial/fur definition with a clearly visible soft-focus response.

This is evidence for temporal placement as an independent control variable. The extra step 4 is also the earlier/higher-sigma callback; these two runs alone do not establish a general sigma-weight model or prove callback-count linearity.

Both runtime logs confirm the exact `QwenImage21` adapter, VAE fingerprint `720bc47b46da9133`, `gain=8.00x` and effective displacement strength `−80.0` at each active callback. The response sidecar is a cache hit for the second run and contains the same 8× offline MTF measurements. At UI `−100` / gain 8× the single-displacement median MTF ratios are `0.7814` (1 cycle/image), `0.7241` (4 cycles/image) and `0.5903` (8 cycles/image). These probe results do not measure the accumulated sampler trajectory.

Image-level descriptive metrics at 960×1280 also support the visual observation: the 4..6 output has Laplacian variance `0.0004541` and mean Sobel magnitude `0.01150`; the 5..6 output has `0.0011686` and `0.01752`, respectively. These are relative image descriptors, not decoder-calibrated MTF or a substitute for photographic review.

That historical post34 run used the earlier three-row tonal surface `(2.5, 5.0, 10.0)` and must not be used as evidence for the post35 four-row lookup. The 8× effective strength `−80.0` still clamps to the final measured knot `10.0`; full 8× tonal behavior and 97% mean-lightness retention remain unaccepted. Post35 does not authorize the experimental Qwen gain for Ideogram or other adapters.

**Current preferred Qwen experiment:** keep gain `8×` and window `5..6` as the working visual reference. Next compare UI Soft `−75` and `−100` at the same window. Qwen-only gain scope remains exact; all other VAEs and generic bridge behavior remain at `1×`.


## Post35 tonal-compensation safety iteration — 2026-12-15

The post35 candidate advances the dependent cache to `LCS_SHARPNESS_PROFILE@13.0.0` and the nested tonal contract to `LCS_TONAL_COMPENSATION@1.3.0`. This intentionally invalidates older sharpness caches so the connected VAE is recalibrated with the low-strength anchor and the new runtime support policy. The canonical color profile remains reusable.

The calibration surface now includes absolute strengths `1.0, 2.5, 5.0, 10.0`. In particular, the common `1.1` Soft Focus setting is interpolated close to a directly decoder-measured `1.0` row rather than relying only on the older `2.5` minimum. Candidate cells are marked safe only if their decoded retention is at least 90% and the existing texture, tonal-tail and clipping constraints pass. `target_met` still requires 97% retention.

At runtime, the lookup uses the persisted `safe_mask` across both axes. Two safe support endpoints interpolate normally; a single safe endpoint tapers to zero at the midpoint toward the unsupported region; unsupported knots and gaps produce zero correction. The correction remains spatially uniform per source image and bounded by `±0.05`. No calibration threshold or coefficient ceiling is relaxed.

The Ideogram 4.6 adapter is passed into runtime telemetry (`adapter=Ideogram46`). Its VAE-specific calibration is bound to the exact connected VAE fingerprint; it does not receive another model's coefficients or the Qwen-only 8× experimental gain. The post34 Ideogram 4.6 host run had demonstrated 12/12 callbacks, one native reference latent on all model calls, and the runtime VAE identity behavior; post35 still requires one final host generation after this changed calibration and lookup code is installed. This source-level iteration does not claim that the new response surface has already achieved 97% retention on Ideogram 4.6.
