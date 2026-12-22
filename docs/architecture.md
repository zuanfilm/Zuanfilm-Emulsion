# Zuanfilm Emulsion Architecture

**Public architecture reference · Image workflow · V1.0.0**

This document describes the production public package. The evergreen installation and operation guide is [README.md](../README.md); detailed runtime contracts are in [Technical Implementation](technical_implementation.md).

## System overview

Zuanfilm Emulsion separates six responsibilities:

1. **Photographic intent** — built-in film-emulsion looks and portable external `LCS_DESC` mappings.
2. **VAE transport** — capability observation and validated encode/decode handling for calibration stills.
3. **VAE-specific calibration** — the composite `LCS_PROFILE`, with a dependent detail profile created only when Soft Focus or Texture is requested.
4. **Spatial compensation** — independently selected patch geometry for Anti-AI.
5. **Sampling execution** — one post-CFG hook that resolves the active sigma schedule and applies the selected operations inside an inclusive step window.
6. **Reporting** — an in-memory configuration snapshot on the `report` STRING output; optional local JSON artifacts only after explicit opt-in.

```mermaid
flowchart LR
  subgraph intent[Photographic intent]
    STOCK[Film Emulsions]
    DESC[LCS_DESC]
    ATLAS[Built-in / external Atlas]
    SWITCH[Atlas Switch]
    ATLAS --> SWITCH --> DESC
  end
  subgraph runtime[Unified image grading]
    MODEL[MODEL]
    VAE[VAE]
    NODE[Zuanfilm Emulsion]
    BRIDGE[Shared VAE bridge]
    CAL[Internal calibration]
    COLOR[LCS_PROFILE]
    DETAIL[Optional detail profile]
    HOOK[Post-CFG hook]
    ANTI[Anti-AI]
    FILM[Film / descriptor response]
    SOFT[Soft Focus]
    TEXTURE[Texture]
    MODEL --> NODE
    VAE --> NODE
    VAE --> BRIDGE --> CAL --> COLOR
    CAL -. when detail requested .-> DETAIL
    NODE --> HOOK
    COLOR --> HOOK
    DETAIL -. optional .-> HOOK
    HOOK --> ANTI --> FILM --> SOFT --> TEXTURE
  end
  STOCK --> NODE
  DESC --> NODE
  TEXTURE --> OUT[Modified MODEL prediction]
```

The look description does not contain a VAE-specific basis or model-specific sampling constants. The connected VAE determines how the portable look is measured and transported into its latent coordinates; the active ComfyUI model supplies the latent-format conversion and sampler callback.

## Shared VAE bridge

`emulsion/vae_bridge.py` is the calibration-time boundary for public VAE `encode()` and `decode()` calls. It observes metadata such as `latent_dim`, `not_video`, channel count, device and declared layouts, then validates the tensors actually returned. Optional metadata is not treated as proof of tensor layout.

The production package grades still images. Some VAEs expose a still image through a singleton temporal wrapper at their public boundary. The bridge may add or remove that singleton dimension only when the VAE's declared contract authorizes it. It does not collapse multi-frame data into one image. For a known 3D wrapper whose image batching could otherwise be interpreted as a temporal sequence, calibration sends independent still samples separately and reassembles only validated image batches.

The bridge does not modify calibration bases, film equations, Soft Focus, Texture or sampler timing. Decoder alternatives discovered on the wrapper are diagnostic observations only and are not invoked automatically. See [VAE-Agnostic Bridge](vae-agnostic-bridge.md) for the transport contract.

## Calibration stages

The three calibration artifacts are related but are not three jobs run on every generation:

| Stage | When it runs | Artifact | Establishes |
|---|---|---|---|
| VAE color calibration | Required when no valid fingerprint-matched color profile exists or `recalibrate` is selected | `LCS_PROFILE@1.4.0` | Canonical latent color subspace, anchors and compensation geometry bundle |
| Shared detail calibration | Only when Soft Focus or Texture is nonzero and a matching profile is unavailable or recalibration is requested | `LCS_SHARPNESS_PROFILE@13.0.0` | VAE-specific Soft Focus and Texture response directions |
| Soft Focus tonal response | Only when Soft Focus is nonzero and a matching measured response is unavailable or recalibration is requested | `LCS_TONAL_COMPENSATION@1.3.0` nested data | Decoder-measured safe tonal compensation support |

The default production color calibration is OKLCH V2: 512 deterministic training stimuli and 128 independent holdout stimuli. The exact Z-Image Turbo VAE fingerprint retains the legacy HSV exception. The exact Qwen Image 2.1 fingerprint uses supervised semantic-hue OKLCH V2. These choices are fingerprint-scoped, not selected by a model-name allowlist. Details and accepted Qwen metrics are documented in [Calibration Protocols](calibration-protocols.md) and [Qwen Image 2.1](qwen-image-2.1.md).

## Calibration artifacts

### `LCS_PROFILE@1.4.0`

The profile contains the canonical 2×2 film basis, VAE fingerprint, mean, color anchors and independently measured compensation subprofiles for 1×1, 2×2, 3×3 and 4×4 patches. Anti-AI resolves the basis matching its selected patch size. Film grading continues to use its canonical overlapping 2×2 / stride-1 transform geometry.

Profiles are fingerprint-bound. The profile/cache identity is based on the connected VAE's state, not its filename, model family or latent channel count. A detail profile is also bound to the identity of the color profile used to produce it.

### `LCS_SHARPNESS_PROFILE@13.0.0`

The shared detail profile stores the measured Soft Focus direction and the three Texture frequency bands: microtexture, fine detail and medium structure. It is deferred while both controls are zero. The profile retains decoder-validation and tonal-compensation diagnostics so partial or unavailable measurement states remain explicit.

## Anti-AI and spatial compensation

Anti-AI is a source-normalization correction in calibrated LCS coordinates, controlled by one `0…100` intensity slider. Its zero value is an exact bypass. The independent `antiAI_space` selector chooses patch size and stride; the default is 1×1 / stride 1. A matching VAE-calibrated compensation basis is required for each patch dimension.

When windows overlap, the implementation overlap-adds only the correction delta. It does not average full latent patches or reconstruct the orthogonal residual. The original residual is carried through.

## Spatially coherent film transform

Film and Atlas responses operate on overlapping 2×2 latent windows with stride 1. Each window is projected into the calibrated three-dimensional LCS. The selected tone, chroma and optional hue/local-bias response modifies those coordinates; reconstruction adds only the measured-subspace correction back to the source latent.

Contrast, Exposure, Saturation, Temperature and Tint are manual refinements around the selected photographic response. Film Strength is a continuous global `0…2×` scale in both Film Emulsions and Films Atlas modes. A selected profile may impose a lower ceiling.

The complete transform is still-image spatial processing. Multi-frame tensors are rejected by the public runtime; no temporal-response or frame-to-frame processing is provided.

## Zuanfilm Emulsion execution

Zuanfilm Emulsion is the sole public grading node. It requires `MODEL` and `VAE`, and accepts an optional `Films Atlas` `LCS_DESC` input. It exposes `Film Emulsions` and `Films Atlas` modes. When Films Atlas mode is selected, the built-in emulsion selector remains visible but is disabled; its last selection is retained when switching modes.

The node internally obtains the color profile and, when requested, the shared detail profile. It clones the model patcher and adds one post-CFG hook. The hook resolves the actual sigma schedule, converts the denoised prediction using the model's `latent_format.process_out()` method, requires BCHW still-image latents, applies Anti-AI and film/Atlas response, then applies Soft Focus followed by Texture when active. It restores the model representation using `process_in()` and returns the modified prediction.

A neutral, identity configuration can pass the original model through without attaching a sampler hook. Calibration and transform controls do not alter the model or VAE weights.

## Public node surface

The public package registers seven node classes:

- `ZuanfilmEmulsion` — Zuanfilm Emulsion grading node.
- `ZuanfilmTopColorMovieFilms` — Top Color Movie Films Atlas.
- `ZuanfilmNinetiesMovieFilms` — 90s Movie Films Atlas.
- `ZuanfilmTopHorrorMovies` — Top Horror Movies Atlas.
- `ZuanfilmTopActionMovies` — Top Action Movies Atlas.
- `ZuanfilmSciFiMovies` — Sci-Fi Movies Atlas.
- `ZuanfilmAtlasSwitch` — Atlas source and look selector.

The five Atlas collections and Atlas Switch appear under `Zuanfilm/Emulsion/Atlases`; the grading node appears under `Zuanfilm/Emulsion/Grade`. VAE and detail calibration classes are internal service modules, not registered UI nodes. Research/diagnostic nodes are not part of the public registry.

The frontend Matrix Rain header and Reset Controls row are presentation/interaction elements. They do not change sockets, calibration math, cache identity or sampler behavior.

## Report output

The `report` STRING output is an in-memory pre-sampling configuration/calibration snapshot using `LCS_REPORT@1.3.0`. It cannot know whether future sampler callbacks will run. JSON persistence is disabled by default. Setting `ZUANFILM_EMULSION_WRITE_REPORTS=1` before starting ComfyUI opts in to local configuration and final-runtime JSON files under the resolved report directory (normally `ComfyUI/output/ZuanfilmEmulsion/reports/` when launched from the ComfyUI root). Set `ZUANFILM_EMULSION_REPORT_DIR` to override it. See `docs/privacy-and-local-data.md`.

## Compatibility and validation

The evidence set records nine host-tested ComfyUI workflow identities across seven connected-VAE fingerprints. This is a set of recorded workflow tests, not a universal allowlist or guarantee for every checkpoint, VAE variant, sampler, host build or resolution. The MiniMax H3 Image entry refers to a still-image workflow.

Compatibility has distinct evidence levels: VAE bridge compatibility, successful fingerprint-scoped calibration, actual sampler runtime execution, warm-cache reuse and matched photographic output review. A successful runtime report establishes that the hook executed for the tested workflow, not that every effect or scene is photographically accepted. Decoder-dependent tonal compensation may report `bounded_partial`, `estimated_geometry_fallback` or `unavailable`; those states are not equivalent to full decoder verification.
