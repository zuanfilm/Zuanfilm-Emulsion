# Curation and technical notes

## Selection method

The Top Color Movie Films collection is an editorial, non-ranked selection of 100 feature films with especially legible or influential colour identities. It balances historical colour processes, photochemical timing, digital intermediate work, lighting-led palettes, production-design-led palettes, animation and contemporary digital colour languages. The Sci-Fi Movies collection is a separate 150-title cross-era editorial catalog. It is not a claim that any catalog is objectively the best films or the best grades.

## What a descriptor can and cannot reproduce

`LCS_DESC@1.1.0` describes normalized lightness/chroma and six-anchor hue responses relative to the connected VAE's calibrated colour profile. It is not a 3D LUT and does not contain a fixed RGB transform. It cannot recreate lighting, set design, costume colour, lens filtration, exposure, film-stock spectral response, print chemistry, grain, halation, vignetting, camera-negative latitude, scene-specific power windows or the original DI session. Those production decisions shape the look before and during grading.

For that reason, every preset uses `evidence.class = interpreted`, includes a provenance note, and remains marked `not_host_validated`. The descriptor is a starting point for creative grading, not a certified reconstruction. For classic films, surviving prints and restorations may not match a single immutable “original grade.” For modern films, the palette may vary sharply by sequence.

## Response design

Each descriptor has: a monotonic PCHIP lightness mapping; a lightness-dependent chroma gain; global temperature and tint offsets; and a periodic six-hue response grid with five lightness anchors. Skin protection is enabled selectively for naturalistic looks and reduced for intentionally stylized colour designs. Optical characteristics such as grain, halation, bloom and lens diffusion are intentionally excluded.

## Compatibility

- Schema: `LCS_DESC@1.1.0`
- Coordinate system: `LCS_PROFILE_RELATIVE_HUE@1.0.0`
- Required capabilities: `lcs3d`, `valid_six_anchor_hue_ring`
- VAE fingerprint binding: false
- Model-specific values embedded: false
- The built-in **Top Color Movie Films** node emits only a JSON-compatible descriptor mapping. It ships inside the Zuanfilm Emulsion package under `atlases/`; no companion custom-node installation is required.


## Films Atlas strength policy

All descriptors consumed through Zuanfilm Emulsion Mode `Films Atlas` are converted with a consumer-side strength ceiling of `2.0×`. The applied ceiling is the lower of `2.0×` and an optional descriptor-authored `metadata.max_strength`. This does not rewrite the portable descriptor, and it does not change Film Emulsions mode, whose own preset ceilings remain authoritative.


## Sci-Fi Movies Atlas: moderated variation and interpretation

The Sci-Fi Movies Atlas contains 150 titles in ten editorial groups of 15. The initial response set was intentionally the broadest, but owner review found that too many entries were too extreme for normal image-generation use. The complete Sci-Fi response set has therefore been moderated by blending every response deviation 40% toward its neutral reference (retaining 60% of the original deviation).

The adjustment applies consistently to all 150 descriptors:

- Tone response outputs are blended toward the identity curve `y=x`.
- Scalar chroma and hue chroma-gain values are blended toward neutral gain `1.0`.
- Global temperature/tint and hue-grid tone, hue, temperature and tint offsets are blended toward `0.0`.
- Curve input coordinates, PCHIP interpolation, hue-grid topology, title identity, editorial grouping and the `2.0×` Film Strength ceiling are preserved.

All 150 tone curves and all 150 complete color responses remain unique. Numeric deviations are now 60% of the previous authored values (within six-decimal serialization tolerance). Tone-curve and color-response metadata revisions are both `1.1.0`; each preset also records the `0.60` adjustment factor and its neutral reference in `metadata.response_softening`.

Post-softening measurements: tone-deviation span `0.420961` (previous Atlas maximum `0.319000`), tone-deviation population SD `0.079673` (previous maximum `0.064283`), scalar chroma span `1.184601` (previous maximum `1.639370`), hue-shift span `0.078839` (previous maximum `0.036419`), hue chroma-gain span `0.600000` (previous maximum `0.758638`), global temperature span `0.247014` (previous maximum `0.163310`) and global tint span `0.206481` (previous maximum `0.089840`). Sci-Fi remains widest in tone spread, hue-shift spread, global temperature and tint. It is intentionally no longer the widest in scalar chroma or hue chroma gain; this is the trade-off of the 40% softening request.

The machine-readable before/after records are retained in the separate maintainer workspace. These are descriptor-value spread statistics, not perceptual-quality or scene-match measurements. Users can still find expressive metallic, neon, split-color, pastel, neutral, high-key and deep-print directions, but the most severe responses are moderated. Each entry remains `interpreted` / `not_host_validated`; no numeric curve is claimed to be measured from a film frame or studio LUT.

The title list was editorially cross-checked for genre breadth using AFI, BFI and Rotten Tomatoes' science-fiction film resources. Those sources inform discovery and context only; they do not provide or validate the numeric descriptor responses.
