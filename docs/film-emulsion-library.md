# Film Emulsion Library

## Scope and selector order

The `Zuanfilm Emulsion` Film Emulsions selector begins with **Neutral**, followed by **60 selectable photographic looks**. Neutral is an identity utility entry, not a film stock and not one of the canonical `LCS_DESC` film-emulsion descriptors. It lets users apply Contrast, Exposure, Temperature, Tint and Saturation manually without an emulsion response. The selector therefore contains **61 choices**: Neutral plus 59 canonical film-emulsion descriptors and one historical color-process look.

**Anti-AI** is independent of the selected stock and is the sole user-facing source-compensation control. Its normalized UI value ranges from `0` (exact bypass) to `100` (full correction), resolving internally to `0.0…1.0`. With Neutral, Anti-AI at zero and all directional controls at zero, the model is passed through unchanged. The former boolean switch is hidden and retained only for saved-workflow migration.

The 59 canonical film-emulsion descriptors span five families: 32 color-negative, 14 color-reversal, 9 motion-picture color-negative, 2 integral instant-color and 2 peel-apart instant-color looks. A separate Technicolor Process IV descriptor is categorized as `creative_color` but is explicitly flagged for this selector because three-strip Technicolor is a camera-separation and dye-transfer print process, not a film emulsion. The 0.9.2-alpha.2 expansion adds nine new stock-inspired emulsion descriptors and this one process look. The 0.9.2-alpha.3 refinement adds descriptor-level strength ceilings to ten selected profiles without changing their response curves or identities. All 50 previous looks and their stable descriptor identities are retained.

## Shared AI-source compensation

AI-generated images can arrive with strong contrast, dense lower tones and elevated chroma in green, yellow and red regions. The optional shared compensation runs in measured LCS coordinates before the stock-specific response. It conservatively reduces contrast and chroma, uses no fixed global lightness offset in the current response and eases tonal separation around the midtones. It is a controllable creative correction, not image-model detection or semantic scene analysis.

The compensation is kept outside `LCS_DESC`: descriptors describe the requested color response, not assumptions about the source image. Set Anti-AI to zero for neutral photographic inputs or when testing the emulsion response independently. `antiAI_space` selects a VAE-calibrated patch geometry independently from intensity. Manual Contrast, Exposure, Temperature, Tint and Saturation controls are applied as consumer-side refinements and retain neutral defaults.

The full-strength Anti-AI parameters are lightness retention `0.97`, lightness offset `0.00`, midtone pull `0.055` around `0.50` with Gaussian sigma `0.30`, and chroma retention `0.90`. Its defining expressions are:

\[L_1=\bar L+0.97(L-\bar L)\]
\[w=\exp\left[-\frac{1}{2}\left(\frac{L_1-0.50}{0.30}\right)^2\right]\]
\[L_2=L_1+(0.50-L_1)(0.055w),\qquad C_2=0.90C\]

The public intensity blends the correction delta, `X_out = X + s(X_corrected - X)`. A zero value bypasses the stage exactly. This source normalization is a restrained creative correction, not AI detection. The zero lightness offset was selected to avoid systematic darkening after visual comparison of multiple generated samples.

The current control-scale v6 marker retains the signed control mapping introduced in v3: Exposure UI `−100…+100` maps to normalized LCS lightness offset `−0.30…+0.30`; Temperature and Tint each map to `−0.25…+0.25`. Contrast and Saturation each map symmetrically to gain `0.50…1.50` around neutral `1.0`. At UI `±10`, Exposure resolves to `±0.03`, Temperature/Tint to `±0.025`, and Contrast/Saturation to `0.95` / `1.05`. Version 4 introduced independent non-negative Soft Focus and Texture controls; v5 temporarily expanded Film Strength headroom; v6 restores one shared global maximum of `2×` for both Film Emulsions and Films Atlas. New v6 workflows map UI `0…100` linearly to internal `0…2`: `25 = 0.5×`, `50 = 1×`, `75 = 1.5×` and `100 = 2×`. Every slider movement changes the requested response. Descriptor-specific `max_strength` values may impose a lower `1×` or `2×` ceiling, but cannot raise the global maximum. The report distinguishes requested, applied and effective ceiling values. Saved-workflow markers v1–v4 already use the same `0…2` mapping; saved v5 workflows are migrated to v6 coordinates, preserving the previous response up to `2×` and clamping former requests above `2×` to the new maximum. Direct v5 Python calls are also capped at `2×`. The older `brightness` input remains only as a hidden compatibility alias. Temperature and Tint directions are derived from calibrated color anchors and made orthogonal to reduce cross-coupling.

## Per-emulsion response ceilings (0.9.2-alpha.3; global scale updated in 0.9.2-alpha.8)

The global v6 Film Strength scale is shared by every mode: UI `0 = 0×`, `25 = 0.5×`, `50 = 1×`, `75 = 1.5×`, `100 = 2×`. Ten deliberately radical profiles retain lower authored response ceilings. Their descriptor and compatibility-preset metadata still identify the intended lower maximum; the shared runtime enforces the minimum of the global `2×` limit and the profile's authored ceiling.

| Emulsion / process look | Maximum applied response | Effective ceiling on the v6 slider |
|---|---:|---:|
| Kodak Aerochrome III Infrared 1443 | `2×` | UI `100` |
| Svema Color 125 | `2×` | UI `100` |
| Kodak Ektachrome E100VS | `1×` | UI `50` |
| Technicolor Process IV — Three-Strip | `1×` | UI `50` |
| Kodak Vision3 200T | `2×` | UI `100` |
| Fujichrome Velvia 100F | `2×` | UI `100` |
| Lomography Redscale XR 50-200 | `2×` | UI `100` |
| Kodak Vision3 500T | `2×` | UI `100` |
| CineStill 800T | `2×` | UI `100` |
| Fujifilm Superia Premium 400 | `2×` | UI `100` |

All profiles are globally limited to `2×`; the ten profiles above additionally document their lower limits where applicable. Direct Python transform calls and built-in/external Films Atlas descriptors use the same shared global bound. Saved workflows are migrated from their serialized control-scale markers without changing the meaning of v1–v4 values; former v5 requests above `2×` are safely reduced to `2×`.

## Preset behavior

Each emulsion contains a stock-specific tonal lightness response, tonal chroma response, hue/lightness response and global temperature/tint displacement. The hue grid expresses distinct color relationships such as blue-to-cyan or green-to-yellow crossover rather than relying only on global saturation or a generic color cast. Hue behavior is interpolated across measured six-anchor hue geometry and lightness. Neutral-axis fade and hue-based skin protection temper selective effects; skin protection is hue-based, not semantic face detection.

The canonical descriptors use denser shape-preserving tone and chroma curves to shape shadow, midtone and highlight behavior with smooth transitions. Hue-selective chroma remains stock-specific: the collection is not globally desaturated, and distinctive reversal/cinema-stock color signatures are preserved. The red anchor row remains protected while the remaining hue families can receive deliberate stock-specific restraint or emphasis.

The independent Soft Focus and Texture, Contrast, Exposure, Temperature, Tint and Saturation controls retain neutral defaults (Soft Focus `0.0`, Texture `0.0`, Contrast `1.0`, Exposure/Temperature/Tint `0.0`, Saturation `1.0`). The emulsion descriptors define color and tonal identity; these manual controls are left neutral so users can refine each emulsion independently.

## Library

### Color negative (32)

| # | Preset ID | Stock | Speed |
|---:|---|---|---|
| 01 | `kodak_portra_160` | Kodak Portra 160 | ISO 160 |
| 02 | `kodak_portra_400` | Kodak Portra 400 | ISO 400 |
| 03 | `kodak_portra_800` | Kodak Portra 800 | ISO 800 |
| 04 | `kodak_gold_200` | Kodak Gold 200 | ISO 200 |
| 05 | `kodak_colorplus_200` | Kodak ColorPlus 200 | ISO 200 |
| 06 | `kodak_ultramax_400` | Kodak UltraMax 400 | ISO 400 |
| 07 | `kodak_ektar_100` | Kodak Ektar 100 | ISO 100 |
| 08 | `fujifilm_superia_premium_400` | Fujifilm Superia Premium 400 | ISO 400 |
| 09 | `cinestill_400d` | CineStill 400D | ISO 400 |
| 18 | `fujifilm_npl_160` | Fujifilm NPL 160 | ISO 160 |
| 19 | `fujifilm_pro_400h` | Fujifilm Pro 400H | ISO 400 |
| 20 | `fujifilm_reala_100` | Fujifilm Reala 100 | ISO 100 |
| 21 | `fujifilm_superia_100` | Fujifilm Superia 100 | ISO 100 |
| 22 | `fujifilm_superia_1600` | Fujifilm Superia 1600 | ISO 1600 |
| 23 | `fujifilm_superia_200` | Fujifilm Superia 200 | ISO 200 |
| 24 | `fujifilm_superia_xtra_400` | Fujifilm Superia X-TRA 400 | ISO 400 |
| 25 | `fujifilm_superia_xtra_800` | Fujifilm Superia X-TRA 800 | ISO 800 |
| 26 | `harman_phoenix_200` | HARMAN Phoenix 200 | ISO 200 |
| 27 | `kodak_ektacolor_pro_160` | Kodak Ektacolor Pro 160 | ISO 160 |
| 28 | `kodak_ektacolor_pro_400` | Kodak Ektacolor Pro 400 | ISO 400 |
| 29 | `kodak_ektacolor_pro_800` | Kodak Ektacolor Pro 800 | ISO 800 |
| 30 | `kodak_pro_image_100` | Kodak Professional Pro Image 100 | ISO 100 |
| 31 | `lomochrome_color_92_400` | LomoChrome Color '92 400 | ISO 400 |
| 32 | `lomochrome_metropolis_100_400` | LomoChrome Metropolis 100-400 | ISO 100-400 |
| 33 | `lomochrome_purple_xr_100_400` | LomoChrome Purple XR 100-400 | ISO 100-400 |
| 34 | `lomochrome_turquoise_100_400` | LomoChrome Turquoise 100-400 | ISO 100-400 |
| 35 | `lomography_color_negative_100` | Lomography Color Negative 100 | ISO 100 |
| 36 | `lomography_color_negative_400` | Lomography Color Negative 400 | ISO 400 |
| 37 | `lomography_color_negative_800` | Lomography Color Negative 800 | ISO 800 |
| 38 | `lomography_redscale_xr_50_200` | Lomography Redscale XR 50-200 | ISO 50-200 |
| 59 | `svema_color_125` | Svema Color 125 | ISO 125 · C-41 |
| 60 | `kodak_ultra_color_100uc` | Kodak Professional Ultra Color 100UC | ISO 100 |

### Color reversal (14)

| # | Preset ID | Stock | Speed |
|---:|---|---|---|
| 10 | `fujifilm_velvia_50` | Fujifilm Velvia 50 | ISO 50 |
| 11 | `fujifilm_provia_100f` | Fujifilm Provia 100F | ISO 100 |
| 12 | `kodak_ektachrome_e100` | Kodak Ektachrome E100 | ISO 100 |
| 39 | `fujichrome_64t_type_ii` | Fujichrome 64T Type II | ISO 64 Tungsten |
| 40 | `fujichrome_astia_100f` | Fujichrome Astia 100F | ISO 100 |
| 41 | `fujichrome_provia_400x` | Fujichrome Provia 400X | ISO 400 |
| 42 | `fujichrome_sensia_100` | Fujichrome Sensia 100 | ISO 100 |
| 43 | `fujichrome_velvia_100` | Fujichrome Velvia 100 | ISO 100 |
| 44 | `fujichrome_velvia_100f` | Fujichrome Velvia 100F | ISO 100 |
| 51 | `kodak_aerochrome_iii_1443` | Kodak Aerochrome III Infrared 1443 | Aerial IR reversal · approx. EI 40 at 10,000 ft |
| 52 | `kodak_kodachrome_64` | Kodak Kodachrome 64 | ISO 64 · K-14 |
| 56 | `agfacolor_neu_1936` | Agfacolor Neu 1936 | Historical chromogenic reversal |
| 58 | `kodak_ektachrome_e100vs` | Kodak Ektachrome E100VS | ISO 100 · E-6 |
| 60 | `anscochrome_5210` | Anscochrome Type 5210 | 100 ASA · reversal |

### Motion-picture color negative (9)

| # | Preset ID | Stock | Speed |
|---:|---|---|---|
| 13 | `cinestill_800t` | CineStill 800T | ISO 800T |
| 14 | `kodak_vision3_250d` | Kodak Vision3 250D | 250D |
| 15 | `kodak_vision3_500t` | Kodak Vision3 500T | 500T |
| 45 | `cinestill_50d` | CineStill 50D | ISO 50 daylight |
| 46 | `fujifilm_eterna_250d` | Fujifilm Eterna 250D | 250D / daylight |
| 47 | `fujifilm_eterna_500t` | Fujifilm Eterna 500T | 500T / tungsten |
| 48 | `kodak_vision3_200t` | Kodak Vision3 200T | 200T / tungsten |
| 49 | `kodak_vision3_50d` | Kodak Vision3 50D | 50D / daylight |
| 50 | `wolfen_nc500` | WOLFEN NC500 | ISO 400 |

### Integral instant color (2)

| # | Preset ID | Stock | Speed |
|---:|---|---|---|
| 16 | `polaroid_time_zero` | Polaroid Time-Zero | SX-70 integral instant |
| 55 | `polaroid_color_600` | Polaroid Color 600 | ASA 640 · current integral chemistry |

### Peel-apart instant color (2)

| # | Preset ID | Stock | Speed |
|---:|---|---|---|
| 17 | `polaroid_669_polacolor_er` | Polaroid 669 Polacolor ER | ISO 80 |
| 54 | `fujifilm_fp_100c` | Fujifilm FP-100C | ISO 100 · peel-apart instant color |

### Historical color process look (1)

| # | Preset ID | Process | Technical identity |
|---:|---|---|---|
| 57 | `technicolor_process_iv_three_strip` | Technicolor Process IV — Three-Strip | Three B/W color-separation negatives and subtractive dye-transfer printing; not a film emulsion |

Technicolor Process IV is selectable alongside the emulsions for creative convenience, but it is deliberately categorized as `creative_color` and carries `metadata.film_emulsion_selector=true`. It must not be described as an emulsion or stock. The descriptor emulates a rich three-primary dye-transfer print impression from an RGB source; it does not reconstruct the original three separate camera records.

## Response-curve coordinate conventions

All preset response points use normalized coordinates: X = 0 shadows/black, X = 0.5 midtones, and X = 1 highlights/white. Tone-curve Y is normalized target lightness `[0,1]` and must be non-decreasing. Chroma-curve Y is a chroma gain bounded by the descriptor contract; below 1 reduces chroma and above 1 increases chroma. The chroma curve may have local maxima or minima.

The default interpolation is PCHIP (shape-preserving piecewise cubic Hermite interpolation). Linear interpolation is also supported. PCHIP avoids unintended overshoot around toe/shoulder transitions and chroma-response extrema. Hue grids use periodic interpolation across the actual calibrated hue anchors and linear interpolation over normalized lightness.

## Cross-model temporal intervention observations

The author reports a similar emulsion-response trajectory in tests with MiniMax H3 Image, Qwen Image 2.1, FLUX.2 Klein, MOSS Image and Krea2: one active intervention near the end is subtle; two near-final interventions are a preferred starting point; three or more are stronger and may become excessive. This is an empirical observation across the tested workflows, not a universal guarantee for every sampler, scheduler or step count. The final sigma boundary is not an extra denoising iteration. Keep emulsion descriptor identity separate from temporal intervention behavior: do not weaken an entry's custom curve to compensate for applying it too many times.

## Authoring provenance and limitations

**The 60 selectable numerical response profiles are creative approximations, not measured reconstructions of original film stocks or color processes.** For the 10 additions in 0.9.2-alpha.2, published manufacturer/product descriptions and historical stock documentation inform the look intent and stock-family identity only. The numerical LCS tone, chroma, hue, temperature and tint values are original Zuanfilm-authored starting points; they are not derived from manufacturer sensitometry, dye-density curves or certified colorimetric targets. These sources do not establish quantitative fidelity.

All 10 new descriptors are explicitly marked `approximate`, `not_measured_stock_profile=true`, and `candidate_pending_h3_krea2_host_validation`. Their matching legacy preset adapters are generated from the canonical descriptors for saved-workflow and compatibility support. The original 50 catalog entries and their descriptor identities are preserved. The Technicolor descriptor is a process-look rather than an emulsion. Aerochrome is especially limited: a conventional RGB image has no captured near-infrared channel, so the profile can only create a false-color-inspired RGB remapping and cannot infer actual infrared reflectance or reliably identify vegetation.

A successful parser or synthetic test establishes that the descriptor loads and returns finite values; it does not prove perceptual film fidelity, colorimetric accuracy, image-structure preservation or suitability across all scenes. Before accepting a new look, compare it against Neutral using the same input image, seed and sampling window. Evaluate multiple skin tones, neutral whites/grays, blues/cyans, greens/yellows, reds/magentas, shadow detail, highlight roll-off and midtone transitions under daylight, tungsten and mixed lighting. Include both portrait and landscape/foliage scenes. Keep the chosen Film Strength and Anti-AI values documented during comparisons.

The user-supplied Krea2 workflow that accompanied the 0.9.1 UI acceptance records `film_emulsion=Neutral`; its successful host run validates node execution and the sampling hook, but it is not stock-specific visual acceptance evidence for the 43 additions since the original 17-look catalog.

All stock names are used descriptively. Zuanfilm Emulsion is an independent, unofficial emulation project and is not affiliated with film manufacturers. Do not describe these profiles as measured or manufacturer-certified stock reproductions.

## Out of scope

Grain, halation, bloom, vignette, chromatic aberration, development push/pull, instant-film edge artifacts, chemical spread, film aging, scanner character and stock-specific development artifacts are not represented by the current latent color transform. They require separate texture, spatial or optical stages and their own validation.
