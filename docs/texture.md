# Zuanfilm Emulsion — Latent Soft Focus and Multi-Scale Texture

## Purpose

**Soft Focus** and **Texture** are two independent non-negative photographic controls, both backed by one shared VAE-specific detail profile:

| Independent UI control | UI range | Internal range | Behavior |
|---|---:|---:|---|
| **Soft Focus** | `0…100` | `0.0…10.0` displacement magnitude | Established calibrated latent soft-focus response and decoder-measured tonal compensation |
| **Texture** | `0…100` | `0.0…5.0` enhancement strength | Three-band content-derived detail enhancement |

Each control has its own exact zero bypass. Both may be active simultaneously. The runtime applies Soft Focus first and then applies Texture to the resulting latent. The historical internal profile identifier `LCS_SHARPNESS_PROFILE` is retained for cache and schema compatibility; it now supports the two independent effects.

The Texture effect is not decoded-RGB unsharp masking, a Gaussian blur on the final image, an edge detector, or an additive grain generator. It is a VAE-calibrated latent intervention inside the Zuanfilm Emulsion post-CFG sampling window.

## Calibration inputs and profile contract

The sharpness calibration artifact is `LCS_SHARPNESS_PROFILE@13.0.0`. It is bound to the exact VAE fingerprint and canonical LCS color-profile fingerprint.

Calibration uses 96 image stimuli at the configured calibration resolution:

- **72 grayscale sinusoidal gratings:** nine spatial frequencies `(1, 2, 3, 4, 5, 6, 8, 10, 12)`, four orientations and two phases. These retain the existing global frequency-response direction used by the negative Soft branch. The calculation of this global direction is unchanged from the preceding profile implementation.
- **24 low-contrast mixed-frequency texture probes:** eight deterministic multi-orientation, multi-phase texture charts for each of the three positive bands. Their contrast varies across low and modest levels so the calibration observes responses to irregular texture, not only isolated sinusoidal gratings.

All calibration stimuli are generated deterministically inside Zuanfilm Emulsion. They are synthetic flat-color charts, grayscale gratings and structured texture probes; no user-generated image batch is required. The original 72-grating/24-texture sets remain the fitting stimuli, while a compact subset of their already encoded latents is reused for decoder-side validation.

The negative Soft compensation stage adds two independently encoded flat neutral endpoints (black and white) plus a separate 16-chart achromatic decoder grid. The 16 tonal charts are not included in the 96 frequency/detail stimuli above; the complete calibration therefore includes 114 distinct source charts before its decoded candidate/refinement passes. The endpoint images define the VAE-specific full-feature neutral axis; they are not ordinary noisy tone samples.

The positive calibration groups the grating frequencies as follows:

| Band | Grating frequencies (cycles across calibration image) | Intended response |
|---|---|---|
| `microtexture` | `8, 10, 12` | Highest-frequency texture and very fine surface detail |
| `fine_detail` | `4, 5, 6` | Hair, whiskers, small structures and fine edges |
| `medium_structure` | `1, 2, 3` | Broader contours and texture groupings |

Each band direction combines its within-band spectral slope with `0.35` times the normalized corresponding low-contrast texture-probe response, then removes the canonical LCS color-subspace and DC components and unit-normalizes the result. The profile records a frequency-correlation score and a fallback flag for each band. If the VAE does not provide a sufficiently reliable band-specific response, that band uses the established global direction; this keeps the profile usable while making the fallback explicit in diagnostics. Band directions are not forced to be mutually orthogonal: a VAE may encode related spatial scales in overlapping latent directions, while the runtime separates their spatial-frequency maps.

The profile contains:

- the original global `direction` used by the negative soft-focus branch;
- three positive `band_directions` in microtexture/fine/medium order;
- per-band frequency-correlation scores and fallback flags;
- the VAE and canonical color-profile fingerprints;
- calibration image size, frequency list and total stimulus count;
- decoded microdetail baseline/candidate energy ratios, reconstruction confidence, sample count and availability status;
- a `LCS_TONAL_COMPENSATION@1.3.0` response surface with independently encoded full-feature black/white anchors, measured VAE tone knots, Soft-strength rows, bounded coefficients, achieved retention, safety flags and target flags.

The profile schema change invalidates older `LCS_SHARPNESS_PROFILE` caches, including `@11.0.0`. The existing `use_cache` service treats an old-schema asset as invalid and recalibrates only the dependent sharpness profile when the valid `LCS_PROFILE@1.2.0` color profile is still present. No manual cache deletion is required.

### Compact decoder-side sharpness verification

The calibration performs decoder-side verification using **15 already encoded probes**: nine representative gratings (three frequencies: 1, 4 and 8 cycles per image, each at three orientations) and six existing mixed-frequency texture probes (two per spatial band). These are selected from the 72 grating and 24 texture stimuli; no additional image encoding is required for this verification stage. The selected latents are decoded in batches through the shared public VAE bridge.

For each grating, decoded luminance is fitted to the known sine/cosine basis and its amplitude is divided by the known input modulation amplitude, producing a measured MTF ratio. For each texture probe, radial Fourier-band energy is measured in the source and decoded image and the ratio is summarized per band. This is a compact decoder measurement, not a complete perceptual sharpness benchmark.

`decoder_validation.confidence` means **measurement repeatability and probe coverage**, not reconstruction fidelity or artistic quality. It is derived from consistency across the three measured orientations at each tested frequency and the two texture probes per band. The report separately exposes the frequency MTF values, texture-band retention ratios, method names, decode counts and verified sample count. A completed validation requires all 15 probes to be decoded and quantitatively measured; encoded-only probes do not count as verified. Missing/failing public `VAE.decode()` leaves confidence at zero and records an explicit skipped/failed state.

The eight microtexture samples used by the existing microdetail baseline/candidate evaluation are reused from the texture-probe encode pass. This removes the redundant second pair of encode batches. Baseline and candidate decodes remain necessary, and the microdetail stage now increments its verified count only after both decoded conditions have been measured.

### Decoder-measured negative Soft response diagnostic

When Zuanfilm Emulsion is run with a nonzero Soft Focus value, it additionally measures the original negative displacement at four requested strengths (current Soft Focus UI `25`, `50`, `75`, `100`; earlier runs used signed UI `−25`, `−50`, `−75`, `−100`). The diagnostic uses nine deterministic neutral gratings: 1, 4 and 8 cycles per image at 0°, 45° and 90°. The same VAE-encoded probe latents are decoded before and after applying `_negative_soft_focus_delta()`; tonal compensation is excluded so this measurement isolates displacement response.

For every probe, the report stores the decoded luminance MTF ratio `MTF_soft / MTF_baseline`. Per-frequency medians summarize the three orientations. The result is persisted in a separate VAE/color-profile/direction-fingerprinted JSON sidecar and surfaced in `report` under `calibration.orchestration.sharpness_profile.negative_soft_focus_response`. It does not change `LCS_SHARPNESS_PROFILE@13.0.0` or any existing profile schema. The first diagnostic pass requires nine probe encodes and 45 probe decodes (baseline plus four strengths); valid sidecar data is reused under `use_cache`.

The response sidecar remains a diagnostic measurement and records `runtime_mapping_applied=false` because its grating probes do not run through the sampler. Missing decoder capability or a failed diagnostic is non-blocking; it cannot invalidate the main profiles. The measurement captures one displacement's grating MTF, not accumulated multi-callback response or comprehensive photographic blur/texture retention.

For the exact Qwen Image 2.1 VAE fingerprint `720bc47b46da9133`, the sidecar sweeps `1×`, `2×`, `4×`, `6×` and `8×` across the four requested negative strengths, recording decoded MTF, mean-luminance drift, clipping and finite-output observations. The **8× candidate is now enabled as an experimental generation gain** only when the live latent-format adapter is `QwenImage21`, both calibrated profile fingerprints match the exact Qwen VAE, and all four 8× decoder-response records are complete and finite. Any missing/mismatched condition resolves to exactly `1×`. This is an adapter-and-profile-bound Qwen exception, not a generic VAE feature.

The gain is applied after `_negative_soft_focus_delta()` has computed its original Qwen-calibrated direction, overlap-add reconstruction and projection. The original function and calibration direction remain unchanged. The tonal lookup receives the effective strength (for UI `−100`, internal `−80`) but the persisted tonal table clamps at its last measured knot (`10.0`); it is not extrapolated. The correction remains spatially uniform and its coefficient remains bounded by `±0.05`. Consequently, the full 8× tonal response and 97% lightness-retention target are **not established**. This build is an experimental photographic comparison, not production acceptance.

H3 Image, Z-image, Krea2, every other known/future/custom VAE and the generic bridge/adapter/fallback path retain their existing negative Soft implementation at exactly `1×`. Texture, exact-zero bypass, Anti-AI geometry and `_negative_soft_focus_delta()` are protected. See [Cross-VAE Soft Focus Response Calibration](soft-focus-response-calibration.md). Each VAE still requires target-host validation before compatibility or photographic-quality acceptance is claimed.

## Negative branch — calibrated soft focus and lightness retention

The two-control design preserves two intentionally distinct algorithms: Soft Focus uses the original calibrated negative displacement and its decoder-measured lightness compensation; Texture uses the independent three-band latent-detail response. Both controls have exact-zero bypasses and can be active together. Soft Focus runs first and Texture receives the resulting latent; Texture never acts as a sign-reversed Soft Focus operation. The negative displacement uses the original global calibrated `direction` as a signed latent displacement and reconstructs it through stride-one normalized overlap-add. Tonal compensation is applied afterward as one spatially uniform neutral-axis coefficient per source image (computed for each still-image source item). It must never become a local patch field, restore high-frequency contrast, or cancel the Soft Focus diffusion.

### Decoder-measured tonal response surface

The pre-0.8.8 spatially constant correction policy is restored. The original negative Soft Focus displacement remains unchanged; decoder-measured tone/strength calibration is retained only to choose a bounded image-level neutral-axis coefficient. The historical P-H3 finite-difference estimate of `1.474068` exceeded the unchanged `±0.05` bound and was correctly rejected. The current implementation does not revive that rejected scalar estimate: it uses the 16-tone × 3-strength decoder-measured response surface, aggregates its local tone requests into one image-level coefficient, and keeps the same `±0.05` bound.

Calibration first encodes two constant endpoints (black and white) to discover the connected VAE's neutral direction in full patch-feature space. It then creates 16 deterministic low-contrast achromatic charts at requested image luminances `0.002, 0.005, 0.010, 0.020, 0.035, 0.050, 0.075, 0.100, 0.150, 0.220, 0.350, 0.500, 0.700, 0.850, 0.950, 0.990`. Every tonal chart uses the same spatial pattern, frequency, orientation and phase; only mean luminance and its safe contrast envelope vary. This isolates tonal response from changes in spatial frequency or phase.

Each endpoint image is encoded and patchified, and the robust per-feature median becomes the VAE-specific black or white anchor. Each tonal chart is encoded and decoded. The calibration records the median of its full-feature neutral-axis patch coordinates and a reliability weight derived from patch-coordinate median absolute deviation. Weighted pool-adjacent-violators (PAVA) fits the interior encoder response. Independently measured black/white endpoints are **hard-pinned** at `(coordinate,tone)=(0,0)` and `(1,1)`; they are not high-weight observations that can be averaged into a neighboring plateau. Interior points that collapse onto an endpoint are absorbed by that exact endpoint, while other indistinguishable knots are merged only within a bounded total-span tolerance. Small reversals are repaired only when residual limits, unique-knot count, shadow/midtone/highlight density and endpoint coverage all remain adequate. Raw values are never sorted to manufacture an increasing curve.

The resulting profile stores the monotone inverse mapping from full-feature latent coordinate to the canonical requested image-tone grid, together with both endpoint vectors and their alignment with the color-PCA neutral axis. Runtime computes the same full-feature projection, applies the VAE-specific mapping, clamps only the mapped canonical tone for curve lookup, then interpolates the decoder-measured compensation surface. Fit RMS, maximum error, knot count, mapped knots and full-feature anchors are persisted and exposed in `report`.

The tonal coordinate is **not** projected through the canonical 3D color PCA basis. For each connected VAE, calibration encodes a flat black image and a flat white image, converts each into overlapping full latent patch-feature vectors, and takes a robust per-feature median to obtain `b_z,w_z ∈ R^d`. The measured feature-space neutral direction is `a_z=w_z-b_z`. Every latent patch `z_p` is mapped to a normalized scalar coordinate:

\[
\tau_p=\frac{(z_p-b_z)^{\mathsf T}(w_z-b_z)}{\lVert w_z-b_z\rVert^2+\epsilon}.
\]

This is the achromatic projection expression used in Pach et al.'s LCS geometry, generalized here from their three-dimensional PCA coordinates to the connected VAE's full latent patch-feature vector. The paper's experiment is FLUX-specific; the full-feature neutral-anchor extension is Zuanfilm Emulsion's own VAE-agnostic calibration method. The exact encoded endpoints define hard coordinate constraints `τ( b_z )=0` and `τ( w_z )=1`.

The 16 matched tonal charts are encoded and decoded through the connected VAE. Their per-image coordinate is the median over spatial patches; a median absolute deviation estimates the reliability weight. Weighted PAVA fits only the interior observations while the independently measured 0/1 endpoints remain pinned. Small reversals can be repaired within explicit residual limits. Interior plateaus that collapse onto an endpoint are absorbed by that endpoint rather than averaged into it; other indistinguishable knots are merged only within a bounded total-span tolerance. The mapping is rejected if it does not retain enough distinct knots across shadows, midtones and highlights, or if its residual/coverage checks fail. No model identity, latent channel count or assumed transfer curve is embedded in this algorithm.

The resulting profile stores the monotone inverse mapping from measured full-feature latent coordinate to the canonical requested image-tone grid. Runtime computes the same full-feature projection, applies the persisted mapping, clamps only the mapped canonical tone for response-curve lookup, and then interpolates the decoder-measured compensation surface. Thus calibration and runtime use the same VAE-specific coordinate system. Fit RMS, maximum error, knot count, full-feature anchor vectors and their alignment with the color-PCA neutral axis are persisted and exposed in `report`.

For each spatial patch `p`, runtime first evaluates a tone-aware request `κ_p=κ(s,M_VAE(τ_p))` using the **pre-Soft latent**. Those requests are then reduced to one coefficient per source image for each still-image source item:

\[
 \bar\kappa=\operatorname{mean}_{p,\,t}\kappa(s,M_{VAE}(\tau_{p,t})),\qquad
 z'_p=z_{\mathrm{soft},p}+\bar\kappa(w_z-b_z).
\]

The same `\bar\kappa` is applied at every spatial patch location. The tone surface therefore remains VAE- and tone-aware, but it does **not** produce local per-patch tonal differences. This restores the original spatially constant negative-Soft correction policy and prevents compensation from rebuilding the local contrast that the Soft Focus transform intentionally diffuses. `neutral_axis_color_alignment` reports how closely the independently measured axis aligns with the color-PCA lightness direction; divergence is visible and is not silently hidden.

For every tone/strength cell, calibration compares the source decode, uncorrected Soft decode and seven bounded candidate coefficients `(-0.05, -0.02, -0.005, 0, 0.005, 0.02, 0.05)`. Coefficients are fractions of the calibrated black-to-white LCS anchor span; the absolute safety ceiling remains `0.05`. Where adjacent candidates bracket a zero decoded mean-luminance residual, two safeguarded bisection rounds refine the coefficient. No derivative from one infinitesimal probe is extrapolated across the tonal range.

The primary decoded-lightness target remains 97% retention:

\[
 R=\operatorname{clamp}\left(1-\frac{|Y_{source}-Y_{candidate}|}{|Y_{source}-Y_{soft}|+\epsilon},0,1\right)
\]

Candidate acceptance also evaluates texture standard-deviation ratio, tonal-tail deviation and clipping. Initial safety limits are: texture ratio `0.75…1.25`; shadow `p02` deviation no greater than `max(0.0005, 0.12 × |source p02|)` and low-clipping increase no greater than `0.01`; highlight `p98` deviation no greater than `max(0.004, 0.10 × |1 − source p98|)` and high-clipping increase no greater than `0.002`; midtone `p02` and `p98` deviations each no greater than `0.008`. These are explicit engineering limits for host evaluation, not perceptual guarantees.

The profile contract is `LCS_TONAL_COMPENSATION@1.3.0`, nested in `LCS_SHARPNESS_PROFILE@13.0.0`. The sharpness cache schema bump to `@13.0.0` intentionally invalidates `@12.0.0` and earlier profiles so the low-strength response row and safe-support runtime lookup are rebuilt. The 0.8.15 `@11.0.0` profile already contains independent full-feature neutral anchors; those tonal calculations are retained. A valid `LCS_PROFILE@1.2.0` color profile is reused; only the dependent sharpness calibration is regenerated.

The profile uses three explicit states:

- `decoder_verified`: at least 95% of tone/strength cells meet the 97% retention target under the safety checks;
- `bounded_partial`: decoder measurements completed, but some cells cannot safely reach the target; the runtime interpolates the bounded per-cell response surface, reduces its tone requests to one coefficient per source image, and keeps the per-cell result visible in the profile/report;
- `estimated_geometry_fallback`: decoder/encoder measurement is unavailable or fails. The runtime restores only the measured pre/post-Soft LCS tone-coordinate drift, clipped to `±0.005`, and labels it as estimated. It is not decoder-verified.

The geometry fallback preserves availability without inventing a decoded response curve. When independent endpoints were successfully measured, it estimates pre/post-Soft coordinate drift per patch, clips each request to `±0.005`, then averages those requests into one spatially uniform coefficient per source image. If endpoint discovery itself failed, it falls back to the existing LCS color-axis estimate. If no safe decoder-measured correction exists for a cell, that cell's request remains zero. The compensation never changes the global Soft direction or attempts to reconstruct high-frequency detail removed by Soft. Runtime logs and `report` expose state, active/target bins, shadow/highlight knot counts, correction bounds, diagnostic counters and the reason for fallback or partial acceptance.

## Zero — identity lock

At exactly `0.0`, the transform returns the original latent tensor object before profile validation, patch extraction, modulation generation or latent arithmetic. Zuanfilm Emulsion defers sharpness-profile generation while the control is centered.

## Positive branch — three calibrated detail bands

The positive branch uses the actual latent signal. It does not create a detail signal for spatially constant projected content.

### 1. Band-specific safe bases

For each of the three calibrated directions, the runtime derives a per-cell channel basis inside the nullspace of the four position-specific 2×2 LCS color-basis blocks plus channel DC. The basis is cached by color-profile fingerprint and direction identity. Because the projection is applied before runtime detail reconstruction, each cell-wise reconstructed delta remains in the calibrated color/DC-safe subspace.

If a VAE has no non-trivial per-cell nullspace, or one of the band directions cannot be represented safely there, the implementation uses the calibrated overlapping-patch fallback for all three bands. That path applies local neutral-axis compensation after normalized overlap-add.

### 2. Spatial-frequency extraction

For each band's projected coefficient field `C`, separable Gaussian blurs are computed at latent-grid sigmas `0.60`, `1.45` and `3.10`:

\[
D_{micro}=C-G_{0.60}(C)
\]

\[
D_{fine}=G_{0.60}(C)-G_{1.45}(C)
\]

\[
D_{medium}=G_{1.45}(C)-G_{3.10}(C)
\]

The microtexture band uses the least aggressive relative threshold, so low-contrast fine response is not discarded as readily as it was in the previous combined two-band path. Each band is separately re-centered, thresholded against its own projected-signal RMS and smoothly bounded. The exact threshold fractions are `0.0015` (microtexture), `0.0030` (fine detail) and `0.0045` (medium structure); the corresponding response-limit fractions are `0.90`, `1.20` and `1.05`. These values are measured against the projected coefficient-field RMS. They are implementation constants, not user-facing controls.

The public Texture path is spatial and operates on still-image latent maps. It does not create temporal fields or modulate sequences of video frames.

### 3. Layered organic modulation

The existing deterministic domain-warped multi-octave fBm mechanism is retained. A single coherent field is decomposed into three correlated modulation layers using Gaussian differences:

- microtexture modulation: base field minus its `0.65` sigma blur;
- fine-detail modulation: `0.65` sigma blur minus `1.70` sigma blur;
- medium-structure modulation: `1.70` sigma blur minus `3.30` sigma blur.

Each component is centered, normalized and bounded. Its band amplitude multiplier is respectively `0.55`, `1.00` and `0.70` times the common positive-strength amplitude `0.035 + 0.075s`, where `s` is normalized positive strength in `[0,1]`. Each resulting multiplicative mask is clamped to `[0.84, 1.16]`.

This is **noise as spatial modulation**, not noise as added image texture. The same domain-warped field supplies all three related layers; the masks only multiply detail already extracted from the latent. No independent random signal is added to a flat region. Seeds are deterministic for matching profile identity, latent dimensions and grid geometry. The public still-image path uses a deterministic 2D field; multi-frame modulation is not part of this package.

### 4. Recombination and strength

The three band contributions are combined using fixed initial weights:

| Band | Contribution weight |
|---|---:|
| Microtexture | `0.30` |
| Fine detail | `0.50` |
| Medium structure | `0.20` |

The baseline positive gain curve remains monotonic:

\[
G(s)=2.60s^{1.10}
\]

Because the positive UI range maps linearly to internal `0…5`, the equivalent UI expression is:

\[
G(UI)=2.60\left(\frac{UI}{100}\right)^{1.10}
\]

The baseline contribution for each band is multiplied by its weight and this overall gain. The weights establish fine detail as the dominant sharpening contribution while keeping a deliberate microtexture contribution and a smaller medium-structure contribution. They are an initial calibrated design, not proof that all VAEs will have identical decoded responses.

### 5. Reconstruction-aware top-end microdetail

The 0.8.1-alpha refinement adds an independent microtexture-only gain that activates smoothly in the upper part of the positive control range. The baseline response is unchanged through `+72`, so the established `+25` and `+50` character remains intact. Above `+72`, a cubic smoothstep activates the additional response:

\[
a(s)=\operatorname{smoothstep}(0.72,1.0,s)
\]

The final per-band gains are:

\[
g_\mu=0.30G(s)+1.15\,a(s)\,r_\mu\,c_\mu
\]
\[
g_f=0.50G(s),\qquad g_m=0.20G(s)
\]

Here, `r_μ` is a reliability weight derived from the microtexture band's measured frequency correlation and is zero when that band uses the global fallback. `c_μ` is the reconstruction confidence measured by the connected VAE's decoder. The additional microtexture contribution is therefore profile-specific and is not applied when decode calibration is unavailable or when the microtexture direction is a fallback. Its maximum extra gain is `1.15` at `+100` when the calibration supports the full response. It does not change the fine-detail or medium-structure gains.

#### Decode calibration

After the 96 encoder stimuli, calibration revisits the eight low-contrast microtexture probes and measures their decoded response:

1. Encode the original microtexture probes.
2. Decode the baseline `+100` multi-band response with the additional microdetail gain disabled.
3. Decode a candidate `+100` response with the full `1.15` extra microdetail gain enabled.
4. Measure image-space high-frequency luminance energy at the spatial scale corresponding to latent sigma `0.60`, and compare each decoded result with the source probe.
5. Store the pooled baseline and candidate energy ratios. Compute confidence as the clamped fraction of the candidate increment needed to approach a target ratio of `1.10` relative to the source probe.

The stored confidence is a conservative response limiter, not a perceptual-quality score and not evidence that all decoded natural images will reproduce source microtexture. If the VAE wrapper does not expose a compatible `decode()` method, returns an unsupported shape, or produces invalid calibration output, the profile records reconstruction calibration as unavailable and the extra top-end microdetail gain remains disabled. The established three-band response remains available.

The decode pass adds cold-calibration work but is cached with the sharpness profile. Warm-cache execution does not repeat it. The profile stores baseline and candidate ratios, confidence, sample count, availability, explicit top-end boost status and the tonal compensation response surface so the runtime decision can be inspected in `report`. If the decoded baseline already meets the configured microdetail target (as it did in the Qwen 2.1 host baseline at a ratio of 1.4100 against a 1.10 target), additional top-end boost is explicitly disabled with `boost_status=disabled_target_already_met`; a larger candidate ratio is not treated as evidence that more boost is desirable.

## Constraints and limitations

- Negative Soft Focus is a hard-locked, distinct algorithm: restore/retain the original calibrated negative displacement and spatially uniform compensation policy. Never route Soft Focus through Texture or apply local per-patch tonal corrections.
- Texture remains the existing independent multi-band implementation. Zero remains an exact identity bypass for each control. Changes to one branch must not alter the other.
- The decoder-backed tone surface uses measured encoded LCS tone knots, not assumed input luminance values; safety-region assignment is based on those measured knots and non-monotonic mappings are rejected.
- The `±0.05` decoder-measured coefficient ceiling and `±0.005` estimated geometry-fallback ceiling are never relaxed to force acceptance.
- Zero remains an exact identity bypass.
- Positive detail is content-derived; the modulation field is multiplicative only.
- Each preferred-path band basis is constrained against the LCS color subspace and channel DC before reconstruction.
- The narrow-channel fallback retains overlapping-patch reconstruction and local neutral-axis compensation.
- The additional top-end microdetail gain is conditional on decoded reconstruction calibration and band reliability; a missing decoder or unreliable micro band disables only the extra boost.
- The decoded image can still change in ways not predicted by latent-space orthogonality because VAE decoding is nonlinear.
- Multi-scale frequency calibration cannot recover information that the VAE has completely discarded. It measures and uses the response that remains available.
- The calibration frequencies are expressed across the calibration image; their meaning in latent-grid coordinates depends on the VAE's spatial compression and response.
- Synthetic calibration checks do not establish photographic quality, sampler compatibility, GPU performance or cross-VAE acceptance.

## Validation protocol

Keep the model, exact VAE, prompt, seed, sampler, scheduler, resolution, sampling window and all other controls fixed. Compare UI strengths `0`, `+25`, `+50`, `+75`, `+100`, and negative reference values.

Inspect separately:

1. **Microtexture:** white fur, skin, fabric fibers, foliage and other low-contrast fine structure. Confirm that fine original texture remains visible rather than becoming smoother or more synthetic.
2. **Fine detail:** fur strands, hair, whiskers and small edges. Confirm stronger separation without halos or ringing.
3. **Medium structure:** larger contours and texture groupings. Confirm definition improves without crunchy local contrast.
4. **Artifacts:** periodic grid energy, stippling, grain-like modulation, checkerboard patterns and spatially repetitive texture.
5. **Color and tonal stability:** confirm no unintended color drift, neutral-axis shift or broad tonal change.
6. **Still-image consistency:** repeat matched still-image tests at the intended resolutions and check that spatial modulation remains bounded and repeatable.

Record per-band correlation/fallback diagnostics, microdetail baseline/candidate ratios and reconstruction confidence, all 16 measured tonal knots, per-bin shadow/midtone/highlight response diagnostics, retention, safety and target flags, the resulting uniform per-image runtime coefficient, cold calibration time, warm-cache time, generation time and peak VRAM. For Soft Focus, compare UI values `0`, `25`, `50`, `75` and `100` on matched source latents; these preserve the established internal negative-displacement direction. Inspect deep-black floor and texture, shadow separation, midtone stability, highlight roll-off, specular detail and clipping separately. Soft Focus visual acceptance remains a host-review responsibility; calibration diagnostics alone do not establish the final photographic appearance.

## Calibration diagnostics and Console observability

The `LCS_SHARPNESS_PROFILE@13.0.0` diagnostic payload records the lifecycle of microdetail reconstruction, `tonal_compensation` and `decoder_validation`. The ComfyUI Console prints their VAE class/MRO, encoder and decoder callable status, attribute types, signatures, decoder-like alternatives found (inspection only), latent/decode-input shapes and devices, raw decoder output shape/dtype/device/range, normalized decoded image range, exact sample/batch/call counts, elapsed time, terminal status and failure reason. The adaptive stage has a **466-operation worst-case budget**: two independent neutral endpoint encodes, 16 source-chart encode/decode measurements, and at most 448 candidate/refinement measurements (16 tones × 4 strengths × [3 coarse coefficients + 2 fallback coefficients + up to 2 refinements]). The four measured Soft-strength rows are `1.0, 2.5, 5.0, 10.0`, adding a decoder-backed anchor close to common low-intensity settings such as 1.1. It begins with `−0.05, 0, +0.05`; the `−0.02,+0.02` fallback pair is evaluated only for unresolved tone/strength cells, and refinement is spent only where a residual bracket remains. The zero coefficient reuses the decoded Soft baseline. Actual completed counts are normally lower and are preserved on early rejection or when a cell is resolved at an earlier stage. The `±0.05` coefficient bound and 97% lightness-retention target are unchanged. The larger ceiling comes from the additional low-strength calibration row; adaptive fallback and refinement work is still skipped for already-resolved cells. Exceptions include a traceback; partial sample counts are retained. The exact Qwen Image 2.1 VAE now has accepted 512/128 supervised semantic-hue calibration and a completed host runtime report. Its Soft Focus strength was zero in that run, and its decoder-backed tonal-compensation record remains `bounded_partial`; see [Qwen Image 2.1](qwen-image-2.1.md) for scope and evidence.

`report.calibration.sharpness_profile.microdetail_reconstruction.diagnostics`, `...tonal_compensation.diagnostics` and `...decoder_validation.diagnostics` carry these details into the report and profile cache. At runtime, `[Zuanfilm.Emulsion][runtime][tonal_compensation]` distinguishes decoder-measured use, estimated geometry fallback and unavailable state. A missing or incompatible `VAE.decode()` does not disable the established Soft-focus displacement; it selects the explicitly labeled, bounded geometry estimate. Alternative methods such as `decode_tiled` are reported if present, but are not invoked automatically because their signatures and output layout may not match the public ComfyUI decoder contract.

The composite color-calibration Console log reports training and held-out `encode()` calls separately. The default 192-sample setup creates 212 training charts and 48 held-out charts; at batch size 4 the expected primary call count is 65, before any batch-to-single-image fallback retries. Repeated dynamic-VAE preparation messages can be compared with this call count; they should not be interpreted as independent full model reloads without additional evidence.


## Still-image decode layout compatibility

ComfyUI can expose some still-image VAEs through its 3D latent interface. When the connected VAE declares `latent_dim == 3` and `not_video is True`, Zuanfilm Emulsion temporarily restores a singleton temporal axis at the calibration decoder boundary (`[B,C,H,W]` → `[B,C,1,H,W]`). Spatial transforms still operate on the squeezed image latent. The decoder's 5D `[B,T,H,W,C]` output is flattened into a regular image batch for measurement. The adapter does not call undocumented decoder alternatives and does not change runtime photographic transforms.


### Safe runtime tonal lookup (post35)

The runtime no longer interpolates from the coefficient table alone. It consults the persisted per-cell safety mask in both tone and Soft-strength dimensions. Intervals with two safe endpoints are linearly interpolated; intervals adjacent to one unsafe measurement taper the safe correction toward zero at the unsafe boundary; intervals with no safe endpoint remain zero. Between strength rows, interpolation requires support from both rows; a single supported row tapers to zero at the interval midpoint. Values outside the measured tone range are not extrapolated, and strength above the calibrated maximum remains clamped to the last measured row.

Runtime telemetry reports the active adapter, lookup policy, supported patch count, nonzero request count and final spatially uniform per-source coefficient statistics. This is especially useful for Ideogram 4.6: the normal `Ideogram46` runtime adapter uses the same VAE-fingerprint-bound calibration profile, while its diagnostic report separately proves the native reference-conditioning path. A `bounded_partial` calibration remains bounded partial; the new lookup prevents unsafe extrapolation but does not relabel incomplete decoder evidence as fully verified.
