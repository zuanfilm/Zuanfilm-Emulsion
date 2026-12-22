# Zuanfilm Emulsion

<p align="center">
  <img src="docs/Zuanfilm-emulsion-header.png" alt="Zuanfilm Emulsion — Analog character. Digital precision." width="100%" />
</p>

**Analog character. Digital precision. Built for the AI age.**


**VAE-calibrated photographic color rendering, Soft Focus and latent Texture for ComfyUI.**  
**Evergreen documentation · V1.0.0**

Zuanfilm Emulsion is a latent-space photographic rendering system. It applies stock-specific film-emulsion responses, portable color descriptors, and two independent calibrated latent-detail effects to denoised predictions during diffusion sampling. It is designed around one central rule: **describe a look independently from the VAE-specific geometry and model-specific sampling adapter that execute it.**

For a concise project overview aimed at artists, workflow authors and model developers, see the independent [project pitch](https://github.com/zuanfilm/Zuanfilm-Emulsion/blob/main/pitch.md).

**Previously host-tested AI models:** Nine ComfyUI workflows have been host-tested across seven distinct connected-VAE fingerprints: **MiniMax H3 Image, Qwen Image 2.1, Krea 2 Turbo FP8, Anima, Z-Image Turbo, FLUX.2 Klein, Ideogram 4, Ideogram 4.6, and Moss / Kromoss BF16.** These are specific recorded workflow identities, not blanket certification of every checkpoint, VAE variant, sampler, host version or future release.

The system does not simply grade a decoded RGB image. It measures a three-dimensional color subspace in the connected VAE's latent representation, transforms the calibrated color coordinates, and restores the orthogonal latent residual. The main **Zuanfilm Emulsion** node owns calibration orchestration: it loads or generates the composite `LCS_PROFILE` internally and creates the shared detail profile only when Soft Focus or Texture is moved away from zero. The calibration engines remain reusable internal services, but are no longer exposed as standalone ComfyUI nodes.



---

## At a glance

- **Photographic emulsions:** a curated library of 60 looks (59 film-emulsion responses and one process look), plus Neutral as an identity utility.
- **Portable looks:** `LCS_DESC` lets independent Atlas nodes describe tone, chroma, global temperature/tint, six-anchor hue/lightness behavior and provenance without importing this package's Python classes.
- **Built-in Atlas collections:** the `atlases/` directory ships five curated descriptor collections in the same installation: **Top Color Movie Films** (100 references), **90s Movie Films** (100 references, ten from each year 1990–1999), **Top Horror Movies** (100 references), **Top Action Movies** (100 references) and **Sci-Fi Movies** (150 cross-era science-fiction references in ten editorial groups). The Sci-Fi Atlas contains 150 unique tone curves and 150 unique complete color responses. Following owner review, every tonal and chromatic deviation has been softened by 40% toward its neutral reference. The moderated collection retains the widest tonal spread and remains especially broad in hue shift, temperature and tint; scalar chroma and hue chroma-gain spreads are intentionally no longer the widest. Its curves are original Zuanfilm interpretations, not measured scene grades or source LUTs; all entries remain `not_host_validated` pending owner-side ComfyUI review. All five collections reuse the same `LCS_DESC@1.1.0` contract and shared loader, for **550 built-in movie references** in total. Film Emulsions and Films Atlas share one continuous global Film Strength range of **0–2×**; selected profiles may impose a lower ceiling.
- **Photographic response:** each emulsion carries its own tonal, chromatic, six-anchor hue, localized temperature/tint and skin-protection behavior.
- **Consistent grading UX:** directional controls share a signed `−100…+100` scale with zero neutral; Film Strength and Anti-AI use `0…100` intensity scales while retaining independent internal ranges.
- **Contextual hover help:** Emulsion controls, Atlas selectors and Atlas Switch sockets expose their detailed descriptions in a readable hover panel while preserving native ComfyUI widget interaction and workflow serialization.
- **Anti-AI:** an optional source-correction intensity control on a shared `0–100` scale. `0` is an exact bypass; `100` applies the full current correction.
- **`antiAI_space`:** select the patch size and stride used by Anti-AI, with independently calibrated color subspaces for patch sizes from one to four latent cells. New nodes default to **1×1 / stride 1**, the softest H3-tested geometry so far.
- **Soft Focus:** an independent non-negative VAE-calibrated control for the existing negative-displacement response and its decoder-measured tonal compensation. Zero is an exact bypass.
- **Texture:** an independent non-negative control that enhances the existing microtexture, fine-detail and medium-structure frequency bands. It modulates existing latent detail and does not add random noise or synthesize grain. Soft Focus and Texture can be active together.
- **Shared VAE bridge:** one validated encode/decode boundary serves color, Soft Focus and Texture calibration. Independent still-image batches are preserved, including the singleton temporal wrapper used by some ComfyUI VAEs. The **public image pipeline** accepts still images only. **Single-frame 5D latent wrappers are reduced to BCHW for still-image transforms and restored losslessly before the model adapter's `process_in()` call; multi-frame latent and decoded sequences are rejected.** The package does not apply temporal filtering or video-frame modulation.
- **One installation:** Zuanfilm Emulsion is the grading node, accompanied by **five cinematic Atlas collection nodes** under `Zuanfilm/Emulsion/Atlases` and one Atlas Switch. VAE and detail calibration remain internal services; all built-in Atlases expose a clearly named **Film Atlas** output with the portable `LCS_DESC` wire type, which also accepts external collections.
- **Downloadable workflow baselines (10):** the GitHub source archive and Comfy Registry package include ten original ComfyUI graphs under [`workflows/`](workflows/README.md). Nine correspond to the previously host-tested workflow identities listed below; the additional Ming Image graph is supplied as a workflow baseline and is not counted as a host-tested identity. The graph files are preserved as supplied and may require third-party custom nodes and model assets.
- **Previously host-tested model workflows (9):** MiniMax H3 Image, Qwen Image 2.1, Krea 2 Turbo FP8, Anima, Z-Image Turbo, FLUX.2 Klein, Ideogram 4, Ideogram 4.6 and Moss / Kromoss BF16. These are evidence-backed workflow examples across seven connected-VAE fingerprints, not a universal model allowlist or a guarantee for every checkpoint, VAE variant, sampler or release. The exact connected VAE fingerprint and runtime latent-format interface define the calibration/runtime identity.
- **Sampler-aware execution:** one post-CFG hook resolves the actual sigma schedule and applies the selected response only inside the inclusive sampling window.
- **Execution reports and privacy:** the `report` STRING output is an in-memory configuration/calibration snapshot (`LCS_REPORT@1.3.0`). No JSON report files are written by default. Users who explicitly enable local report persistence with `ZUANFILM_EMULSION_WRITE_REPORTS=1` receive a configuration snapshot and a terminal runtime report under `ComfyUI/output/ZuanfilmEmulsion/reports/` when ComfyUI is launched from its root directory. Set `ZUANFILM_EMULSION_REPORT_DIR` to choose another output directory. No report is uploaded by the package. See [Privacy and local data](docs/privacy-and-local-data.md). Atlas Switch provenance remains a structured terminal log event.

Film names identify intended creative character. Bundled entries are approximate, testable looks—not measured sensitometry, manufacturer-certified reproductions or claims of affiliation with film manufacturers.

Film Strength uses the same continuous linear mapping in **Film Emulsions** and **Films Atlas** modes: UI `0 = 0×`, `25 = 0.5×`, `50 = 1×`, `75 = 1.5×`, and `100 = 2×`. The slider never plateaus because of a mode-level cap. Individual emulsion or Atlas profiles may declare a lower maximum (currently `1×` or `2×`); their response stops at that intentional profile ceiling while the slider still controls the rest of the grading pipeline. The global 2× maximum is enforced in the shared selection and latent-transform paths, including direct Python callers and compatible external `LCS_DESC` nodes.

## System architecture

Zuanfilm Emulsion separates **look description**, **VAE transport and capability discovery**, **internal VAE calibration**, **spatial compensation geometry**, and **sampling execution**. The public ComfyUI surface is one unified node; calibration remains internal. These layers share explicit contracts but do not assume that different VAEs have interchangeable latent coordinates.

### The complete path

```mermaid
flowchart LR
    subgraph LOOKS["01 · Photographic and creative intent"]
        EMULSIONS["Film Emulsions Library"]
        DESC["LCS_DESC<br/>Portable Look"]
    end

    subgraph RUN["02 · Single-node grading and internal calibration"]
        MODEL["MODEL"]
        VAE["VAE"]
        BRIDGE["Shared VAE bridge"]
        NODE["Zuanfilm Emulsion"]
        ORCH["Internal calibration orchestration"]
        COLOR["LCS_PROFILE<br/>Canonical film basis + compensation bundle"]
        SHARP["Optional LCS_SHARPNESS_PROFILE<br/>created only when Soft Focus or Texture ≠ 0"]
        HOOK["Post-CFG hook<br/>denoised prediction x₀"]
        SPACE["Anti-AI<br/>+ `antiAI_space`"]
        FILM["Emulsion / Descriptor"]
        FREQ["Soft Focus → Texture"]
        MODEL --> NODE
        VAE --> NODE
        VAE --> BRIDGE --> ORCH
        ORCH --> COLOR
        COLOR -. "color-profile binding" .-> SHARP
        VAE --> ORCH
        ORCH -. "only when needed" .-> SHARP
        NODE --> HOOK
        HOOK --> SPACE --> FILM --> FREQ
    end

    EMULSIONS --> NODE
    DESC --> NODE
    COLOR --> HOOK
    SHARP --> FREQ
    FREQ --> OUT["Modified prediction<br/>returns to sampler"]

    classDef intent fill:#382d46,stroke:#b49acb,color:#fff,stroke-width:1px;
    classDef calibration fill:#1f3d4c,stroke:#75b7d0,color:#fff,stroke-width:1px;
    classDef runtime fill:#244336,stroke:#81c6a0,color:#fff,stroke-width:1px;
    classDef output fill:#4a3c25,stroke:#d8b56a,color:#fff,stroke-width:1px;
    class EMULSIONS,DESC intent;
    class VAE,BRIDGE,COLOR,SHARP,ORCH calibration;
    class MODEL,NODE,HOOK,SPACE,FILM,FREQ runtime;
    class OUT output;
```

### Responsibility boundaries

| Layer | Owns | Does not own |
|---|---|---|
| `LCS_DESC` / emulsion descriptor | Intended tone, chroma, hue and photographic identity | VAE PCA basis, latent channel layout or sampler step constants |
| VAE bridge and calibration services | Discover capabilities; preserve independent still-image batches; normalize singleton-time 5D wrappers; reject multi-frame latent/decoded sequences; generate, validate, fingerprint and cache composite color/detail profiles | Film/emulsion identity or temporal-frame processing |
| `LCS_PROFILE` | VAE-calibrated bundle containing the canonical film color space and internal compensation subprofiles for patch sizes 1–4 | Emulsion identity or sampler-specific temporal behavior |
| `LCS_SHARPNESS_PROFILE` | Calibrated frequency/detail directions plus VAE-measured shadow, midtone and highlight compensation response | Emulsion response curves or image-space blur kernels |
| Zuanfilm Emulsion node | User-facing `MODEL`/`VAE` entry point, shared cache policy and orchestration of existing calibration services | A claim that two models share identical latent behavior |

## Why calibration happens: three VAE-specific measurements

Zuanfilm Emulsion does not assume that two VAEs encode the same photograph into the same latent coordinates. A latent channel index is not a universal color, luminance or detail channel. The node therefore measures the connected VAE before applying a film response or a Soft Focus / Texture intervention. **Calibration is measurement and profile construction, not model training:** it does not update the diffusion model or VAE weights.

### A plain-language walkthrough

Think of VAE calibration as a **measurement session for a new image translator**. A VAE translates ordinary pixels into the compressed numerical representation used by a diffusion model, then translates the finished latent back into an image. Different VAEs can describe the same visible color or texture with different numbers. Emulsion therefore measures the exact VAE connected to the node instead of assuming that one universal set of latent color or detail values will work everywhere.

A camera or printer analogy is useful: before trusting a device to reproduce color, you show it known reference colors and check how it responds. Emulsion does the equivalent in latent space. It does not retrain the VAE, modify its weights or teach the diffusion model new concepts. It builds measurement profiles that guide Emulsion's own photographic operations.

The process looks like this:

```text
Known color and (when needed) detail test patterns
                         │
                         ▼
             The exact connected VAE
                         │ encode / decode
                         ▼
             Measured latent responses
                         │
              ┌──────────┴──────────┐
              ▼                     ▼
       VAE color profile       Optional detail profile
              │                     │
              └──────────┬──────────┘
                         ▼
             Reused during sampling
```

1. **Identify the connected VAE.** Emulsion discovers the connected VAE's public state and builds a short deterministic fingerprint from sorted tensor names, shapes, data types and up to 512 evenly spaced values per tensor. This is a bounded-cost cache identity, not a full byte-for-byte checksum of every weight. A profile measured for one fingerprint is not silently reused for another.
2. **Show it a broad, repeatable set of colors.** The production default uses **512 OKLCH V2 training stimuli plus 128 independent held-out stimuli**. The training set is used to estimate the color basis; the separate holdout measures how the fitted basis behaves on samples not used during fitting. An exact, evidence-backed legacy exception remains for one specific Z-Image VAE fingerprint; that profile uses the historical HSV protocol. New and otherwise unreviewed fingerprints use OKLCH V2 by default.
3. **Find its main color directions.** Emulsion uses Principal Component Analysis (PCA) to discover three dominant directions in the VAE's measured color response. These are not universal red, green or blue channels; they are coordinates learned from this VAE's own responses. The result is stored in the composite `LCS_PROFILE@1.4.0`.
4. **Keep the rest of the latent information.** During a color transform, Emulsion changes the calibrated three-dimensional color coordinates and preserves the orthogonal residual—the remaining part of the latent patch. This avoids treating every latent value as though it were a color control. It is a separation within the measured subspace, not proof that all natural-image content is perfectly disentangled from color.
5. **Measure detail only when requested.** If Soft Focus or Texture is nonzero, Emulsion measures 72 sinusoidal gratings and 24 mixed-frequency texture patterns to discover the VAE-specific latent detail directions. Decoder-backed validation measures representative frequency and texture retention. An additional eight-sample microdetail check determines whether extra bounded fine-detail reconstruction headroom is justified; the boost is disabled when the measured baseline already meets its target.
6. **Run the Soft Focus response measurements only when needed.** If Soft Focus is nonzero, Emulsion also compares deterministic grayscale grating probes at several lightness levels before and after the existing Soft Focus displacement. The tonal-compensation calibration separately measures a 16-tone by four-strength response surface, with explicit lightness-retention, tail, clipping and detail-safety tests. Unsupported tone/strength regions remain inactive rather than being filled by guesses.
7. **Save and reuse the measurements.** The color and detail profiles are tied to the exact VAE fingerprint (and the detail profile also to its source color-profile identity). Once valid profiles are saved in `data/cache/`, later generations can reuse them. Changing a grading slider does not normally require measuring the VAE again; an invalid schema, changed VAE identity or explicit `recalibrate` request does.

One useful way to separate the responsibilities is: **the film or Atlas look describes the photographic character; the VAE profile describes how that particular latent space represents color; and the detail profile describes how that VAE responds to Soft Focus and Texture.** The look remains portable while the measurements are specific to the connected VAE.

### What the measurements do—and do not—tell you

- The color profile measures a VAE-specific three-dimensional subspace using controlled solid-color images. Explained variance describes how much variation in those calibration samples the three components capture. The held-out projection residual measures information outside that subspace; it is not a decoded photograph error, a Delta E score or a photographic quality rating.
- Decoder-backed detail and Soft Focus measurements are only available when the connected VAE exposes a usable decoder. If a decoder-dependent stage is skipped or reports a partial status, Emulsion records that limitation rather than treating the measurement as fully verified.
- Calibration does not guarantee that every model, sampler, prompt or scene will produce identical photographic results. Host testing is still needed for each actual model/VAE/sampler workflow. The fingerprint-scoped production protocol, profile schema and cache identity policy are documented in [Calibration Protocols](docs/calibration-protocols.md).

There are three distinct calibration artifacts. They are related, but they are not three jobs that run on every generation:

| Calibration | When it is requested | Persisted artifact | What it establishes |
|---|---|---|---|
| **1. VAE color calibration** | Required when no valid color profile exists, or when `recalibrate` is selected | Composite `LCS_PROFILE` (`.safetensors`) | The VAE-specific three-dimensional color coordinates, neutral/chromatic anchors and compensation subspaces |
| **2. Shared detail calibration** | Only when Soft Focus or Texture is nonzero, and no matching profile exists or `recalibrate` is selected | `LCS_SHARPNESS_PROFILE` (`.safetensors`, legacy internal identifier retained) | The VAE-specific Soft Focus direction and the three latent frequency/detail bands used by Texture |
| **3. Soft Focus response calibration** | Only when Soft Focus is nonzero, and no matching response sidecar exists or `recalibrate` is selected | `LCS_NEGATIVE_SOFT_RESPONSE` JSON sidecar | A decoded measurement of how the existing Soft Focus displacement attenuates grating detail and affects basic tonal/clipping observations |

### 1. VAE color calibration — the foundation

The node sends deterministic solid-color stimuli through the exact `VAE` connected to Zuanfilm Emulsion. Production calibration is selected by the connected VAE fingerprint, never by checkpoint or model label. The production path uses the 512-stimulus OKLCH V2 distribution and a separate 128-stimulus holdout for every connected VAE fingerprint by default. The exact Z-Image fingerprint `62c3219dde05b7ec` is the current evidence-based exception and retains the legacy HSV protocol because its candidate did not improve the shared held-out latent projection-residual metric. New and otherwise unreviewed fingerprints use OKLCH V2; they are not silently routed to the old protocol. Every profile and cache remains isolated by the exact connected VAE fingerprint. The legacy path remains available for the exact Z-Image fingerprint and controlled rollback; it uses 192 deterministic HSV color samples, 12 neutral-ramp values and eight semantic anchors (212 actual training images), plus a separate 48-image held-out set. This is not the default production calibration budget. Both paths discover the latent channel count rather than assuming a fixed layout.

From the encoded training samples, calibration calculates a mean and a three-component PCA color basis, then measures black, white and six chromatic anchors. The held-out projection residual, explained variance, chroma reference geometry and hue-anchor diagnostics are saved with the profile. These are diagnostics of the calibrated solid-color subspace—not decoded natural-image error or proof that color and structure are perfectly disentangled.

The result is one composite `LCS_PROFILE@1.4.0`. It contains the canonical 2×2 patch color basis used by film emulsions, `LCS_DESC` and detail calibration, plus independent compensation subprofiles for 1×1, 2×2, 3×3 and 4×4 patches used by **`antiAI_space`**. The orthogonal latent residual is preserved when the calibrated color coordinates are transformed. This calibration is essential because the same RGB color can occupy different latent coordinates in different VAEs. The exact Z-Image exception is selected by its VAE fingerprint, not its model name; the same checkpoint label connected to a different VAE fingerprint follows the default OKLCH V2 path.

### 2. Detail calibration — the shared Soft Focus / Texture profile

The shared detail profile depends on both the connected VAE and the canonical color profile. It is deliberately deferred while **Soft Focus = 0 and Texture = 0**, because both controls have exact-zero bypasses and there is no reason to pay the calibration cost when neither effect is requested.

When either control is nonzero, the node encodes 72 sinusoidal grating stimuli and 24 low-contrast mixed-frequency texture probes. It removes the calibrated color-subspace and DC components before measuring frequency-dependent latent responses. The resulting `LCS_SHARPNESS_PROFILE` retains the existing negative-displacement direction used by Soft Focus and the separate microtexture, fine-detail and medium-structure directions used by Texture. Decoder-backed probes also measure reconstruction, detail retention and bounded runtime headroom where the VAE exposes a usable decoder.

The profile is tied to the exact VAE fingerprint **and** the fingerprint of the color profile from which it was measured. This calibration is latent frequency/detail measurement, not decoded-RGB sharpening, an edge detector or a Gaussian blur kernel. The internal artifact retains its historical `LCS_SHARPNESS_PROFILE` identifier; the public positive control is named **Texture**.

### 3. Soft Focus response — a separate diagnostic

When **Soft Focus is nonzero**, the node performs an additional measurement after it has a valid detail profile. It encodes nine deterministic grayscale grating probes: three spatial frequencies at three orientations. It decodes the baseline probes and the same latent probes after the existing Soft Focus displacement at four reference strengths. The measurements summarize modulation-transfer attenuation and record basic luminance, clipping and finite-pixel safety observations.

This result is a separate JSON sidecar, not another color or detail basis. Its cache identity includes the VAE fingerprint, color-profile fingerprint, Soft Focus direction fingerprint, image size and probe settings. It is **diagnostic-only**: it does not automatically fit a new strength curve, replace the existing Soft Focus transform or rewrite the detail profile. The exact Qwen Image 2.1 VAE has an additional offline gain-comparison experiment; that path remains explicitly experimental and is not a general gain applied to other VAEs.

### When each calibration runs

The three stages are conditional:

| Soft Focus / Texture setting | Required work when a valid cache is not present |
|---|---|
| Both `0` | VAE color calibration only. The shared detail profile and Soft Focus response sidecar are deferred. |
| Texture nonzero, Soft Focus `0` | VAE color calibration and the shared detail profile. No Soft Focus response sidecar is requested. |
| Soft Focus nonzero, Texture `0` | VAE color calibration, shared detail profile and the Soft Focus response diagnostic. |
| Both nonzero | VAE color calibration, shared detail profile and the Soft Focus response diagnostic. Both effects then run sequentially on the same denoised latent. |

A transition from both-zero to either nonzero may trigger the first detail calibration if that VAE has never had a profile generated. A transition from Soft Focus zero to nonzero may trigger the first response sidecar. **Changing either numeric strength does not itself change the VAE color or shared detail cache identity.** Once the matching profiles exist, the sliders can be adjusted independently under `use_cache`.

### Cache modes and why the first run can take longer

The node has one shared **Cache Mode**:

- **`use_cache` (default):** loads valid fingerprint- and settings-matched artifacts. A missing or invalid artifact is generated and saved. The Soft Focus JSON sidecar has its own identity and can be a cache hit even when the shared detail profile is also being loaded.
- **`recalibrate`:** deliberately bypasses valid cache entries and rebuilds every calibration stage required by the current Soft Focus and Texture values. Use it when you intentionally want to repeat measurements, not for ordinary slider changes.

The profile files live under `data/cache/` inside the custom-node installation. Keep this directory between ComfyUI sessions. Changing the connected VAE, deleting the cache, changing a calibration/profile schema, or selecting `recalibrate` can cause the affected stage to run again. A matching VAE fingerprint is necessary but not sufficient: the dependent detail profile and Soft Focus response artifact also validate their upstream color-profile, direction and measurement identities. A stale artifact is not forced into service when its schema or dependency identity no longer matches.

The `report` snapshot reports each requested stage's status—for example `cache_hit`, `calibrated`, `recalibrated`, `deferred_zero_strength` or a non-blocking diagnostic status. The snapshot is created before sampling, so it describes configuration and calibration results, not future sampler callback success.

**Why this matters:** without the measurements, a film preset would be mapped into guessed latent coordinates and Soft Focus and Texture would act along guessed latent directions. The calibration cost is paid once per required VAE/profile identity, then reused. It is the measurement step that lets the same portable photographic intent adapt to different latent spaces without pretending those spaces are identical.

## The latent color-subspace model

For one flattened latent patch `p`, calibrated mean `μ`, and orthonormal three-column basis `B`, the runtime separates the patch into a three-dimensional color coordinate `c` and an orthogonal residual `r`:

\[
 c=(p-\mu)B, \qquad r=p-\bigl(\mu+cB^T\bigr)
\]

The selected photographic response changes only the calibrated color coordinate. Reconstruction restores the untouched residual:

\[
 p'=\mu+c'B^T+r
\]

This is the defining preservation boundary of Zuanfilm Emulsion: the selected color response is expressed in the measured color subspace, while the rest of the patch representation is carried through unchanged. The profile is empirical and VAE-specific; orthogonality does not imply that the three coordinates are a universal perceptual color space or that every natural-image feature is perfectly disentangled.

### Film rendering and compensation are separate internal components

The canonical component of `LCS_PROFILE` remains a 2×2 latent-patch profile. It drives bundled emulsions, `LCS_DESC` evaluation, and the existing shared detail calibration relationship.

The same public `LCS_PROFILE` object also contains independently calibrated compensation subprofiles for 1×1, 2×2, 3×3 and 4×4 windows, all derived from the same connected VAE and color-stimulus family. This is necessary because the flattened feature width changes with patch size:

\[
 D=C\cdot P^2
\]

where `C` is the VAE latent channel count and `P` is the spatial patch dimension. For a 24-channel latent representation, the calibrated feature widths are 24, 96, 216 and 384 respectively. A basis calibrated for one width is never silently reused for another.

```mermaid
flowchart TB
    CALIB["Internal VAE calibration service"]
    STIM["Encode deterministic color stimuli<br/>through the connected VAE"]
    CALIB --> STIM
    STIM --> P1["P = 1<br/>C × 1²"]
    STIM --> P2["P = 2<br/>C × 2²"]
    STIM --> P3["P = 3<br/>C × 3²"]
    STIM --> P4["P = 4<br/>C × 4²"]
    P2 --> CANON["Canonical 2×2 film color basis"]
    P1 --> BUNDLE["Internal compensation subprofiles<br/>one fingerprint · four feature spaces"]
    P2 --> BUNDLE
    P3 --> BUNDLE
    P4 --> BUNDLE
    CANON --> PROFILE["Public LCS_PROFILE<br/>canonical component + compensation bundle"]
    BUNDLE --> PROFILE
    classDef source fill:#342d45,stroke:#aa91c5,color:#fff;
    classDef p fill:#1f4050,stroke:#82bdd3,color:#fff;
    classDef result fill:#244635,stroke:#8ac8a2,color:#fff;
    class CALIB,STIM source;
    class P1,P2,P3,P4 p;
    class BUNDLE,CANON,PROFILE result;
```

The canonical component and all compensation subprofiles are serialized together in one `.safetensors` asset and bound to the same VAE fingerprint. Zuanfilm Emulsion invokes the VAE-calibration service internally. When either Soft Focus or Texture is nonzero, it passes that composite profile to the internal shared detail-calibration service. The former helper nodes (VAE Calibration, detail calibration and Descriptor Loader) are not registered in ComfyUI. The package exposes Zuanfilm Emulsion as its grading node plus five built-in Atlas collection nodes (**Top Color Movie Films**, **90s Movie Films**, **Top Horror Movies**, **Top Action Movies**, and **Sci-Fi Movies**) under `Zuanfilm/Emulsion/Atlases`, containing 550 movie-look descriptors in total. The VAE and detail engines remain internal services. No profile cables are required in the standard workflow.

## `antiAI_space` and Anti-AI

`antiAI_space` controls the spatial windows used only by Anti-AI. Patch size determines the feature dimension and therefore which calibrated compensation subspace is selected. Stride determines how densely windows are evaluated. When windows overlap, only the calibrated compensation delta is reconstructed with normalized overlap-add; the full patches and their orthogonal residuals are not averaged together.

| `antiAI_space` | Patch size | Stride | Spatial behavior | Calibration requirement |
|---|---:|---:|---|---|
| 1×1 / stride 1 | 1×1 | 1 | One native latent cell per evaluation; current default and softest H3-tested response | Internal 1×1 subprofile |
| Legacy 2×2 / stride 2 | 2×2 | 2 | Existing non-overlapping baseline | Internal 2×2 subprofile; canonical 2×2 fallback for legacy profiles |
| 2×2 / stride 1 | 2×2 | 1 | Dense overlapping windows | 2×2 subprofile; canonical profile can serve as fallback |
| 3×3 / stride 3 | 3×3 | 3 | Non-overlapping larger context | 3×3 subprofile |
| 3×3 / stride 2 | 3×3 | 2 | Moderate overlap | 3×3 subprofile |
| 3×3 / stride 1 | 3×3 | 1 | Dense overlap and larger context | 3×3 subprofile |
| 4×4 / stride 2 | 4×4 | 2 | Larger context with overlap | 4×4 subprofile |

The internal calibration bundle is generated for the four patch dimensions. Stride does not change the per-window feature width, so the same patch-size subprofile can be evaluated at each supported stride. Spatial padding is replicate-only at the bottom/right edge where needed to ensure every latent cell is covered. Normalized overlap-add divides each reconstructed location by its actual coverage count, including borders.

### Anti-AI intensity

Anti-AI is the only user-facing compensation intensity control. The separate legacy enable switch is retained as a hidden workflow-compatibility field and is no longer authoritative.

| UI value | Resolved internal strength | Meaning |
|---:|---:|---|
| `0` | `0.00` | Exact source-correction bypass; no compensation patch extraction or basis projection is performed |
| `25` | `0.25` | 25% blend of the current correction delta |
| `50` | `0.50` | 50% blend of the current correction delta |
| `75` | `0.75` | 75% blend of the current correction delta |
| `100` | `1.00` | Full current correction response |

The UI uses the same `0…100` intensity scale as Film Strength. Intermediate values resolve linearly to internal strength `0.0…1.0` and scale the correction delta rather than independently changing the internal contrast, lightness and chroma parameters. The geometry choice is independent of intensity. Anti-AI is applied in both supported modes: Film Emulsions and Films Atlas.

### Anti-AI response and rationale

Anti-AI is a restrained source-normalization stage in the calibrated three-dimensional LCS color coordinates. It is not an image-source detector, a face/skin detector or a claim that every generated image has the same color bias. Its purpose is to moderate recurring visual tendencies observed in some generated inputs—dense lower tones, pronounced global contrast and elevated chroma—before the selected emulsion expresses its own character. The calibrated-subspace transform preserves the orthogonal latent residual.

The current full-strength response uses fixed internal values: lightness retention `0.97`, lightness offset `0.00`, midtone pull `0.055`, midtone center `0.50`, Gaussian midtone sigma `0.30`, and chroma retention `0.90`. The lightness pivot is the mean source lightness across spatial windows for each batch item.

First, retain 97% of lightness variation around that mean, without a global negative offset:

\[L_1=\bar L+0.97(L-\bar L)\]

Calculate a Gaussian weight centered on normalized midtone `0.50`:

\[w=\exp\left[-\frac{1}{2}\left(\frac{L_1-0.50}{0.30}\right)^2\right]\]

Apply a restrained pull toward the midtone center and retain 90% of the chroma vector:

\[L_2=L_1+(0.50-L_1)(0.055w),\qquad C_2=0.90C\]

The public strength `s` blends the full correction delta with the original coordinates:

\[X_{out}=X+s(X_{corrected}-X)\]

At `s=0`, the transform is bypassed exactly. At `s=1`, the full response is applied. The revised 0.97 retention and zero offset reflect the author's visual comparison across different generated samples: reduce the correction's global tonal effect rather than systematically darkening the source. These values are a photographic/creative baseline and can be revised after further evaluation.

## Portable descriptor contract

The current descriptor contract supports global and hue/lightness-localized temperature and tint responses. The latest descriptor and hue-response schemas add two complementary capabilities:

- `response.global_tint`: a global green-to-magenta displacement in the active profile's calibrated chromatic subspace, with a normalized descriptor value in `[-1, 1]`.
- `response.hue_response.tint_bias`: a six-hue-by-lightness table for localized green/magenta displacement. Its values are bounded to `[-0.10, 0.10]`, matching the localized temperature-bias scale.

The six semantic hue rows are ordered `red`, `yellow`, `green`, `cyan`, `blue`, `magenta`. Each row can vary across the descriptor's increasing `lightness_anchors`. The existing `temperature_bias`, `hue_shift`, `chroma_gain` and `tone_offset` fields remain independent. Skin protection is a descriptor-level artistic policy: entries may enable it, reduce it or disable it when the intended look deliberately colors skin (for example, a strong green cinematic environment). Neutral-axis protection remains a separate control for hue-dependent operations near low chroma.

Earlier descriptors remain accepted; missing global tint and local tint-bias values default to zero, and the original schema identity is preserved when an earlier descriptor is serialized back. New Atlas entries should use the current descriptor and hue-response schemas. Descriptors remain independent of VAE-specific bases and model-specific sampling constants. Machine-readable schemas are maintained in the [`schemas`](schemas/) directory. See [`docs/lcs-desc-standard.md`](docs/lcs-desc-standard.md) for the detailed interchange contract.

The manual Temperature and Tint controls on Zuanfilm Emulsion are consumer refinements, separate from these descriptor-authored identity fields. Their neutral value is `0.00`; Temperature moves cool-to-warm and Tint moves green-to-magenta. Both use the active profile's measured anchors, remove the black-to-white lightness component and use independently derived directions. The Tint direction is orthogonalized against Temperature to reduce control cross-coupling.

## Built-in Atlas collections

To create or curate an additional movie entry, follow [Creating a new movie Atlas entry](#creating-a-new-movie-atlas-entry). The guide covers descriptor JSON, stable IDs, catalog records, expected counts, optional hue/lightness matrices, evidence labels and validation. Adding a title to an existing collection is data authoring; it does not require a new ComfyUI node class.

The bundled **Top Color Movie Films**, **90s Movie Films**, **Top Horror Movies**, **Top Action Movies**, and **Sci-Fi Movies** collections are documented in [Built-in Atlas collections](docs/atlases.md). They ship 550 portable movie-look descriptors in this single Emulsion installation. The Emulsion **mode** selector, each Atlas collection's primary **film** selector and the Atlas Switch **Selected Atlas** row use a white/black high-contrast treatment so users can identify the grading source and current look at a glance. Each Atlas uses combined chromatic and tonal variation; genre/era-specific tone families are authored at descriptor level. The revised Action Atlas curves reduce systematic high-tone lift and deep-toe compression with an adaptive per-descriptor identity blend; no shared replacement curve is applied. When multiple collections are connected in one workflow, use **Zuanfilm Atlas Switch** to choose the active source from a live **Selected Atlas** dropdown and change its upstream selection through **Selected Look**. The switch passes the selected `LCS_DESC` object through unchanged; it does not duplicate catalog data or change the Emulsion mode automatically. Its source/selection event summary is written to the ComfyUI terminal log; only the **Film Atlas** socket is connected to Emulsion.

## Creating a new movie Atlas entry

A movie Atlas entry is a **portable `LCS_DESC@1.1.0` color-response description**. It is not a copied film frame, a source LUT or a VAE-specific latent profile. The entry describes an authored cinematic interpretation—its tone curve, chroma behavior, optional hue/lightness refinements, global temperature/tint bias and provenance. At runtime, Zuanfilm Emulsion evaluates that description using the color profile measured for the VAE connected to the grading node.

This separation is what makes an Atlas entry reusable: the movie look does not contain a PCA basis, latent vectors, channel-specific coefficients, checkpoint name or sampler timestep table. It describes a look; the connected VAE determines how that look is transported into its latent color space.

### Add one movie to an existing collection

The built-in collections are data-driven. To add an entry to **Top Color Movie Films**, **90s Movie Films**, **Top Horror Movies**, **Top Action Movies** or **Sci-Fi Movies**, you normally add one JSON descriptor and one catalog record. You do not need to create another ComfyUI node class for every movie.

```mermaid
flowchart TD
    A["Choose a movie and define its visual intent"] --> B["Create one LCS_DESC JSON file"]
    B --> C["Save it in the collection's presets/ folder"]
    C --> D["Add its ID, label and filename to catalog.json"]
    D --> E["Update EXPECTED_COUNT and collection documentation"]
    E --> F["Validate descriptor, catalog and tests"]
    F --> G["Select the movie from the Atlas node"]
    G --> H["Film Atlas · LCS_DESC"]
    H --> I["Zuanfilm Emulsion · Films Atlas mode"]
    classDef author fill:#3b2d47,stroke:#ad91c4,color:#fff;
    classDef data fill:#1d4050,stroke:#79b9d0,color:#fff;
    classDef validate fill:#4b3d25,stroke:#d8b76e,color:#fff;
    classDef runtime fill:#244635,stroke:#7fbe95,color:#fff;
    class A author;
    class B,C,D data;
    class E,F validate;
    class G,H,I runtime;
```

1. **Choose the collection and define the visual intent.** Decide which movie, release year, genre/era group and palette/tonal family the entry belongs to. Write a short description of the image-making character you intend to express: for example, *cool cyan shadows, neutral skin, warm practical highlights and a compressed midtone range*. Avoid describing an exact grade unless you have reliable evidence for it.

2. **Create a stable descriptor ID.** Use a lowercase, globally distinctive identifier beginning with a letter and containing only lowercase letters, numbers, periods, underscores or hyphens. A useful convention is `cinema.<collection>.<movie_slug>_<year>`, for example `cinema.horror.the_example_haunting_2026`. The ID is the stable machine identity used by the catalog, provenance and external workflows. Do not change it merely to reorder the selector.

3. **Create the preset file.** Add a new `.json` file to the collection's `presets/` directory. Use the descriptor schema below. Keep the filename simple and unique, such as `the_example_haunting_2026.json`. The built-in loader only accepts a basename ending in `.json`; it rejects directory traversal and filenames that attempt to leave the collection folder.

4. **Author the response curves.** `tone_response` maps normalized source lightness to output lightness. It must start at `x=0`, end at `x=1`, contain 3–64 points, and remain non-decreasing to avoid tonal inversions. `chroma_response` maps normalized lightness to a chroma multiplier in the range `0…2`. Use `pchip` for a smooth, shape-preserving curve or `linear` for piecewise-linear interpolation. Keep both curves intentional and avoid unnecessary points; more points are not automatically more accurate.

5. **Set global color bias and provenance.** `global_temperature` and `global_tint` each use `−1…+1`. A movie interpretation is usually `interpreted` or `original`, not `measured`. State your method and sources honestly. If the curve is an editorial reading of film stills, say so; do not call it a measured film grade or original studio LUT. Start with `validation.status = "not_host_validated"` until it has been checked in the target ComfyUI workflow.

6. **Add the catalog record.** Edit the collection's `catalog.json` and append one record with a unique `label`, the exact descriptor `id`, and the descriptor's exact `file` basename. The built-in selector displays `label`; the loader matches the selected label back to the ID and filename. Optional fields such as `name`, `year`, `group`, `palette_family`, `tonal_family` and `description` keep catalog tools and documentation useful.

7. **Update the collection count.** Each collection's `node.py` declares `EXPECTED_COUNT`. Increase it to match the new number of records in `catalog.json`. The shared loader rejects a catalog whose length differs from this constant, and also rejects duplicate IDs, labels or filenames. The loader checks that the preset schema is `LCS_DESC@1.1.0` and that `identity.id` matches the catalog ID.

8. **Validate and review.** Parse the descriptor, verify its ID, filename and catalog entry, run the Atlas tests, then host-test it in ComfyUI. Check skin, neutrals, saturated colors, shadows, highlights and gradients. A passing JSON/schema test proves the descriptor contract is valid; it does not prove the look is aesthetically accepted or a faithful reconstruction of the source film.

### Minimal valid movie descriptor

The following is a deliberately small starter example. It uses a monotonic tone curve and a restrained chroma response. Replace the example title, year, description, palette values and sources with your own authored research. It is **not** a pre-approved look or a measured claim about a real movie.

```json
{
  "schema": "LCS_DESC@1.1.0",
  "identity": {
    "id": "cinema.example.the_example_haunting_2026",
    "name": "The Example Haunting (2026)",
    "category": "cinema_look",
    "version": "1.0.0",
    "sort_order": 101
  },
  "description": "An original editorial interpretation using cool cyan shadows, restrained skin chroma and warm practical highlights. Not a measured scene grade or source LUT.",
  "tags": [
    "cinema-look",
    "horror",
    "cool-shadows",
    "warm-practicals"
  ],
  "coordinate_system": "LCS_PROFILE_RELATIVE_HUE@1.0.0",
  "compatibility": {
    "required_capabilities": [
      "lcs3d"
    ],
    "vae_fingerprint_bound": false,
    "model_specific_values_embedded": false
  },
  "response": {
    "tone_response": {
      "interpolation": "pchip",
      "points": [
        [0.0, 0.0],
        [0.18, 0.14],
        [0.50, 0.48],
        [0.82, 0.87],
        [1.0, 1.0]
      ]
    },
    "chroma_response": {
      "interpolation": "pchip",
      "points": [
        [0.0, 0.88],
        [0.25, 0.94],
        [0.50, 1.02],
        [0.75, 1.08],
        [1.0, 0.96]
      ]
    },
    "global_temperature": -0.06,
    "global_tint": 0.02
  },
  "evidence": {
    "class": "interpreted",
    "method": "Original editorial interpretation from documented visual references; curves are authored for creative use and were not measured from source frames.",
    "confidence": "Creative interpretation; not a frame-exact reconstruction.",
    "sources": [
      "Replace with lawful reference notes, publications or other source descriptions used during authorship."
    ],
    "validation": {
      "status": "not_host_validated",
      "scope": "Descriptor schema and catalog checks only; ComfyUI photographic review is pending."
    }
  },
  "metadata": {
    "atlas": "Top Horror Movies",
    "release_year": 2026,
    "group": "Contemporary psychological horror",
    "palette_family": "cool_cyan_warm_amber",
    "tonal_family": "restrained_toe_defined_shoulder",
    "max_strength": 2.0
  },
  "links": {
    "optical_descriptors": []
  }
}
```

The matching `catalog.json` record can look like this:

```json
{
  "label": "101 · The Example Haunting (2026)",
  "id": "cinema.example.the_example_haunting_2026",
  "file": "the_example_haunting_2026.json",
  "name": "The Example Haunting (2026)",
  "year": 2026,
  "group": "Contemporary psychological horror",
  "palette_family": "cool_cyan_warm_amber",
  "tonal_family": "restrained_toe_defined_shoulder",
  "description": "Cool cyan shadows, restrained skin chroma and warm practical highlights."
}
```

The catalog's `id` must exactly equal `identity.id` in the preset. The `file` value must exactly match the JSON filename inside `presets/`. `label` must be unique within that collection because it is the visible ComfyUI selector value. `sort_order` inside the descriptor is an independent numeric ordering hint; it does not replace the catalog's visible label.

To validate a descriptor in the source repository, use the package parser:

```python
import json
from pathlib import Path

from emulsion.descriptors import parse_lcs_descriptor

payload = json.loads(
    Path("atlases/top_horror_movies/presets/the_example_haunting_2026.json")
    .read_text(encoding="utf-8")
)
descriptor = parse_lcs_descriptor(payload)
descriptor.validate()
print(descriptor.summary())
```

The public GitHub archive contains the production runtime and Atlas data. Automated regression suites, diagnostic fixtures and authoring tools are retained in the separate maintainer workspace rather than shipped in this public distribution.

### Descriptor fields: what each one controls

| Field | Required? | Meaning |
|---|---|---|
| `schema` | Yes | Must be `LCS_DESC@1.1.0` for the current descriptor contract |
| `identity.id` | Yes | Stable machine ID; lowercase identifier, 2–128 characters, matching the documented pattern |
| `identity.name` | Yes | Human-readable movie/look name |
| `identity.category` | Yes | Use `cinema_look` for a movie interpretation; other categories include `film_emulsion`, `photography_look`, `lighting_look` and `creative_color` |
| `identity.version` | Yes | Descriptor semantic version, initially `1.0.0`; increment when the response itself changes materially |
| `identity.sort_order` | Yes | Non-negative integer useful for canonical ordering |
| `description` / `tags` | Yes | Editorial summary and searchable terms |
| `coordinate_system` | Yes | Must be `LCS_PROFILE_RELATIVE_HUE@1.0.0` |
| `compatibility.required_capabilities` | Yes | Must contain `lcs3d`; add `valid_six_anchor_hue_ring` when using `hue_response` |
| `compatibility.vae_fingerprint_bound` | Yes | Must be `false`; the descriptor is not tied to one VAE |
| `compatibility.model_specific_values_embedded` | Yes | Must be `false`; do not store model/sampler-specific latent constants |
| `response.tone_response` | Yes | Normalized lightness mapping, 3–64 points, x/y in `[0,1]`, including both endpoints |
| `response.chroma_response` | Yes | Normalized lightness-to-chroma-gain curve, 3–64 points, x in `[0,1]`, gain in `[0,2]` |
| `response.global_temperature` | Yes | Global cool/warm bias in `[-1,1]` |
| `response.global_tint` | Yes for `@1.1.0` | Global green/magenta bias in `[-1,1]` |
| `response.hue_response` | Optional | Six-anchor-by-lightness localized tone, hue, chroma, temperature and tint behavior |
| `evidence` | Yes | Evidence class, method, sources and validation status |
| `metadata` | Yes | Atlas/year/group/palette/tonal-family metadata and optional `max_strength` |
| `links.optical_descriptors` | Yes | Array of descriptor IDs; keep empty when no optical descriptor is linked |

`metadata.max_strength` can define a look-specific ceiling. The descriptor parser accepts finite values greater than zero and up to four, but the shared Emulsion runtime has a global Film Strength ceiling of `2×`; for a new movie entry, use `2.0` unless there is a deliberate editorial reason to impose a lower ceiling. A descriptor cannot raise the global maximum.

### Optional advanced six-anchor hue response

A movie look may need more than one global temperature/tint bias. The optional `hue_response` grid allows the descriptor to vary tone offset, hue shift, chroma gain, temperature bias and tint bias independently for six semantic hue anchors across lightness.

The row order is fixed and must remain:

`red → yellow → green → cyan → blue → magenta`

The `lightness_anchors` array contains 3–16 increasing normalized values in `[0,1]`. Each response matrix contains six rows and one value per lightness anchor. The current value ranges are:

| Matrix | Allowed values |
|---|---:|
| `tone_offset` | `−0.10…+0.10` |
| `hue_shift` | `−0.08…+0.08` |
| `chroma_gain` | `0.50…1.50` |
| `temperature_bias` | `−0.10…+0.10` |
| `tint_bias` | `−0.10…+0.10` |

The hue grid also carries `neutral_protection`, `skin_protection` and `channel_interaction` settings. Neutral protection fades hue-dependent operations as chroma approaches the achromatic axis. Skin protection can reduce the response around an authored hue center; it is an artistic guard, not a semantic skin detector. Channel interaction is optional and should remain disabled unless the authored response intentionally needs cross-channel coupling. When `hue_response` is present, add `valid_six_anchor_hue_ring` to `compatibility.required_capabilities`.

### Create a completely new collection

A new movie entry in an existing collection is data-only. A **new collection node** requires a small amount of Python registration in addition to the data:

1. Create `atlases/<new_collection>/` with `__init__.py`, `node.py`, `catalog.json`, and a `presets/` directory. Add a local `schemas/` directory only if the collection needs supplementary schemas or tools; the shared descriptor contract remains `LCS_DESC@1.1.0`.
2. In `node.py`, subclass `AtlasCollectionNode`, set `COLLECTION_DIR`, `DISPLAY_NAME` and `EXPECTED_COUNT`, and declare `RETURN_TYPES = ("LCS_DESC",)`, `RETURN_NAMES = ("Film Atlas",)`, `FUNCTION = "emit"` and `CATEGORY = "Zuanfilm/Emulsion/Atlases"`.
3. Export the new node's `NODE_CLASS_MAPPINGS` and `NODE_DISPLAY_NAME_MAPPINGS` from its package `__init__.py`.
4. Import and merge those mappings in `atlases/__init__.py`. The public root package then receives the new node through its existing Atlas registry merge.
5. Add catalog and descriptor contract tests, collection documentation, an index/CSV if the collection publishes one, and a small ComfyUI host check.
6. Update the public node count and README's collection summary only after the new node and descriptor tests pass.

The base loader verifies the catalog's expected length, ID syntax, non-empty and unique selector labels, unique safe `.json` basenames, the descriptor schema, and exact catalog/preset ID agreement. Keep all collection data VAE/model agnostic. If you only add one entry to an existing collection, do **not** add a new node class or edit `atlases/__init__.py`; update the existing collection's `EXPECTED_COUNT` instead.

### External and personal movie Atlases

An independent Atlas does not need to import Emulsion's internal Python classes. It can be a separate ComfyUI custom node that returns a JSON-compatible mapping through `RETURN_TYPES = ("LCS_DESC",)`. The descriptor must satisfy the public schema and parser contract. Connect its output to Zuanfilm Emulsion's optional **Films Atlas** socket and choose **Films Atlas** mode. The same applies to a personal collection kept outside the public repository.

For more examples of the built-in collection layout, catalog metadata, editorial language and descriptor curation conventions, see [Creating a new movie Atlas entry](#creating-a-new-movie-atlas-entry) and [Built-in Atlas collections](docs/atlases.md).

## Nodes and workflow

The public ComfyUI installation is an **image-only grading system** built around one primary node and six supporting source/selection nodes:

| Public node | Purpose | Main output |
|---|---|---|
| **Zuanfilm Emulsion** | Applies calibrated Anti-AI source correction, film/Atlas color response, Soft Focus and Texture during image sampling | Modified `MODEL`, `report` STRING |
| **Top Color Movie Films** | Selects one of 100 curated movie-color interpretations | `Film Atlas` (`LCS_DESC`) |
| **90s Movie Films** | Selects one of 100 1990s movie interpretations | `Film Atlas` (`LCS_DESC`) |
| **Top Horror Movies** | Selects one of 100 horror-cinema interpretations | `Film Atlas` (`LCS_DESC`) |
| **Top Action Movies** | Selects one of 100 action-cinema interpretations | `Film Atlas` (`LCS_DESC`) |
| **Sci-Fi Movies** | Selects one of 150 science-fiction interpretations | `Film Atlas` (`LCS_DESC`) |
| **Zuanfilm Atlas Switch** | Selects one connected Atlas source and one look, passing the descriptor through unchanged | `Film Atlas` (`LCS_DESC`) plus a provenance report |

The five collection nodes and Atlas Switch appear under **`Zuanfilm/Emulsion/Atlases`**. The grading node appears under **`Zuanfilm/Emulsion/Grade`**. The public registry contains seven node classes in total. VAE color calibration and shared detail calibration are internal services called by the unified grading node; their implementation modules are not separately registered as public ComfyUI nodes.

The public grading path accepts **still-image ComfyUI workflows**. A model latent adapter may return a still image as BCHW or as a 5D tensor with exactly one temporal frame (BCTHW; uniquely identifiable 5D wrappers with the singleton time axis in another position are also normalized). Emulsion canonicalizes the tensor for spatial grading and restores the adapter’s original rank and axis order before `process_in`. **Multi-frame latent and decoded sequences are rejected.** No temporal denoising, frame-to-frame stabilization, audio handling or video modulation is performed by this public image package.

```mermaid
flowchart LR
    MODEL["ComfyUI MODEL"] --> GRADE["Zuanfilm Emulsion"]
    VAE["Same workflow VAE"] --> GRADE
    VAE --> CAL["Internal VAE calibration"]
    COLOR["Film Emulsion selector"] --> GRADE
    A1["Movie Atlas source"] --> SW["Atlas Switch"]
    A2["Another Atlas source"] --> SW
    SW -->|LCS_DESC| GRADE
    CAL --> PROFILE["Fingerprint-bound LCS_PROFILE"]
    PROFILE --> GRADE
    GRADE -->|Modified MODEL| SAMPLER["ComfyUI sampler"]
    GRADE -->|report STRING| REPORT["Configuration snapshot"]
    SAMPLER --> FINAL["Image output"]
    classDef inputs fill:#302b43,stroke:#9d8dc6,color:#fff;
    classDef core fill:#173d4d,stroke:#6bb5cf,color:#fff;
    classDef data fill:#224634,stroke:#7ebc91,color:#fff;
    classDef output fill:#4a3923,stroke:#d7ad61,color:#fff;
    class MODEL,VAE,COLOR,A1,A2 inputs;
    class GRADE,SW core;
    class CAL,PROFILE data;
    class SAMPLER,REPORT,FINAL output;
```

The `MODEL` and `VAE` connections must belong to the same generation workflow. For the highest-confidence calibration record, use the exact VAE object that the workflow uses for its final image decode. Built-in and external Atlas nodes emit the portable `LCS_DESC` mapping; connect the selected source to the main node's optional **Films Atlas** socket and set **Mode** to **Films Atlas**. The Atlas Switch output is still one descriptor, not a second grading engine.

Calibration-stage terminal banners and compact repeated-load summaries use the branded title **`[ZuanFilm eMuLSioN]`**. The existing `LCS_DIGITAL_RAIN=0` environment variable remains the opt-out for the decorative glyph presentation; `NO_COLOR` disables ANSI color while retaining readable diagnostic text.

### Internal VAE calibration service

Zuanfilm Emulsion invokes the VAE-calibration service internally using its required `VAE` input. There is no separate VAE Calibration node in the ComfyUI node picker; the service implementation remains private to the unified node.

**Internal service input:** `VAE`  
**Internal service output:** one `LCS_PROFILE`

The node encodes deterministic solid-color stimuli through the connected VAE, pools latent windows for the canonical 2×2 color profile and the compensation patch dimensions, and computes a three-component PCA subspace for each feature width. It returns one composite `LCS_PROFILE`: the canonical film basis remains the primary component, while the independently calibrated 1×1, 2×2, 3×3 and 4×4 compensation bases are bundled internally. The default **`antiAI_space`** is **1×1 / stride 1**; the other geometries remain selectable. The profile stores the VAE fingerprint, patch dimensions, bases and means, anchors, explained-variance diagnostics, chroma reference radii and held-out solid-color reconstruction diagnostics.

The held-out diagnostic measures projection reconstruction on a second set of solid-color latent vectors. It is not a natural-image test, a CIE color-difference metric or proof of structure preservation. Calibration is VAE-specific. Recalibrate after changing the VAE. In the standard workflow, Zuanfilm Emulsion manages this profile internally. The former standalone VAE Calibration node is no longer registered.

### Internal Soft Focus / Texture calibration service

The standard Zuanfilm Emulsion node invokes its internal shared detail-calibration service when either Soft Focus or Texture is nonzero. When both are zero, calibration is deferred. There is no standalone detail calibration node in the ComfyUI node picker.

**Internal service inputs:** `VAE`, `LCS_PROFILE`  
**Internal service output:** `LCS_SHARPNESS_PROFILE`

Encodes grayscale sinusoidal gratings over multiple frequencies, orientations and phases. It removes the calibrated color-subspace component and DC component, estimates a frequency-response direction, then re-orthogonalizes that direction against the color basis and DC axis. The profile is bound to the exact VAE fingerprint and canonical color-profile geometry and is cached separately.

This is latent-space frequency modulation, not decoded-image sharpening, Gaussian blur or a conventional edge detector. Nonzero Soft Focus values preserve the established calibrated soft-focus branch and use a VAE-measured tone-response surface to compensate locally across deep shadows, midtones and highlights. The tonal coordinate is discovered independently for each VAE by encoding flat black and white endpoints and projecting full latent patch-feature vectors onto their measured neutral axis; it is not forced through the three-dimensional color PCA basis. Decoder-measured corrections are bounded by explicit lightness, texture, shadow and highlight safety checks and interpolated over overlapping patches. VAEs without a usable decoder receive a clearly labeled, tightly bounded geometry estimate, never presented as decoder-verified. It does not restore detail removed by Soft. Zero is an exact bypass. Nonzero Texture values derive separate VAE-specific bases for microtexture, fine detail and medium structure, extract those bands from existing latent feature maps, and apply a shared deterministic domain-warped multi-octave fBm field split into three correlated modulation scales. The organic 2D/3D fields are multiplicative gain masks, not additive grain; flat content is not given new texture. Because the detail bases are constrained before enhancement, supported latent channel counts preserve color orthogonality and DC without discarding the Texture response after overlap-add. Narrow channel spaces use the calibrated overlapping-patch fallback. These are latent-space constraints, not guarantees against nonlinear decoder-induced changes. The internal calibration service has no independently registered UI node or enable switch: **Soft Focus** and **Texture** on Zuanfilm Emulsion are authoritative. The main node automatically requests the matching profile when either value is nonzero and defers that work while both controls are centered. See [the Soft Focus and Texture technical specification](docs/texture.md) for calibration stimuli, tonal response curves, spatial scales, modulation equations and validation requirements.

### Built-in Films Atlas nodes

Built-in Atlas collection nodes display a collection-specific cinematic header and label their output socket **Film Atlas** for clarity. The underlying ComfyUI type remains `LCS_DESC`; connect **Film Atlas** to the main node's optional **Films Atlas** input. The header is a non-serialized DOM widget and never changes descriptor payloads or saved workflow data.

### LCS_DESC and external Atlas integration

The former Zuanfilm Descriptor Loader convenience node is not registered. Bundled film emulsions are selected directly through the Film Emulsion control. Built-in collection nodes such as **Top Color Movie Films**, **90s Movie Films**, **Top Horror Movies**, **Top Action Movies**, and **Sci-Fi Movies** live under `atlases/`, display a compact white/silver cinematic header without a visible creator-handle line, use a 13.2 px Orbitron wordmark, and expose a **Film Atlas** output (wire type `LCS_DESC`) for the optional **`Films Atlas`** socket. All five Atlas film selectors use the inverted white-row/dark-text treatment; the Atlas Switch **Selected Atlas** selector uses the same treatment. Additional genre- or era-specific collections can be added as independent data collections and node classes without changing the grading engine. External Atlas implementations remain supported and do not need to import Zuanfilm Emulsion's internal Python dataclasses.

### Zuanfilm Emulsion

**Required inputs:** `MODEL`, `VAE`  
**Optional inputs:** `Films Atlas`  
**Outputs:** modified `MODEL`, `STRING` (`report`)

Zuanfilm Emulsion installs one post-CFG sampler hook and selects one of two grading paths: Film Emulsions or Films Atlas. It internally loads or generates the composite `LCS_PROFILE`, then applies Soft Focus followed by Texture through the same sampling window after the color operation. If both are active, Texture receives the latent already modified by Soft Focus. A single `cache_mode` controls both calibration services: `use_cache` loads valid fingerprint-matched profiles and creates missing/invalid profiles; `recalibrate` rebuilds the VAE profile and, when either Soft Focus or Texture is nonzero, its dependent shared detail profile. Sample count, calibration image size and batch size remain internal defaults rather than visible controls.

The visible controls use normalized scales: directional grading controls run from `−100` through neutral `0` to `+100`, while Film Strength and Anti-AI run from `0` to `100`. The node resolves those UI values into parameter-specific internal units. Soft Focus and Texture at `0` are independent exact transform bypasses; when either is nonzero, the node loads or generates the shared matching detail profile. Soft Focus is mapped to internal strength `0.0–10.0`; Texture is mapped to `0.0–5.0`. Both can be active together, in Soft Focus → Texture order. The `report` output records the cache policy and calibration status, as well as normalized UI values and resolved internal settings, in its JSON configuration-time snapshot. It does not modify the model or rendering path.

The `EMULSION` wordmark requests Orbitron at runtime and uses system-font fallbacks. Its typography uses a fixed 28 px display size and generous `0.22em` letter spacing. The title keeps its natural glyph width and is never horizontally scaled or squeezed to fit the technical descriptor; browser font fallback and the eventual Orbitron font load use the same explicit size and tracking. The **Reset Controls** button directly below the header inherits ComfyUI's widget typography and uses a neutral, slider-like surface. A non-serialized **Language** selector sits beside it. The button restores the neutral baseline shown in the node's defaults: Film Emulsions mode, Neutral emulsion, Film Strength `50` (nominal `1×`), neutral manual grading controls, sampling steps `5–6`, Anti-AI `100` with `1×1 / stride 1`, `use_cache`, and Soft Focus / Texture `0`. It also neutralizes hidden legacy compatibility widgets. Reset does not disconnect or alter the MODEL, VAE or Films Atlas connections. The button is a non-serialized frontend control and does not add a node or socket to saved workflows.

#### Complete control reference

| Control | UI default | UI range | Internal mapping |
|---|---:|---:|---|
| Mode | `Film Emulsions` | `Film Emulsions` / `Films Atlas` | Selects one look source; the two modes are alternatives, not a blend |
| `film_emulsion` | `Neutral` | `Neutral + 60` selectable looks | Selects a built-in film/process response; used only in Film Emulsions mode |
| Film Strength | `50` | `0–100` | Linear `0.0–2.0×`; `50 = 1×`; a descriptor/preset may impose a lower ceiling |
| Contrast | `0` | `−100…+100` | Gain `0.50…1.50`; `0 = 1.00` |
| Exposure | `0` | `−100…+100` | Normalized LCS lightness offset `−0.30…+0.30` |
| Temperature | `0` | `−100…+100` | Calibrated warm/cool LCS chroma offset `−0.25…+0.25` |
| Tint | `0` | `−100…+100` | Calibrated green/magenta LCS chroma offset `−0.25…+0.25` |
| Saturation | `0` | `−100…+100` | Chroma gain `0.50…1.50`; `0 = 1.00` |
| Soft Focus | `0` | `0–100` | Negative calibrated latent displacement, internal magnitude `0…10` |
| Texture | `0` | `0–100` | Positive calibrated detail response, internal magnitude `0…5` |
| Anti-AI | `100` | `0–100` | Source-correction blend `0…1`; `0` is an exact bypass |
| `antiAI_space` | `1×1 / stride 1` | Seven geometries | Selects the patch size and stride used only by Anti-AI |
| Cache Mode | `use_cache` | `use_cache` / `recalibrate` | Shared calibration/cache policy |
| Start Step | `5` | `0–1000` | First inclusive zero-based sampler step |
| End Step | `6` | `0–1000` | Last inclusive zero-based sampler step |

When **Films Atlas** mode is active, the `film_emulsion` selector remains visible but disabled in a muted grey palette. Its current selection is retained; switching back to **Film Emulsions** re-enables it. This makes the mutually exclusive source choice explicit without hiding a control or changing saved workflow values.


When **Films Atlas** mode is active, the `film_emulsion` selector remains visible but is disabled in a muted grey palette. Its current selection is retained; switching back to **Film Emulsions** re-enables the selector. This makes the mutually exclusive source choice explicit without hiding a control or changing saved workflow values.

**Important:** the UI scales are intentionally consistent, but the internal units are operation-specific. A value of `+50` in Contrast is not the same physical operation as `+50` in Exposure, Temperature or Tint. The sliders share a familiar user interface; they do not force unrelated algorithms into one unit.

### Mode and look selection

**Mode — Film Emulsions or Films Atlas.** Choose where the look comes from. Film Emulsions evaluates the selected built-in film/process response. Films Atlas evaluates the `LCS_DESC` mapping connected to the optional Films Atlas socket. These modes are mutually exclusive; Emulsion does not blend a built-in emulsion and a descriptor at the same time.

**Film Emulsion — Neutral + 60 looks.** The selector contains 60 creative profiles: 59 named photographic film-emulsion interpretations and one historical color-process look. Neutral is a separate identity utility placed first in the selector; it is not counted as a film-emulsion descriptor. The selected name does not choose a VAE, checkpoint, color profile or sampler adapter. It chooses the response that is evaluated in the color basis measured for the VAE connected to the node. The full list and the intended character of each entry are documented in the [Film Emulsion Library](docs/film-emulsion-library.md).

When Films Atlas mode is active, the Film Emulsion selector stays visible but is disabled. Its current selection is retained in the workflow and becomes editable again when the mode changes back to Film Emulsions. This avoids silently deleting the user's previous selection.

### Film Strength

Film Strength is the global amount of the selected photographic response. The mapping is continuous and identical in Film Emulsions and Films Atlas modes:

\[
s_\mathrm{requested}=2.0\cdot\frac{u}{100}
\]

where \(u\) is the UI value from 0 to 100. The reference points are:

| UI | Requested response |
|---:|---:|
| `0` | `0×` — film/descriptor response bypass |
| `25` | `0.5×` |
| `50` | `1.0×` — default |
| `75` | `1.5×` |
| `100` | `2.0×` — global maximum |

A profile may declare `metadata.max_strength` below 2.0. The effective request is bounded by the shared global maximum and the selected profile's ceiling:

\[
s_\mathrm{effective}=\min(s_\mathrm{requested},\,2.0,\,s_\mathrm{profile\ ceiling})
\]

A lower profile ceiling does not mean the slider itself has stopped working: Anti-AI, Soft Focus and Texture remain separate stages. Film Strength at zero bypasses the selected emulsion/Atlas response and the film-specific manual refinements inside that transform. It does **not** automatically disable Anti-AI, Soft Focus or Texture.

### Contrast

Contrast changes the spread of the calibrated LCS lightness coordinate around its per-image reference level after the selected stock's tone-response mapping. It is not RGB contrast applied to a decoded bitmap and it does not multiply every latent channel independently.

For UI value \(u\), the resolved gain is:

\[
g_\mathrm{contrast}=1+0.005u
\]

Thus `−100` resolves to `0.50×`, `0` to `1.00×`, and `+100` to `1.50×`. Negative values compress differences toward the image's lightness reference; positive values expand them. The effect compounds with the selected emulsion's own tone curve and with Exposure, so compare matched outputs when pushing either control toward its extremes.

### Exposure

Exposure moves the calibrated LCS lightness coordinate without directly changing the chroma direction. Its normalized offset is:

\[
E=0.30\cdot\frac{u}{100}
\]

A negative value moves toward darker tones; a positive value moves toward lighter tones. From UI `−60` through `+60`, the requested offset is applied directly. Beyond that interval, Emulsion progressively activates a soft shadow toe on the negative side or a highlight shoulder on the positive side. These end protections are intended to keep the deepest shadows and brightest highlights from moving as aggressively as the middle tones.

Exposure is separate from Anti-AI. Anti-AI is a fixed source-normalization stage; Exposure is a creative control. The hidden `brightness` input is retained as a saved-workflow/API compatibility alias. New workflows should use Exposure.

### Temperature

Temperature moves the chromatic coordinate along the VAE-measured warm/cool direction while keeping the lightness coordinate separate. Its internal range is `−0.25…+0.25`:

\[
T=0.25\cdot\frac{u}{100}
\]

Negative values move toward cooler blue/cyan; positive values move toward warmer red/yellow. The direction is measured relative to the connected VAE's calibrated anchors. It is therefore not identical to a Kelvin white-balance shift on decoded RGB pixels.

### Tint

Tint moves the chromatic coordinate along the calibrated green/magenta direction:

\[
I=0.25\cdot\frac{u}{100}
\]

Negative values move toward green; positive values move toward magenta. The Tint direction is orthogonalized against the Temperature direction to reduce cross-coupling. This separation helps the two controls remain independently understandable even though both operate inside the same measured chromatic subspace.

### Saturation

Saturation changes chroma magnitude around the calibrated neutral axis after the selected emulsion's tone-dependent chroma response. The resolved gain is:

\[
g_\mathrm{saturation}=1+0.005u
\]

`−100` gives `0.50×`, `0` gives `1.00×`, and `+100` gives `1.50×`. The selected stock or Atlas descriptor can change chroma differently in shadows, midtones and highlights; the global Saturation slider is applied as a separate refinement and is blended by Film Strength. Saturation changes chroma magnitude, not hue direction. Use Temperature, Tint or a descriptor's optional six-anchor hue response when the intended change is directional.

### Anti-AI

Anti-AI is a restrained source-normalization correction in the VAE-calibrated three-dimensional LCS color coordinates. It is not an image-source classifier, face detector, skin detector or automatic claim that every generated image contains the same color bias. It moderates a recurring combination of dense lower tones, pronounced global contrast and elevated chroma before the selected film response is applied.

The UI maps linearly to an internal blend \(a=u/100\). At `0`, the node takes an exact bypass and does not extract compensation patches or project through the compensation basis. At `100`, it applies the full current correction; intermediate values blend the correction delta with the source coordinates.

At full strength, the current source-normalization response uses these fixed internal values:

| Internal term | Value | Interpretation |
|---|---:|---|
| Lightness retention | `0.97` | Retains 97% of variation around the per-image mean |
| Lightness offset | `0.00` | Does not apply a fixed global darkening offset |
| Midtone pull | `0.055` | Restrained movement toward the midtone center |
| Midtone center | `0.50` | Normalized LCS lightness reference |
| Midtone Gaussian sigma | `0.30` | Width of the midtone weighting envelope |
| Chroma retention | `0.90` | Retains 90% of the chroma vector at full correction |

The correction is evaluated in the calibrated color coordinates. It preserves the orthogonal latent residual rather than reconstructing an entire patch from the three color components. Its math and rationale are given in [Anti-AI response and rationale](#anti-ai-response-and-rationale).

### `antiAI_space`

`antiAI_space` selects the spatial support used **only** by Anti-AI. Patch size \(P\) determines the number of latent values in one flattened patch feature:

\[
D=C\cdot P^2
\]

where \(C\) is the connected VAE's latent channel count. Stride determines the distance between adjacent patch windows. A stride smaller than patch size means overlapping windows; Emulsion overlap-adds only their correction deltas and normalizes each location by its actual coverage. The full latent patches and orthogonal residuals are not averaged together.

| UI choice | Patch size | Stride | Spatial behavior |
|---|---:|---:|---|
| `1×1 / stride 1` | 1 | 1 | One native latent cell per window; default |
| `Legacy 2×2 / stride 2` | 2 | 2 | Non-overlapping legacy geometry |
| `2×2 / stride 1` | 2 | 1 | Dense overlap |
| `3×3 / stride 3` | 3 | 3 | Non-overlapping larger context |
| `3×3 / stride 2` | 3 | 2 | Moderate overlap |
| `3×3 / stride 1` | 3 | 1 | Dense overlap and larger context |
| `4×4 / stride 2` | 4 | 2 | Larger context with overlap |

All four patch sizes (1–4) have independent VAE-calibrated compensation subprofiles. The canonical film transform remains 2×2 regardless of this control. `antiAI_space` does not change the Soft Focus/Texture detail profile.

### Soft Focus

Soft Focus is a calibrated latent displacement, not a blur filter applied after decoding. The UI maps to a positive magnitude from 0 to 10; the runtime uses that magnitude along the **negative** calibrated detail direction. The control therefore reads naturally as a non-negative intensity even though the internal response retains its original negative-displacement convention:

\[
s_\mathrm{soft}=10\cdot\frac{u}{100}
\]

At `0`, Soft Focus is an exact bypass. At `100`, its nominal internal displacement magnitude is 10. The operation modifies the denoised prediction in the latent domain. It is not a Gaussian blur, optical blur kernel, decoded-RGB post-process or grain generator. It can run together with Texture; Soft Focus executes first.

A nonzero Soft Focus value requests the shared `LCS_SHARPNESS_PROFILE@13.0.0`. When a usable decoder is available, the detail profile also carries a `LCS_TONAL_COMPENSATION@1.3.0` response surface. That surface attempts to retain decoded mean lightness locally without undoing Soft Focus's spatial/detail response. The node does not assume one correction works at every tone or strength.

#### How the tonal compensation is measured

The response is indexed by 16 normalized source-tone positions and four absolute internal Soft Focus strengths:

| Tone coordinate | Region |
|---:|---|
| `0.002`, `0.005`, `0.010`, `0.020`, `0.035`, `0.050`, `0.075`, `0.100`, `0.150`, `0.220` | Deep shadows through lower midtones |
| `0.350`, `0.500` | Midtones |
| `0.700`, `0.850`, `0.950`, `0.990` | Upper midtones and highlights |

| Measured Soft Focus strength | Purpose |
|---:|---|
| `1.0` | Added low-strength anchor around common practical settings |
| `2.5` | Lower/mid response anchor |
| `5.0` | Mid/high response anchor |
| `10.0` | Maximum standard UI response anchor |

The new `1.0` anchor is particularly important when the user operates near internal strength 1.1: lookup interpolates from a directly measured low-strength row rather than scaling only from the former 2.5 minimum. This does not mean every tone at 1.1 is guaranteed to be safe; the per-tone safety mask still decides where a correction is permitted.

For each measured tone/strength candidate, the calibrator decodes the baseline, the softened result and candidate corrected outputs. It evaluates decoded mean-lightness retention, the 2nd and 98th percentile tails, clipping and decoded detail-standard-deviation ratio. A candidate is marked **safe** only when it meets all region-specific tail/detail/clipping checks and retains at least **90%** of the Soft Focus-induced mean-lightness loss. The stronger **97%** value is the target, not an assumed result. `target_met` is only true when a candidate is both safe and reaches that 97% target.

The correction coefficient is measured as a fraction of the calibrated black-to-white LCS anchor span. Decoder-verified coefficients are bounded to `±0.05`. The tonal lookup is independent of the three-component PCA color projection: source tones are mapped through an independently measured neutral black/white axis in the full latent patch-feature space, and the final correction is applied uniformly per source image along the neutral axis. This avoids creating spatially different compensation amounts that might reverse local changes made by diffusion.

The current candidate-safety measurements also include explicit region checks:

| Region | Detail/tail check | Clipping check |
|---|---|---|
| Shadows (`tone ≤ 0.22`) | Decoded detail standard-deviation ratio `0.75…1.25`; 2nd-percentile error no greater than `max(0.0005, 12% of source p02)` | Low clipping may not increase by more than `0.01` |
| Midtones (`0.22 < tone < 0.70`) | Detail standard-deviation ratio `0.75…1.25`; both p02 and p98 errors no greater than `0.008` | No additional clipping gate is required for this region |
| Highlights (`tone ≥ 0.70`) | Detail standard-deviation ratio `0.75…1.25`; 98th-percentile error no greater than `max(0.004, 10% of the source's remaining headroom)` | High clipping may not increase by more than `0.002` |

A candidate that fails any applicable region test is unsafe even if its average lightness error looks small. The 90% retention floor is applied in addition to these detail/tail/clipping checks.

```mermaid
flowchart LR
    IN["Denoised latent prediction"] --> SOFT["Apply calibrated Soft Focus displacement"]
    SOFT --> DEC["Decode calibration probes<br/>at measured strengths"]
    DEC --> MEASURE["Measure lightness retention<br/>p02 / p98 · clipping · detail"]
    MEASURE --> MASK{"Cell passes every<br/>safety condition?"}
    MASK -->|"Yes"| SAFE["Store measured coefficient<br/>and safe-mask cell"]
    MASK -->|"No"| ZERO["Store unsafe cell<br/>runtime correction = 0"]
    SAFE --> LOOKUP["Runtime lookup<br/>tone × strength"]
    ZERO --> LOOKUP
    LOOKUP --> SUPPORT["Interpolate only inside<br/>safe measured support"]
    SUPPORT --> APPLY["Apply bounded neutral-axis<br/>correction uniformly per image"]
    APPLY --> OUT["Continue sampler trajectory"]
    classDef signal fill:#25364b,stroke:#83a9d2,color:#fff,stroke-width:1px;
    classDef measure fill:#3e3150,stroke:#b59bd0,color:#fff,stroke-width:1px;
    classDef pass fill:#244936,stroke:#87cba2,color:#fff,stroke-width:1px;
    classDef stop fill:#4b2d32,stroke:#d98e96,color:#fff,stroke-width:1px;
    classDef output fill:#514126,stroke:#e0c27b,color:#fff,stroke-width:1px;
    class IN,SOFT signal;
    class DEC,MEASURE measure;
    class SAFE,SUPPORT pass;
    class ZERO,MASK stop;
    class LOOKUP,APPLY,OUT output;
```

#### Safety-gated runtime lookup

At runtime, `safe_measured_support_envelope_v1` uses the stored safety mask in both tone and strength dimensions:

- At an exactly measured unsafe tone/strength cell, the correction is zero.
- Between two safe tone knots, the coefficient is interpolated.
- If an interval touches one safe and one unsafe tone knot, the correction tapers toward zero at the unsafe boundary.
- If both tone endpoints are unsafe, the interval receives no correction.
- Outside the measured tone range, the lookup does not extrapolate.
- Between two strength rows, interpolation is used only where both rows support that tone. If only one strength row is safe, the correction fades to zero at the interval midpoint; if neither is safe, it remains zero.
- Below the lowest measured strength, the first row is scaled down linearly toward zero.
- The final coefficient is clamped to the same `±0.05` maximum.

This is a support envelope, not a smoothed surface that bridges failed tests. It deliberately prefers no correction over an unmeasured one.

#### Tonal-compensation status

| Status | Meaning |
|---|---|
| `decoder_verified` | Decoder-backed target coverage reaches at least 95% of the tone/strength grid |
| `bounded_partial` | Calibration completed, but target coverage is below 95%; only measured safe cells can contribute, and unsupported cells remain zero |
| `estimated_geometry_fallback` | A usable decoder measurement was unavailable; only a tightly bounded geometric estimate (maximum `±0.005`) may be used, never presented as decoder-verified |
| `unavailable` | No usable response surface or fallback is available; no tonal correction is applied |

A `bounded_partial` result is not a runtime failure. It is a deliberately limited response: the safe measured regions can operate while the unvalidated parts of the grid remain inactive. The `0.90` minimum is the safety floor; `0.97` is the target. Neither the report nor the UI should imply the target was met when the calibration says otherwise.

The runtime emits a compact record such as:

```text
[Zuanfilm.Emulsion][runtime][tonal_compensation] LOOKUP
adapter=Ideogram46
policy=safe_measured_support_envelope_v1
strength=...
supported_patches=...
nonzero_request_patches=...
source_coefficients=...
mean_abs=...
max_abs=...
```

This helps a maintainer confirm that the expected model adapter reached the lookup and determine how much of the current image's patch grid was supported. It does not certify photographic quality by itself.

A narrowly scoped Qwen Image 2.1 negative Soft Focus gain experiment exists for the exact recorded VAE fingerprint, the `QwenImage21` adapter and an authorized response record. It is not a generic multiplier for other models or VAEs. Its larger requested displacement still uses the measured surface clamped to the maximum calibrated strength knot; it is an experimental host-visual-validation path, not a full higher-strength calibration claim.

### Texture

Texture is a positive latent-detail response that enhances detail already present in the latent. It is not additive noise, synthetic film grain, a decoded-RGB sharpener or a promise to recreate missing information. The UI maps to an internal strength between 0 and 5:

\[
s_\mathrm{texture}=5\cdot\frac{u}{100}
\]

At `0`, Texture is an exact bypass. At nonzero values it uses three VAE-calibrated detail directions and corresponding spatial-frequency bands:

| Band | Calibration frequencies | Base gain share |
|---|---|---:|
| Microtexture | `8`, `10`, `12` | `0.30` |
| Fine detail | `4`, `5`, `6` | `0.50` |
| Medium structure | `1`, `2`, `3` | `0.20` |

The total base gain follows:

\[
G=2.60\left(\frac{s_\mathrm{texture}}{5}\right)^{1.10}
\]

The response is then distributed across the three band weights. The implementation separates each band using spatially calibrated detail bases and band-limited operators. It also modulates the existing bands with three coherent, deterministic, fingerprint-seeded spatial gain fields. The modulation is based on a domain-warped multi-octave fBm field; it is multiplicative, bounded and zero-mean around the source detail. It does not add a new random noise layer.

The three modulation amplitudes vary with Texture strength. Their nominal gain masks are bounded to `0.84…1.16`, so the modulation cannot arbitrarily multiply a detail band without limit. The microtexture band can receive an extra smooth boost above 72% of the UI range, but only when measured calibration reliability and decoder reconstruction confidence authorize it. The additional multiplier has a ceiling of `1.15`; it is not guaranteed to activate and can be disabled when the decoded baseline already meets the detail target.

Texture and Soft Focus are independent controls and can run together. Texture receives the latent already modified by Soft Focus. Both use the same VAE/color-profile-bound shared detail profile, and both are bypassed exactly at zero.

### Cache Mode

`use_cache` is the normal operating mode. It loads a calibration artifact only when the VAE fingerprint, profile schema and dependency identities match. If an expected artifact is missing or invalid, the required stage is generated and saved. The shared detail profile is requested only when Soft Focus or Texture is nonzero; the Soft Focus response sidecar is conditional on Soft Focus being requested.

`recalibrate` intentionally rebuilds the color profile and every dependent detail/response stage requested by the current settings. Use it when validating a new measurement, refreshing a profile or investigating a calibration issue—not for routine slider changes. Keep `data/cache/` between sessions. Do not manually copy a profile from one VAE fingerprint to another or rename an outdated cache file to bypass validation.

### Start Step and End Step

These controls define the inclusive sampler-step window in which the post-CFG denoised prediction (`x₀`) may be modified. They are zero-based step indexes resolved against the sampler's actual sigma schedule; they are not percentages and are not guessed from the visible progress bar. The defaults `5` and `6` select two consecutive late-stage steps on a common 12-step schedule, but the exact meaning depends on the sampler and schedule used in the graph.

Each selected callback applies the full configured response. The operation is not automatically divided by the number of selected steps, so selecting more steps can strengthen the cumulative influence on the evolving denoising path. Start Step must be less than or equal to End Step. If Emulsion cannot resolve the callback's sigma to the actual schedule, it passes through rather than guessing a step.

### Films Atlas input and `report` output

The optional **Films Atlas** socket accepts the public `LCS_DESC` mapping. Connect the **Film Atlas** output of one built-in or external Atlas node, or connect the Film Atlas output of Zuanfilm Atlas Switch. Set Mode to Films Atlas. The descriptor describes the look, while the connected VAE's `LCS_PROFILE` supplies the latent color geometry used to evaluate it.

The `report` STRING output is an in-memory configuration-time `LCS_REPORT@1.3.0` snapshot. It contains the selected mode/look, resolved controls, calibration/cache statuses, VAE identity and sampler window known before sampling. It cannot certify that callbacks later ran. JSON persistence is disabled by default. To opt in before starting ComfyUI, set `ZUANFILM_EMULSION_WRITE_REPORTS=1`; Emulsion then writes the configuration snapshot and final runtime report beneath the resolved report directory (normally `ComfyUI/output/ZuanfilmEmulsion/reports/` when launched from the ComfyUI root). Set `ZUANFILM_EMULSION_REPORT_DIR` to override that directory. See [Privacy and local data](docs/privacy-and-local-data.md).

### Interface Languages

The main node includes a non-serialized language selector for **English, Simplified Chinese, Japanese, Spanish, Portuguese, French, Russian, German, Hindi and Arabic**. The browser stores the preference locally and applies it to active and newly created Emulsion nodes. Language selection does not change widget values, canonical selector values, workflow JSON, prompt inputs, report payloads, model execution or connected sockets. Film-emulsion names remain unchanged.

### Reset Controls

**Reset Controls** restores the default grading state without changing or disconnecting the `MODEL`, `VAE` or `Films Atlas` connections:

| Control | Reset value |
|---|---|
| Mode | Film Emulsions |
| Film Emulsion | Neutral |
| Film Strength | `50` (`1×`) |
| Contrast, Exposure, Temperature, Tint, Saturation | `0` |
| Soft Focus | `0` |
| Texture | `0` |
| Anti-AI | `100` |
| `antiAI_space` | `1×1 / stride 1` |
| Cache Mode | `use_cache` |
| Start Step / End Step | `5` / `6` |

Reset also normalizes hidden legacy compatibility widgets. It is a frontend control, not a separate ComfyUI node or socket.

### Hidden compatibility fields

The following serialized fields are retained for old workflows and migration. They are not intended as user-facing controls and should not be edited in normal workflows:

| Hidden field | Why it remains |
|---|---|
| `Soft / Sharp` | Migrates the former signed control into the independent Soft Focus and Texture sliders |
| `brightness` | Accepts the former Brightness name as an alias for Exposure |
| `ai_source_compensation` | Historical enable field; the visible Anti-AI intensity is authoritative |
| `ai_compensation_geometry` | Historical geometry field; the visible `antiAI_space` selector is authoritative |
| `control_scale_version` | Allows old saved Film Strength coordinates to be resolved/migrated safely |
| `film_stock`, `atlas_film`, `lcs_desc`, legacy report labels | Saved workflow/API aliases where applicable |

The public UI is the supported interface. Hidden aliases exist to keep old graphs loadable; they are not an additional undocumented grading mode.

## Choosing the LCS sampling window

`Start Step` and `End Step` select an inclusive portion of the active sampler trajectory. Each eligible post-CFG callback applies the full selected response at its configured Film Strength. The response is not automatically normalized by the number of selected steps, so repeated interventions can strengthen the cumulative influence on the evolving denoising trajectory.

The project owner identifies the established working compatibility baseline as **Moss, Qwen Image 2.1, Krea 2, H3 Image, Z-Image, Anima and FLUX.2 Klein**. The model-agnostic architecture must preserve these working combinations; individual VAE fingerprints and sampler schedules remain distinct. The empirical pattern was:

| Active interventions near the end | Observed emulsion behavior |
|---:|---|
| 1 | Subtle emulsion character |
| **2** | **Pleasant, recognizable emulsion response; preferred starting point** |
| 3 or more | Stronger and potentially excessive emulsion response |

This is a cross-model observation from the author's tested workflows, not a universal guarantee for every sampler, scheduler, step count or model/VAE pairing. The exact callback/sigma schedule still determines which active denoising iterations are reached. Begin with two interventions near the end as a practical starting point, then compare matched outputs on the target workflow. Keep the selected emulsion, source image, seed, Film Strength, Anti-AI intensity, geometry and other grading controls fixed while changing the window.

## Bundled emulsion library

Neutral appears first in the Film Emulsions selector as an identity utility. The following entries are the canonical film-emulsion descriptors.

| # | Emulsion | Family | Intended starting character |
|---:|---|---|---|
| 01 | Kodak Portra 160 | Color negative | Soft toe, gentle shoulder and restrained tonal chroma |
| 02 | Kodak Portra 400 | Color negative | Balanced portrait response and muted extremes |
| 03 | Kodak Portra 800 | Color negative | Low-light response and softer chroma at tonal extremes |
| 04 | Kodak Gold 200 | Color negative | Warm, lively consumer color |
| 05 | Kodak ColorPlus 200 | Color negative | Classic consumer palette and moderate contrast |
| 06 | Kodak UltraMax 400 | Color negative | Lively everyday color and responsive midtones |
| 07 | Kodak Ektar 100 | Color negative | Strong color separation and rich midtone chroma |
| 08 | Fujifilm Superia Premium 400 | Color negative | Cooler everyday palette and responsive midtones |
| 09 | CineStill 400D | Color negative | Daylight-oriented cinematic response |
| 10 | Fujifilm Velvia 50 | Color reversal | Distinctive custom S-curve and vivid selective chroma |
| 11 | Fujifilm Provia 100F | Color reversal | Balanced transparency response |
| 12 | Kodak Ektachrome E100 | Color reversal | Assertive slide-film tonal and chroma response |
| 13 | CineStill 800T | Motion-picture color negative | Tungsten/night-oriented response and distinctive cool color separation |
| 14 | Kodak Vision3 250D | Motion-picture color negative | Daylight cinema-Soft Focus response with a soft toe |
| 15 | Kodak Vision3 500T | Motion-picture color negative | Tungsten cinema-Soft Focus response |
| 16 | Polaroid Time-Zero | Integral instant color | Warm pastels, muted botanical colors, lifted shadows and creamy highlights |
| 17 | Polaroid 669 Polacolor ER | Peel-apart instant color | Daylight-neutral, soft natural palette and extended tonal range |

The Polaroid entries are deliberately distinct creative candidates. Time-Zero is the warmer, more pastel interpretation; 669 is the more neutral, daylight-oriented editorial interpretation. Neither is a measured chemical reproduction. The Type 669 technical reference describes an ISO 80 daylight/flash-balanced print with medium contrast and extended dynamic range; this does not provide dye-density curves for a numerical reconstruction. See the [Polaroid T-669 data sheet](https://125px.com/docs/film/polaroid/669fds.pdf).

## Model portability and compatibility

`LCS_DESC` is the portable description of a requested color response. It carries normalized tone/chroma curves, optional hue/lightness response grids, evidence/provenance, compatibility requirements and optional links to other descriptor families. It does not embed a VAE PCA basis, raw latent coefficients or model/scheduler-specific timestep constants. This is why the same creative look can be used with different model families while each connected VAE receives its own measured calibration.

**Model agnosticism means an open architecture—not automatic certification of every model.** Emulsion does not maintain a fixed allowlist of VAE names, model families or latent-channel counts. It discovers public capabilities, validates actual tensor behavior and uses the active ComfyUI model's latent-format interface. An unfamiliar model can be evaluated without first adding its name to a registry, but it must still satisfy the interfaces needed by the relevant operation and pass host testing. Unknown behavior is surfaced; it is not guessed from a model name or tensor shape.

### What compatibility means

A useful compatibility record is a tuple, not one model name:

1. **Generation checkpoint/model** — the exact model used by the workflow.
2. **Connected VAE** — the actual VAE object/file connected to Emulsion and used by the workflow's decode path.
3. **VAE fingerprint** — the identity to which the color and dependent detail profiles are bound.
4. **Runtime latent-format adapter** — the `model.latent_format` object provided by ComfyUI; Emulsion uses its `process_out()` and `process_in()` methods to move between the model's latent representation and the space used by the photographic transforms.
5. **Sampler and host** — ComfyUI version, sampler/sigma schedule, callback window and observed tensor contract.

Two checkpoints using the same VAE fingerprint share one measured VAE geometry, but they remain separate model/runtime integration tests. Conversely, two VAEs with the same channel count—or similar filenames—are not interchangeable unless their fingerprints and measured behavior support that conclusion.

### Previously host-tested workflow examples

The project evidence set records **nine** successful ComfyUI workflow identities across **seven** distinct connected-VAE fingerprints. The table below is a reference to previously host-tested combinations. It is **not** a statement that all variants of these families, or every later ComfyUI/package release, have been independently retested.

| Generation workflow | Connected VAE used in the recorded test | VAE fingerprint | Observed runtime adapter |
|---|---|---|---|
| MiniMax H3 Image | `p-h3-image_vae_int8_convrot.safetensors` | `e027c66c6f71f1c5` | MiniMax H3 Image still-image adapter |
| Qwen Image 2.1 | `qwen_image_2.1_vae_bf16.safetensors` | `720bc47b46da9133` | `QwenImage21` |
| Krea 2 Turbo FP8 | `qwen_image_vae.safetensors` | `33299cc0f2e5a5a7` | `Wan21` |
| Anima | `qwen_image_vae.safetensors` | `33299cc0f2e5a5a7` | `Wan21` |
| Z-Image Turbo | `ae.safetensors` | `62c3219dde05b7ec` | `Flux` |
| FLUX.2 Klein | `flux2-vae.safetensors` | `4250497e3852206a` | `Flux2` |
| Ideogram 4 | `flux2-vae.safetensors` | `4250497e3852206a` | `Flux2` |
| Ideogram 4.6 | `flux2-vae.safetensors` | `369ae6b0004c376e` | `Ideogram46` |
| Moss / Kromoss BF16 | `flux2-vae_small.safetensors` | `b2953868a5ef5d00` | `Flux2` |

The GitHub source archive and Comfy Registry package also include **10 downloadable workflow baselines** in [`workflows/`](workflows/README.md). Nine map to the host-tested combinations above. The Ming Image graph is an additional supplied example; it is not included in the nine-workflow host-validation count. The JSON graphs are retained without structural edits and have not been converted into Steppe workflows. They may depend on custom nodes, checkpoints, VAEs, and frontend versions beyond this repository.

The adapter labels are the observed ComfyUI runtime latent-format class names. They do not rename the checkpoint or identify the VAE family: for example, Krea 2 and Anima use the recorded `Wan21` label with a Qwen Image VAE file, and Z-Image Turbo reports `Flux`. Keep checkpoint identity, VAE identity and runtime adapter identity separate. The detailed maintainer matrix records the associated host evidence, latent dimensions, cache runs and calibration diagnostics.

A successful generation is one level of evidence, not the whole compatibility claim:

| Evidence level | What has been demonstrated | What it does not prove |
|---|---|---|
| **Bridge-compatible** | The public VAE methods and returned tensors satisfy the bridge's validated encode/decode contracts for the operations used | That the sampler hook is compatible or the photographic result is accepted |
| **Color-calibrated** | A fingerprint-bound `LCS_PROFILE` is generated or safely loaded, with training and held-out diagnostics | That the three-dimensional color subspace captures every natural-image feature or guarantees a particular look |
| **Runtime-functional** | The active model exposes the required latent-format round trip and the hook executes at resolved sampler steps while preserving valid tensor behavior | That every effect, strength or scene is visually correct |
| **Warm-cache verified** | The matching profiles are reused on a subsequent run for the same VAE identity | That a different VAE can reuse those profiles |
| **Photographically accepted** | Matched host outputs have been reviewed for color, skin, shadows, highlights, texture and artifacts | Universal quality across all prompts, samplers, resolutions or future versions |

The current reference matrix contains host-functional runs and warm-cache evidence for selected workflows. It does not establish blanket photographic acceptance for every emulsion or scene. Decoder-dependent tonal compensation is evaluated separately for each connected VAE, and the runtime may report `decoder_verified`, `bounded_partial`, `estimated_geometry_fallback` or `unavailable`. `bounded_partial` is an intentional support-limited result: safe measured tone/strength regions can be used while unsupported regions receive no correction. It is not equivalent to full target acceptance.

### How Emulsion discovers and calibrates an unfamiliar VAE

The VAE bridge is capability-driven. It does not choose a VAE path from a model name or assume that a particular number of latent channels means a particular kind of image information.

- **Fingerprinting:** the connected VAE must expose `get_sd()` with a non-empty state dictionary containing tensors. Emulsion builds a short, deterministic fingerprint from sorted tensor names, shapes, data types and up to 512 evenly spaced values from each tensor. This is a bounded-cost profile/cache identity, not a full byte-for-byte checksum of every VAE weight.
- **Capability discovery:** Emulsion observes whether public `encode()` and `decode()` methods are callable and records available metadata such as `latent_dim`, `not_video`, `latent_channels`/`z_channels`, device, data type and declared input/output layouts. Optional metadata can be absent or inaccessible; that fact is logged. The bridge does not invent values from a filename, class name or channel count.
- **Encoder validation:** `encode()` is required for color calibration. Returned values must be tensors with supported still-image layouts and must preserve the requested source-image batch. If a normal batched encode fails or returns an invalid batch, the bridge discards that result and can retry each source image once, then validates and concatenates the results. For a known 3D wrapper where image batches may be interpreted as temporal data, independent calibration stills are sent one at a time from the outset. This is still-image boundary adaptation, not multi-frame support.
- **Decoder validation:** `decode()` is used by decoder-backed detail and tonal measurements. Declared decoder layouts are honored and returned tensors are checked and normalized. If decoding is unavailable or cannot be validated, affected decoder-dependent measurements can be unavailable or use a clearly labeled bounded/estimated path; this must not be described as fully decoder-verified. Decoder-like alternative methods may be logged for diagnosis, but are not called simply because they exist.
- **Profile isolation:** a new VAE fingerprint receives its own color profile and, when requested, a dependent detail profile. A profile is never copied across VAE fingerprints because the family, filename, channel count or visible metrics look similar. When the same valid fingerprint is connected again, `use_cache` can reuse its profile.

- **Same-process object identity:** ComfyUI's dynamic VRAM staging/casting can change tensor state after the calibration fingerprint is computed, even while the exact same Python VAE object remains connected. Where a runtime report exposes `runtime_vae_identity`, the object ID is used only to disambiguate identity within the same process and prompt. It is not a persistent VAE identifier and is not used as a cross-session cache key. The persistent calibration fingerprint remains the profile/cache identity. A literal hash-string mismatch alone is therefore not proof of two different connected VAE objects when the same-process object IDs are explicitly equal.

### How an unfamiliar or future model is handled

Use this checklist when adding a newly released checkpoint or VAE. It applies to future image models as well as current models with a different VAE variant.

1. **Confirm the workflow first.** Verify that the model generates and its own intended VAE Decode path works in ComfyUI without Emulsion. Identify the exact VAE output used by that workflow; do not substitute a similarly named VAE or one selected only because its channel count looks familiar.
2. **Connect the exact objects.** Connect the workflow's `MODEL` and the same VAE object used for its final image decode to Zuanfilm Emulsion. Record checkpoint name, VAE filename, ComfyUI build, sampler and scheduler.
3. **Build a clean VAE profile.** For a first controlled evaluation, choose `Cache Mode = recalibrate`. The color profile is required; the shared detail profile is only requested when Soft Focus or Texture is nonzero. Start in **Film Emulsions** mode with **Neutral** selected; set Anti-AI, Soft Focus and Texture to `0`, and keep the manual grading controls at their neutral values until the base path is confirmed.
4. **Read the discovery and calibration logs.** Look for the `[bridge][discover]` record: VAE class, fingerprint, `encode`/`decode` availability, exposed metadata and declared layouts. Confirm that the color profile reaches `COMPLETE` and records the expected source/held-out sample counts. If a batch encode is retried per image and completes, this is a recovery path; note it as an efficiency observation rather than automatically calling it incompatible.
5. **Verify the model-side latent adapter and sampler.** The active ComfyUI model must expose `latent_format.process_out()` and `latent_format.process_in()`. The sampler callback must provide a sigma that can be resolved against the actual sample schedule. Emulsion will not guess a step index: if the schedule cannot be resolved, that callback passes through without applying the effect. Confirm the log reports the expected adapter and that the intended inclusive Start/End Step window actually executes.
6. **Evaluate optional detail stages separately.** Turn on Soft Focus or Texture only after color calibration and sampler execution are understood. Confirm the shared detail profile is associated with the same VAE fingerprint. Inspect decoder, microdetail and tonal-compensation statuses; a partial or estimated status is not equivalent to full decoder verification.
7. **Check cache reuse.** Repeat the same workflow with `Cache Mode = use_cache`. Confirm that the matching VAE fingerprint and profile are reused. A different fingerprint must resolve to a different profile, even when the checkpoint family or latent-channel count is the same.
8. **Perform matched visual tests.** Keep prompt, seed, resolution, sampler, scheduler, VAE, sampling window and grading controls fixed while comparing Neutral and the selected look. Review several kinds of scene: skin, neutral objects, saturated colors, bright skies/specular highlights, deep shadows, fine texture and gradients. Inspect at 100% for patch-grid or reconstruction artifacts. Runtime success alone is not photographic acceptance.

### What if the new model or VAE does not work?

Emulsion should fail visibly rather than infer an unsafe conversion. The connected VAE currently needs `get_sd()` and a callable public `encode()` for fingerprinted color calibration. Decoder-dependent measurements additionally need a usable public `decode()`. The active model must expose `latent_format` with callable `process_out()` and `process_in()` methods, and the sampler must provide a resolvable schedule for step gating. A VAE with genuinely non-standard input/output layouts or ambiguous still/video semantics may need an explicit capability declaration or a bridge adaptation backed by controlled tensor tests. A model with a different latent-format contract may need a model-side adapter. These are extension points, not reasons to add a permanent model-name allowlist.

Do not force a profile from another VAE, infer semantics from channel count, call undocumented decoder methods, or widen the sampling window just to hide an unresolved callback. When requesting support for an unfamiliar workflow, preserve and share:

- the exact checkpoint and VAE filenames (and their source/variant);
- ComfyUI version and workflow JSON;
- the VAE fingerprint and `[bridge][discover]` output;
- the `LCS_REPORT` configuration snapshot and final runtime report when available;
- the complete relevant ComfyUI console section, including calibration, adapter and sampler-step messages;
- a matched output image and the prompt/seed/sampler settings used.

A future model or VAE can be added by extending the observed capability contract or implementing a narrowly scoped adapter, then repeating the calibration, runtime, cache and photographic checks above. **The compatibility matrix is an evidence record, not a whitelist; an untested model is a candidate for evaluation, not an automatically supported model.**

## Validation and limitations

The overlapping Texture implementation and its calibration/validation boundaries are described in [`docs/texture.md`](docs/texture.md).

The automated suite contains CPU/synthetic regression tests for patch transforms, the shared VAE bridge, encoder fallback, decoder shape/layout contracts, calibration dimensions, profile persistence, descriptor contracts, tone/chroma/hue responses, residual preservation, source compensation, sampler-step gating, node registration, workflow structure, conditional frontend controls, multi-scale Texture and tone-aware shadow/highlight calibration. These tests establish software behavior on synthetic inputs; they do not establish photographic fidelity, real-VAE compatibility, model-family portability, decoded-image structure preservation or visual approval.

Host validation must use the target ComfyUI installation and exact model/VAE pairing. Evaluate multiple scenes and lighting conditions, paying attention to skin, neutral surfaces, blue/cyan textiles, greens/yellows, highlights, shadows, fine texture, patch-grid artifacts, execution time and peak VRAM. Keep approximate candidates labeled as such until visual review is complete.

## Installation

### Recommended: ComfyUI Manager (Comfy Registry)

1. Make sure ComfyUI-Manager is available and enabled in your ComfyUI installation.
2. Open **Manager** (or the node-management view in the newer interface) and open the custom-node installation/search screen.
3. Search for **Zuanfilm Emulsion**. You can also identify it by its Comfy Registry package ID: `comfyui-zuanfilm-emulsion`.
4. Select **Install**.
5. Restart ComfyUI and refresh the browser.

This is the recommended installation method for most users. ComfyUI-Manager installs Registry nodes and handles their declared dependencies. See the [Zuanfilm Emulsion Comfy Registry listing](https://registry.comfy.org/nodes/comfyui-zuanfilm-emulsion) and the official [ComfyUI custom-node installation guide](https://docs.comfy.org/installation/install_custom_node).

### Install from the terminal with Comfy CLI

If Comfy CLI is installed and configured for the ComfyUI instance you want to manage, run:

```bash
comfy node install comfyui-zuanfilm-emulsion
```

Use the Registry package ID shown above, not the GitHub repository name. Restart ComfyUI after installation.

### Manual installation with Git

Use this method when you want to manage the repository yourself or install a particular Git revision. From the ComfyUI `custom_nodes` directory:

```bash
git clone https://github.com/zuanfilm/Zuanfilm-Emulsion.git
```

Install the node's declared dependency into the **same Python environment used to run ComfyUI**:

```bash
cd Zuanfilm-Emulsion
python -m pip install -r requirements.txt
```

For Windows Portable, run the dependency command from the portable installation root, using its embedded Python:

```powershell
.\\python_embeded\\python.exe -m pip install -r .\\ComfyUI\\custom_nodes\\Zuanfilm-Emulsion\\requirements.txt
```

### Manual ZIP installation

When Git and ComfyUI-Manager are unavailable, download the source ZIP from the [GitHub repository](https://github.com/zuanfilm/Zuanfilm-Emulsion), extract it, and place the project folder under `ComfyUI/custom_nodes/`. Ensure that `__init__.py`, `requirements.txt` and the project folders are directly inside `ComfyUI/custom_nodes/Zuanfilm-Emulsion/`, not one directory deeper. Install the dependency using the Python environment that runs ComfyUI, as shown above.

After any manual installation, restart ComfyUI and refresh the browser. The package includes its frontend extension under `web/`; PyTorch is supplied by ComfyUI, and `safetensors` is used for profile storage. The `data/cache/` directory is local runtime state and should be preserved between updates when you want to reuse matching calibration profiles. For the exact local-data and report-writing policy, see [Privacy and local data](docs/privacy-and-local-data.md).

The main node identifier is `ZuanfilmEmulsion` and the display title is **Zuanfilm Emulsion**. Existing workflows using the former `LCSFilm` node identifier must replace that node with the renamed node. The public STRING socket is named `report`; its versioned payload contract is `LCS_REPORT@1.3.0`. The established `LCS_PROFILE` and `LCS_DESC` data contracts remain separate from these UI labels.

If your previous local installation contains `data/cache/`, preserve it before updating. Matching, schema-compatible color profiles can be reused; obsolete or dependency-mismatched detail and response artifacts are rebuilt when next requested. The canonical color profile is `LCS_PROFILE@1.4.0`; the current shared detail profile is `LCS_SHARPNESS_PROFILE@13.0.0`, and its tone-compensation surface is `LCS_TONAL_COMPENSATION@1.3.0`. New schemas are validated before a cache entry is accepted. Do not manually rename old cache files to make them appear compatible.

## Tests

From the repository root:

```bash
PYTHONPATH=. python -m pytest -q
```

## Repository structure

```text
Zuanfilm-Emulsion/
├── __init__.py                    # Public ComfyUI node registration
├── web/                           # Frontend controls, hover help and workflow compatibility
├── nodes/
│   ├── __init__.py                 # Seven production node registrations
│   └── zuanfilm_emulsion.py       # Unified still-image grading node
├── emulsion/                      # Production VAE bridge, calibration, transforms and runtime services
│   ├── vae_calibration_service.py # Internal VAE profile orchestration; not a UI node
│   ├── detail_calibration_service.py # Internal Soft Focus/Texture profile service; not a UI node
│   └── stimuli.py                 # Fixed production OKLCH V2 calibration stimulus manifest
├── atlases/                       # Five portable movie-look collections and shared loader
├── presets/                       # Built-in emulsion and portable descriptor presets
├── schemas/                       # Machine-readable LCS_DESC and LCS_REPORT contracts
├── docs/                          # Public user, architecture, calibration and privacy guides
├── workflows/                     # Ten downloadable ComfyUI workflow baselines (GitHub + Comfy Registry)
├── pitch.md                       # Repository-only project overview and value proposition
├── data/cache/                    # Generated VAE profiles; local runtime state, not source
├── .comfyignore                   # Comfy Registry archive exclusions
├── LICENSE
├── pyproject.toml
└── requirements.txt
```

The public registry contains seven node classes: `ZuanfilmEmulsion`, the five collection nodes listed above, and `ZuanfilmAtlasSwitch`. Calibration services and the deterministic OKLCH V2 stimulus manifest live under `emulsion/` as production implementation details, not standalone ComfyUI nodes. Cross-VAE research evaluators, diagnostic utilities, host-validation reports, regression suites and development tools are retained in the maintainer workspace and are not part of the public GitHub source bundle. Calibration profiles are generated locally and should not be committed; JSON execution reports are disabled by default.

## Acknowledgments

Zuanfilm Emulsion acknowledges Mateusz Pach, Jessica Bader, Quentin Bouniot, Serge Belongie and Zeynep Akata for *[The Latent Color Subspace: Emergent Order in High-Dimensional Chaos](https://proceedings.mlr.press/v306/pach26a.html)* ([arXiv:2603.12261v2](https://arxiv.org/abs/2603.12261), [official research code](https://github.com/ExplainableML/LCS)). Their work informed our study of PCA-derived latent color coordinates, black–white achromatic projection, hue-anchor geometry, HSL/bicone mapping and timestep-dependent color statistics.

Zuanfilm Emulsion also acknowledges Julian D. Santamaria, Kai Wang, Jesús Malo, Javier Vazquez-Corral and Alexandra Gómez-Villa for *[On Color Alignment in VAE Latent Spaces and Its Applications](https://arxiv.org/abs/2610.07072)* ([research code and models](https://julian075.github.io/Color_Subspace/)). This work informs our investigation of empirically recovered luminance and opponent-color directions across different VAE families, and the need to measure color/structure coupling rather than assume perfect disentanglement.

The native latent shared detail calibration was developed with reference to the public [FACOK ComfyUI-LCS implementation](https://github.com/facok/ComfyUI-LCS). This acknowledgment attributes that public code and implementation as a technical reference; Zuanfilm Emulsion maintains its own runtime and does not import that project as a dependency.

## License

**APACHE2.0NC-1.0** — Apache License, Version 2.0 with the mandatory Anthropic-exclusion and full-text redistribution flow-down terms. The complete custom license is in [LICENSE](LICENSE); the SPDX identifier is `LicenseRef-APACHE-2.0NC-1.0`. This is not the unmodified Apache-2.0 license and is source-available rather than an OSI-approved Open Source license because it excludes a named organization. Do not replace the custom license identifier with `Apache-2.0` in downstream metadata.
