# LCS_DESC@1.1.0 — Portable Latent Color-Response Descriptor

## 1. Purpose

`LCS_DESC@1.1.0` is the current model-agnostic interchange contract. Earlier `LCS_DESC@1.0.0` descriptors remain accepted for compatibility. The contract describes a desired color response in a calibrated LCS color domain. Film-emulsion, cinema-look, photography, lighting and original creative Atlases can emit the same descriptor type. New descriptors use `LCS_DESC@1.1.0` and `LCS_HUE_RESPONSE@1.1.0`; earlier payloads remain supported and default the new tint fields to zero. The current machine-readable [JSON Schema](../schemas/lcs_desc_1.1.0.schema.json) defines the structural contract; the Python runtime additionally validates cross-field constraints such as anchor requirements and matrix row sums.

An LCS_DESC describes **what color response is wanted**. It does not contain the VAE's measured basis, latent vectors, diffusion model weights, scheduler constants, physical optical kernels or a decoded-image LUT.

The active `LCS_PROFILE` supplies the VAE-specific coordinate geometry. The LCS evaluator maps the normalized descriptor response into that profile's actual chromatic anchors and applies it to the supported latent domain.

## 2. Architectural separation

```mermaid
flowchart TD
    ATLAS[Film / Cinema / Photo / Lighting Atlas] -->|LCS_DESC| EVAL[LCS Color Evaluator]
    PROFILE[LCS_PROFILE: VAE-specific geometry] --> EVAL
    MODEL[MODEL + sampler adapter] --> EVAL
    EVAL --> HOOK[Latent response hook]
    HOOK --> OUT[Generated image]
    OPT[LCS_OPTICAL_DESC: separate optional contract] -. future compositing .-> EVAL
```

- `LCS_PROFILE`: measured VAE color geometry and calibration diagnostics.
- `LCS_DESC`: normalized, portable look/response description represented as a JSON-compatible mapping.
- `LCS_EVALUATOR`: interprets the descriptor in the active profile's coordinates.
- `LCS_OPTICAL_DESC`: a separate future contract for bloom, halation, diffusion, grain and other optical/texture behavior. `LCS_DESC.links.optical_descriptors` only records references; the current evaluator does not apply those effects.

A descriptor is not bound to one VAE fingerprint. It is interpreted against the connected profile, and the descriptor declares the capabilities it requires. The public ComfyUI `LCS_DESC` socket carries a plain JSON-compatible mapping. It does not require downstream Atlas nodes to import or instantiate Zuanfilm.Emulsion's internal Python dataclass.

## 3. Categories and evidence

Allowed `identity.category` values:

- `film_emulsion`
- `cinema_look`
- `photography_look`
- `lighting_look`
- `creative_color`

`evidence.class` distinguishes the origin of the look:

| Class | Meaning |
|---|---|
| `measured` | Derived from documented measurements or manufacturer sensitometric/spectral data. |
| `reconstructed` | Reconstructed from measurable references or published data, with the reconstruction method stated. |
| `interpreted` | An interpretation of reference images, movie frames or a cinematographic language. |
| `original` | An original creative response authored for the descriptor. |
| `approximate` | An approximate creative emulation or starting point without full measured validation. |

The evidence class must never be inferred from the descriptor category. A cinema look is usually `interpreted` or `original`; a film stock preset may still be `approximate` even when it carries a manufacturer's stock name.

`evidence.validation.status` records actual validation state, for example `not_validated`, `experimental`, `h3_experimental`, `user_approved_reference` or `measured_validation`. A visual approval on one workflow is not a claim of physical emulsion accuracy.

## 4. Coordinate convention

The required coordinate declaration is:

`LCS_PROFILE_RELATIVE_HUE@1.0.0`

Response data use normalized domains:

- Lightness `L`: normalized black-to-white coordinate, normally `[0, 1]`.
- Hue `h`: semantic hue turns `[0, 1)`, with six cyclic sectors in the fixed order `red → yellow → green → cyan → blue → magenta → red`.
- Chroma gain: unitless multiplier, with `1.0` as identity.
- Tone offset: normalized lightness displacement.
- Hue shift: normalized hue turns.
- Temperature bias: hue/lightness-localized displacement along the active profile's derived warm/cool direction.
- Tint: global green/magenta displacement; localized `tint_bias` values use the profile-derived green/magenta direction.

The six semantic hue sectors are mapped through the connected LCS_PROFILE's measured anchor angles. They are **not** interpreted as six equally spaced latent directions. No profile basis, VAE channel count, patch dimension or absolute latent coefficient is stored in a descriptor.

## 5. Response fields

### `response.tone_response`

A normalized lightness mapping curve:

```json
{
  "interpolation": "pchip",
  "points": [[0.0, 0.0], [0.5, 0.5], [1.0, 1.0]]
}
```

Input and output values are normalized lightness. PCHIP preserves authored curve shape while avoiding overshoot; `linear` is also supported.

### `response.chroma_response`

A chroma-gain curve indexed by resulting lightness:

```json
{
  "interpolation": "pchip",
  "points": [[0.0, 1.0], [0.5, 1.0], [1.0, 1.0]]
}
```

A gain below 1 reduces chroma; above 1 increases it. Curves should be conservative. They are not physical film sensitometry unless backed by appropriate measurements.

### `response.global_temperature`

A scalar warm/cool displacement along the active profile's derived warm/cool axis. This is a global color bias and can tint all chromatic regions. New descriptors should prefer hue/lightness-localized `temperature_bias` when a global cast is not intended.

### `response.global_tint` (v1.1.0)

A scalar green-to-magenta displacement along the active profile's derived tint axis. The descriptor value is normalized to `[-1, 1]`, with zero as identity. Positive values move toward magenta; negative values move toward green. The tint axis is derived from the profile's green and magenta anchors after removing the black-to-white lightness component and orthogonalizing against the warm/cool axis. Global tint is intentionally global; use localized `tint_bias` for hue/lightness-specific behavior.


### `response.hue_response` (optional)

Schema: `LCS_HUE_RESPONSE@1.1.0` for new descriptors. The parser also accepts `LCS_HUE_RESPONSE@1.0.0`, for which `tint_bias` is implicitly zero.

The tables have shape `[6, N]`: six semantic hue rows and one value per `lightness_anchors` entry.

- `tone_offset`: additional lightness displacement.
- `hue_shift`: hue displacement in normalized turns.
- `chroma_gain`: multiplicative selective chroma response.
- `temperature_bias`: hue/lightness-localized warm/cool displacement.
- `tint_bias`: hue/lightness-localized green/magenta displacement, bounded to `[-0.10, 0.10]`.

Hue is interpolated with periodic shape-preserving PCHIP; lightness is interpolated linearly between strictly increasing anchors. The first and final hue anchors meet continuously at the red seam.

`neutral_protection` fades hue-dependent response toward zero as normalized chroma approaches the neutral axis. `skin_protection` is a smooth, hue-coordinate attenuation region. It is **not** semantic face detection or spatial skin segmentation.

### `response.hue_response.channel_interaction` (optional)

A 6×6 row-stochastic matrix that mixes the six hue-sector response rows before hue interpolation. It describes controlled cross-sector influence: each output sector's response is a convex combination of authored sector responses. Each matrix row must contain finite values in `[0, 1]` and sum to 1. The default is the identity matrix with `enabled: false`.

This is a response-field interaction, not a claim that LCS hue sectors are physical film emulsion layers. Film-layer/coupler physics belongs in a separate process simulator or a separately calibrated extension.

## 6. Protection semantics

The current LCS evaluator applies the following rules:

1. Hue-dependent tone offset, hue shift, temperature bias and tint bias fade near neutrals and through the configured skin-hue protection region.
2. Positive chroma boosts from the descriptor's base tonal chroma curve are attenuated in the skin-hue region.
3. Positive hue-selective chroma boosts are likewise attenuated in the skin-hue region.
4. Negative chroma deltas remain available for selective desaturation; protection does not force all skin-region chroma gains back to 1.
5. Nonzero `global_temperature` and `global_tint` remain global by definition and are not attenuated by hue-specific skin protection. Descriptors seeking localized behavior should use `temperature_bias` and `tint_bias` and set the global values to zero.

The skin protection is color-coordinate-only. It may overlap some non-skin objects with similar hue and may miss skin hues outside the configured region. Each descriptor must validate a range of skin tones and illuminants before being approved.

## 7. Compatibility requirements

`compatibility.required_capabilities` declares what the active `LCS_PROFILE` must provide:

- `lcs3d` is required for color-response evaluation.
- `valid_six_anchor_hue_ring` is required when `hue_response` is present.

A hue-aware descriptor is rejected if the profile's six-anchor cyclic geometry is invalid. A descriptor without hue response can still use tone/chroma behavior when the hue ring is unavailable.

The descriptor must set:

- `vae_fingerprint_bound: false`
- `model_specific_values_embedded: false`

Contrast, Exposure and overall saturation sliders are **consumer/evaluator controls**, not part of `LCS_DESC`. The descriptor encodes its complete intended response in the tone, chroma, global temperature/tint and optional hue-response fields. This keeps the look independent of the user interface of any one consumer. `Zuanfilm Emulsion` exposes additional neutral-default refinements separately.

Model/scheduler timing is not part of LCS_DESC. If temporal color behavior is added later, it must reference a separately calibrated temporal contract rather than embed FLUX/H3 timestep constants here.

## 8. Full JSON structure

```json
{
  "schema": "LCS_DESC@1.1.0",
  "identity": {
    "id": "cinema.blue_hour_suspense",
    "name": "Blue Hour Suspense",
    "category": "cinema_look",
    "version": "1.0.0",
    "sort_order": 100
  },
  "description": "An original cool-blue shadow and restrained warm-highlight interpretation.",
  "tags": ["cinematic", "blue-hour", "cool-shadows"],
  "coordinate_system": "LCS_PROFILE_RELATIVE_HUE@1.0.0",
  "compatibility": {
    "required_capabilities": ["lcs3d", "valid_six_anchor_hue_ring"],
    "vae_fingerprint_bound": false,
    "model_specific_values_embedded": false
  },
  "response": {
    "tone_response": {
      "interpolation": "pchip",
      "points": [[0.0, 0.02], [0.5, 0.5], [1.0, 0.97]]
    },
    "chroma_response": {
      "interpolation": "pchip",
      "points": [[0.0, 0.95], [0.5, 1.0], [1.0, 0.92]]
    },
    "global_temperature": 0.0,
    "global_tint": 0.0,
    "hue_response": {
      "schema": "LCS_HUE_RESPONSE@1.1.0",
      "enabled": true,
      "hue_order": ["red", "yellow", "green", "cyan", "blue", "magenta"],
      "interpolation": "periodic_pchip_lightness_linear",
      "lightness_anchors": [0.0, 0.25, 0.5, 0.75, 1.0],
      "tone_offset": [[0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0]],
      "hue_shift": [[0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0]],
      "chroma_gain": [[1,1,1,1,1], [1,1,1,1,1], [1,1,1,1,1], [1,1,1,1,1], [1,1,1,1,1], [1,1,1,1,1]],
      "temperature_bias": [[0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0]],
      "tint_bias": [[0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0], [0,0,0,0,0]],
      "neutral_protection": {"fade_start": 0.02, "fade_end": 0.14},
      "skin_protection": {"enabled": true, "hue_center": 0.095, "half_width": 0.12, "strength": 0.8},
      "channel_interaction": {
        "enabled": false,
        "matrix": [[1,0,0,0,0,0],[0,1,0,0,0,0],[0,0,1,0,0,0],[0,0,0,1,0,0],[0,0,0,0,1,0],[0,0,0,0,0,1]]
      }
    }
  },
  "evidence": {
    "class": "original",
    "method": "artist-authored response tables",
    "confidence": "experimental",
    "sources": [],
    "validation": {"status": "not_validated", "target_profiles": []}
  },
  "metadata": {},
  "links": {"optical_descriptors": []}
}
```

The example numbers are illustrative, not recommended calibrated values.

## 9. Atlas authoring contract

An Atlas entry should:

1. Store or construct a valid `LCS_DESC@1.1.0` JSON-compatible mapping. Existing v1.0 mappings remain valid inputs.
2. Validate it in the Atlas authoring/test tool before release; the runtime consumer validates again.
3. Expose ComfyUI `RETURN_TYPES = ("LCS_DESC",)`.
4. Emit the mapping itself, not a dependency on Zuanfilm.Emulsion's Python dataclass.
5. Preserve stable descriptor IDs and evidence/provenance when copying or deriving an entry.
6. Declare `valid_six_anchor_hue_ring` only when the descriptor actually contains a hue-response block.
7. Provide a default connected visualization through a consumer such as `Zuanfilm Emulsion`, plus test records for supported LCS_PROFILE families.
8. Never store VAE-specific PCA bases, raw latent coefficients, model-specific sampler constants or undocumented profile-specific offsets in the descriptor.

Minimal node pattern:

```python
class CinemaAtlasEntry:
    RETURN_TYPES = ("LCS_DESC",)
    RETURN_NAMES = ("Film Atlas",)
    FUNCTION = "emit"
    CATEGORY = "LCS Atlas/Cinema"

    def emit(self):
        # The loader returns a normal dict; your Atlas can also construct this
        # payload from its own JSON/data source without importing Zuanfilm.Emulsion.
        descriptor = load_my_entry_json()
        return (descriptor,)
```

The node does not need to depend on Zuanfilm.Emulsion's `FilmStockPreset` or `LCSDescriptor` internals. It emits a JSON-compatible mapping with the `LCS_DESC@1.1.0` schema. `Zuanfilm Emulsion` validates and parses that mapping at the consumer boundary. Stable IDs, category and evidence are preserved across Atlas implementations.

## 10. Migration and compatibility

- The bundled film entries are canonical LCS_DESC files in `presets/lcs_desc/film_emulsions/`.
- Existing `LCS_FILM_EMULSION_PRESET@1.2.0` and `@1.3.0` files remain supported as legacy/custom inputs.
- Existing saved workflows containing the former `Film Stock` mode label are normalized to the current `Film Emulsions` label at execution.
- The obsolete `Zuanfilm Emulsion Emulsion (Legacy)` and `Zuanfilm Emulsion Grade (Legacy)` ComfyUI nodes are no longer registered; new workflows use the unified Zuanfilm Emulsion node.
- Built-in Atlas collection nodes under `atlases/` expose the visible output label **Film Atlas** while retaining the `LCS_DESC` socket wire type. Compatible external Atlas nodes may choose their own visible label but should emit a JSON-compatible `LCS_DESC@1.1.0` mapping. Workflows route that descriptor into `Zuanfilm Emulsion` through the optional `Films Atlas` socket with Mode `Films Atlas`.

## 11. Research and licensing discipline

The descriptor contract is an independent LCS Color design. SpektraFilm and Emulsifier inform the research vocabulary and physical-process distinctions, but this implementation does not bundle their source code or profile assets. A descriptor's evidence and license/provenance should be explicit. A creative interpretation must not be labeled as measured sensitometry.
