# Hue-Selective Film Response

All 59 canonical film-emulsion descriptors carry an enabled, stock-specific hue/lightness response grid; the separate Technicolor Process IV selector entry is a creative-color process-look descriptor and also carries an enabled hue response. The original photographic stocks retain their six-anchor calibrated hue geometry, and the two instant-film candidates add distinct warm-pastel and soft-natural response families. These are creative H3-oriented responses, not measured sensitometric profiles.

Individual tables can express subtle transitions such as blue-to-cyan, green-to-yellow and stock-specific red/magenta behavior. The response is interpolated periodically over hue and linearly over lightness, with a neutral-axis fade and optional hue-based skin protection. The current hue-response contract also carries a localized `tint_bias` field alongside `temperature_bias`. The skin protection is not semantic face segmentation and may also influence objects sharing similar hue coordinates.

All updated tables are pending MiniMax H3 host validation. Confirm that each look retains its own color relationships without creating global casts, over-saturation or structure changes.


## Purpose

A hue-aware stock may selectively adjust tone, hue, chroma and warm/cool displacement by both source hue and source lightness. Each emulsion has its own response grid; the values are not shared globally across the library.

This is an experimental Zuanfilm.Emulsion creative response, not a measured sensitometric film profile. Velvia 50 and Gold 200 were the first prototypes, but their original prototype tables are not the final v0.6.2 candidate tables. At that historical point, the 15 then-established emulsions retained their existing H3-oriented response tables and the two newly added instant-film candidates were pending host validation. The current 60-look selector retains the original 17 looks and adds 42 stock-inspired film-emulsion descriptors plus one separately classified Technicolor Process IV look; all additions are explicitly marked for host validation. Earlier subjective approval of Portra 400 and CineStill 800T applies only to earlier versions of their response tables.

## Calibrated hue coordinates

Zuanfilm.Emulsion's stored chromatic anchor order is `R, B, G, M, C, Y`, followed by black and white. Hue processing reorders the six chromatic anchors semantically as:

`red → yellow → green → cyan → blue → magenta → red`.

For each chromatic anchor, the black-to-white component is removed using the calibrated achromatic axis. The remaining six vectors define points in the two-dimensional chroma plane. The red anchor defines the angular origin; an orthogonal direction is derived from the achromatic axis and red vector. Both possible plane orientations are checked, and the orientation that best preserves the semantic cyclic order is selected.

**The six anchors are not assumed to be equally spaced in the measured LCS plane.** The engine records their actual angular gaps. It maps the measured intervals onto a canonical semantic hue coordinate in six equal semantic sectors. This makes a portable preset table possible while respecting the non-uniform hue geometry of each VAE profile.

A cyclic hue calibration is considered usable only when each semantic anchor gap is at least 5° and no gap exceeds 175°. A degenerate or incorrectly ordered ring does not invalidate the existing three-dimensional color profile; it only prevents hue-aware presets from running. Ordinary tone and chroma presets remain available.

Calibration logs report:

- cyclic-order validity;
- minimum and maximum angular gap;
- mean and standard deviation of anchor gaps;
- minimum-to-maximum chroma anchor radius ratio.

These are geometry diagnostics, not a perceptual accuracy score. A well-formed ring does not prove that the LCS coordinate hue exactly matches display-referred HSV or human color appearance.

## Response coordinates

For each patch, the source LCS coordinates are decomposed into source lightness and a two-dimensional chroma vector. The source hue and lightness are used to look up four response fields:

| Field | Meaning | Units |
|---|---|---|
| `tone_offset` | Additional hue-dependent lightness displacement | normalized LCS lightness |
| `hue_shift` | Hue displacement along the canonical semantic wheel | normalized hue turns |
| `chroma_gain` | Multiplicative hue-selective chroma factor | unitless, centered at 1 |
| `temperature_bias` | Additional warm/cool-axis displacement | normalized chroma-axis units |
| `tint_bias` | Additional green/magenta-axis displacement | normalized chroma-axis units |

The hue shift is converted back through the measured anchor geometry before rotating the patch chroma vector. This avoids treating non-uniform physical anchor angles as uniformly spaced.

The response is blended by Film Strength. The existing emulsion tone curve, tonal chroma curve, global contrast/exposure/saturation controls and emulsion-level temperature/tint remain active. The hue-aware response is additive and does not replace these existing controls. Global Temperature and Tint are separate manual controls; localized temperature/tint fields remain part of each descriptor identity.

## Smoothness and protection

Hue interpolation is periodic shape-preserving cubic interpolation over six semantic hue anchors. The first and final hue positions meet continuously at the red seam. Lightness is linearly interpolated between the preset's lightness anchors. This avoids hard hue bins and does not introduce a discontinuity at red/magenta wraparound.

Two protections are supported:

1. **Neutral protection** smoothly fades hue-selective changes toward zero as chroma approaches the neutral axis, where hue is mathematically unstable.
2. **Skin-hue protection** attenuates positive chroma boosts from both the base tonal chroma response and the hue-selective chroma table around a configurable canonical hue region. Negative chroma deltas remain available for intentional selective desaturation. Hue/tone/temperature additions are also reduced in the protected region. This protection is hue-coordinate based and does not cancel every possible global stock temperature displacement.

No spatial skin segmentation is performed. This is a soft color-coordinate protection, not semantic face recognition. It must be validated on a range of skin tones and illumination conditions.

## Preset contract

The optional hue response is introduced by `LCS_FILM_EMULSION_PRESET@1.3.0`. The loader continues to accept `@1.2.0` presets unchanged. A 1.2.0 preset without `hue_response` follows the original v0.5.2 processing path.

All 59 canonical film-emulsion descriptors include an enabled v1.3.0 hue block; the separate Technicolor Process IV process-look descriptor is also hue-enabled. The Neutral utility selection is deliberately separate and has no emulsion descriptor or hue table. A v1.3.0 hue block contains:

- schema `LCS_HUE_RESPONSE@1.1.0`;
- semantic `hue_order` fixed to red/yellow/green/cyan/blue/magenta;
- `lightness_anchors` including 0 and 1;
- five six-by-lightness response tables: `tone_offset`, `hue_shift`, `chroma_gain`, `temperature_bias` and `tint_bias`;
- `neutral_protection` thresholds;
- optional `skin_protection` configuration.

Bounds are enforced when loading presets. The initial implementation limits chroma multipliers to `[0.5, 1.5]`, hue shifts to `[-0.08, 0.08]` turns, temperature bias to `[-0.10, 0.10]`, and tone offsets to `[-0.10, 0.10]`. These are guardrails for the experimental format, not recommendations to use the extremes.

## Historical first prototypes (v0.5.3)

### Fujifilm Velvia 50

The first prototype explored restrained blue/cyan and green chroma preferences, a small blue-to-cyan displacement, a luminous-yellow highlight lift, and soft skin-hue protection.

### Kodak Gold 200

The first prototype explored luminous yellow response, restrained blue/cyan chroma, and a small warm-axis bias concentrated in shadows.

These descriptions document the original direction only. Their numerical tables were subsequently revised, and all 59 current canonical film-emulsion descriptors now have individual hue/lightness response tables; the separate Technicolor process-look descriptor is also hue-enabled. The current values remain H3-oriented creative candidates, not values measured from original film emulsions.

## Acceptance tests

Before approving a hue-aware preset on MiniMax H3, compare the same generated latent and seed against a fully bypassed LCS reference. Test:

- multiple skin tones under daylight, tungsten and mixed illumination;
- blue sky, cyan water, green foliage, yellow flowers and magenta details;
- neutral gray/white/black objects to verify neutral protection;
- shadow, midtone and highlight versions of the same hue;
- hue transitions around red/magenta to detect wraparound artifacts;
- no hue-aware behavior when the profile reports invalid anchor order;
- unchanged outputs for v1.2.0 presets without hue response;
- residual preservation outside the calibrated three-dimensional LCS subspace.

Suggested visual acceptance criteria are smooth hue transitions, no skin hue discontinuity, no color contamination in near-neutrals, controlled chroma gains, and no obvious hue banding. Record image crops and workflow control settings. Screenshot previews are useful for qualitative review but should not be treated as calibrated colorimetric measurements.

## Research boundary

The hue-coordinate idea is informed by the calibrated anchor geometry discussed in *The Latent Color Subspace: Emergent Order in High-Dimensional Chaos* (Pach et al., 2026). This implementation uses its own profile-derived semantic hue mapping and periodic response grids. It does not copy the paper's FLUX basis, claim an identical HSL mapping, or inherit its temporal statistics. The H3 hue geometry must be evaluated from the connected H3 VAE profile itself.


## v0.6.2 collection-wide candidate behavior

Skin protection attenuates positive chroma gain from both the base tonal chroma curve and the hue-selective chroma table. Negative chroma deltas remain available, so descriptors can selectively desaturate red/orange regions while retaining blue/green emphasis elsewhere. Hue/tone/temperature/tint additions use the combined neutral-fade and skin-protection weight. This remains a smooth hue-coordinate protection, not semantic face segmentation. A descriptor with nonzero `global_temperature` or `global_tint` retains that global white-balance-like displacement; hue-specific skin protection does not neutralize these global controls. Use localized `temperature_bias` and `tint_bias` tables when the look should vary by hue and lightness.

All 60 selectable photographic looks can receive the shared Anti-AI source correction before their stock response when its intensity is above zero. The compensation moderates elevated source chroma, global contrast and dense lower tones in calibrated LCS coordinates. It is not an image-model detector and is not part of the `LCS_DESC` emulsion contract. Neutral with Anti-AI at zero or above can isolate the correction from emulsion behavior. The patch geometry is selected separately through `antiAI_space`.
