# Zuanfilm Emulsion

**Analog character. Digital precision. Built for the AI age.**

## A photographic finishing system for the open image-model ecosystem

Generative image models are becoming increasingly diverse. Different architectures and VAEs produce different latent representations, and a creative look that behaves predictably in one pipeline cannot simply be assumed to behave the same way in another.

**Zuanfilm Emulsion brings a calibrated photographic finishing layer to ComfyUI image workflows.** It lets creators shape the color, tonal character and selected detail response of an image while it is being generated—without retraining the image model or modifying its weights.

Its central design principle is simple:

> **Describe the photographic look independently from the VAE-specific geometry and model-specific sampling adapter that execute it.**

That separation is what makes Emulsion useful beyond a single checkpoint or model family.

## What it does

Zuanfilm Emulsion is a latent-space photographic rendering system for still-image workflows in ComfyUI. It connects to the workflow's `MODEL` and matching `VAE`, calibrates against that VAE's latent representation, and applies selected photographic responses through a sampler-aware post-CFG hook.

The main **Zuanfilm Emulsion** node brings the grading controls and internal calibration orchestration together. Creators can work with built-in film-emulsion looks or connect a portable external film/look descriptor, then refine the result with manual controls and optional detail operations.

The public system includes:

- **60 photographic looks:** 59 film-emulsion responses and one process look, plus Neutral as an identity utility.
- **Five cinematic Atlas collections:** Top Color Movie Films, 90s Movie Films, Top Horror Movies, Top Action Movies and Sci-Fi Movies, together providing 550 curated movie references.
- **Anti-AI source correction:** an optional VAE-calibrated correction in the measured color space, with selectable spatial compensation geometry.
- **Soft Focus:** a VAE-calibrated negative-displacement response with decoder-measured tonal compensation.
- **Texture:** a separate calibrated detail control for microtexture, fine detail and medium structure. It modulates existing latent detail; it does not add random noise or synthesize film grain.
- **Sampler-aware controls and reporting:** the selected operations are applied within the configured inclusive sampling window, and the node provides a structured configuration/calibration report.

Film and Atlas responses share a continuous Film Strength control from **0× to 2×**. Individual looks may impose a lower intentional ceiling.

## What makes it different

### 1. It calibrates to the connected VAE instead of assuming latent spaces are interchangeable

A latent tensor is not a universal photographic color space. Different VAEs can encode the same visual stimulus into different coordinate systems. Reusing another VAE's basis or correction parameters can therefore produce unreliable results.

Emulsion measures the connected VAE and builds a fingerprint-bound `LCS_PROFILE`. The production color-calibration protocol uses deterministic stimuli, a measured latent color subspace and independent holdout stimuli. The resulting profile contains the canonical film basis and separately measured compensation geometries.

The cache is identified by the VAE's state fingerprint—not merely by its filename, model label or channel count. A profile measured for one VAE is not silently treated as valid for another.

**Why this matters:** creators can use one photographic workflow concept across different model/VAE combinations, while Emulsion measures the latent geometry required by each supported VAE rather than pretending those geometries are the same.

### 2. It separates a look from the mechanics needed to render it

The creative description of a look should not need to contain VAE-specific calibration tensors or model-specific sampling constants.

Emulsion separates these responsibilities:

- **Photographic intent:** the film-emulsion response or portable look descriptor.
- **VAE calibration:** the measured color basis, anchors and compensation profiles for the connected VAE.
- **Model adaptation:** the model's latent-format conversion and sampling callback.
- **Spatial processing:** the selected compensation geometry and the film/detail transforms.

This makes the look description portable while keeping execution grounded in the actual VAE and model interfaces in the workflow.

### 3. It works inside the sampling process—not only as a final RGB filter

A conventional post-processing grade acts on a decoded image after sampling. Emulsion instead operates on the denoised prediction during diffusion sampling, through a post-CFG hook that resolves the active sigma schedule and selected step window.

For color operations, latent windows are projected into a calibrated three-dimensional color subspace. The selected response modifies those measured coordinates, and the transform restores the orthogonal latent residual. Overlapping spatial corrections are accumulated as correction deltas rather than replacing or averaging the complete source latent patches.

The intent is to make a targeted photographic intervention while carrying the rest of the latent representation through the transform—not to rebuild the image from a reduced color representation.

### 4. It treats color, softness and texture as separate calibrated responses

Emulsion does not bundle every finishing effect into one opaque “film” filter.

- Film emulations and Atlas looks define the selected tonal and chromatic character.
- Anti-AI is an optional source-normalization correction with its own geometry control. It is not an AI detector and does not claim to identify or remove every artifact of generated imagery.
- Soft Focus has its own measured latent response and decoder-measured tonal compensation.
- Texture has independently controlled frequency bands for microtexture, fine detail and medium structure.

Soft Focus and Texture can be used independently or together. Their shared detail calibration is deferred until one of those controls is moved away from zero. Both controls have an exact zero bypass.

This separation gives creators more specific control over the finish: a look can be applied without automatically adding texture, and detail can be shaped without changing the chosen film response.

### 5. It gives the community a portable way to author and share looks

`LCS_DESC` is a versioned, JSON-compatible descriptor contract for portable photographic responses. It describes the look; it does not embed the target VAE's calibration basis.

Independent creators can build their own Atlas collections as ComfyUI nodes and connect them to Emulsion through the `Films Atlas` input. They do not need to import Emulsion's internal Python classes. This creates room for personal collections, community-curated looks and specialized visual references while keeping a shared interface between the collection and the grading node.

The built-in Atlas collections are curated creative interpretations, not measured source-scene grades or source LUTs. Likewise, film-emulsion names describe intended photographic character; the entries are approximate, testable looks—not manufacturer-certified sensitometry or official reproductions.

## Why it is valuable to open image models

Openly available image models are developed by many teams, use different architectures and rely on different VAEs. The ecosystem benefits from tools that add creative capability without requiring every model developer to build a separate finishing system.

Zuanfilm Emulsion contributes value in five ways:

1. **A shared finishing layer across model workflows.** The same creative vocabulary—film response, tone, chroma, hue behavior, softness and texture—can be used across distinct supported VAE pipelines.
2. **VAE-specific measurement instead of hard-coded universal assumptions.** Calibration is bound to the actual connected VAE. This is a more defensible basis for cross-model work than copying latent parameters from one model family to another.
3. **No model retraining or weight modification.** Emulsion operates in the ComfyUI generation workflow using the model and VAE supplied by the user. It does not require a new checkpoint, LoRA or fine-tuning pass to apply its finishing controls.
4. **An extensible creative-data ecosystem.** Portable `LCS_DESC` looks and independent Atlas nodes let artists and developers share new visual responses without coupling every collection to the implementation internals.
5. **Inspectability and local control.** VAE-specific profiles are cached locally, the `report` output exposes a structured configuration/calibration snapshot, and JSON report-file persistence is disabled by default. There is no package telemetry or report-upload mechanism. The decorative interface currently requests the Orbitron stylesheet from Google Fonts; a system-font fallback is available if that request is blocked.

For model developers, Emulsion is an optional photographic finishing layer—not a replacement for the model, VAE, sampler or decoder. For artists, it provides a repeatable way to develop and reuse a photographic look without treating each checkpoint as an isolated grading universe.

## Evidence and compatibility

The public documentation records **nine host-tested ComfyUI workflow identities across seven distinct connected-VAE fingerprints**:

- MiniMax H3 Image
- Qwen Image 2.1
- Krea 2 Turbo FP8
- Anima
- Z-Image Turbo
- FLUX.2 Klein
- Ideogram 4
- Ideogram 4.6
- Moss / Kromoss BF16

These are specific recorded workflow identities, not blanket certification of every checkpoint, VAE variant, sampler, ComfyUI version or future release. Calibration and runtime support are determined by the exact connected VAE and the model's latent-format interface. An untested model/VAE pairing should be evaluated rather than assumed compatible.

The public package is an **image-only, still-image grading system**. It accepts still-image latent paths, including validated singleton temporal wrappers, but rejects multi-frame latent and decoded sequences. It does not provide video-frame modulation, temporal stabilization or audio processing.

## Who it is for

- **Artists and photographers** who want a deliberate photographic finish inside a generative workflow.
- **ComfyUI workflow authors** who need reusable grading controls that travel with a graph.
- **Open-model researchers and developers** who want a VAE-aware finishing layer without changing model weights.
- **Atlas and look-library creators** who want to publish portable creative responses through a stable descriptor contract.
- **Studios and creative teams** who need repeatable looks, explicit calibration identity and inspectable execution settings.

## The larger idea

The generative model creates the image. The VAE defines the latent representation through which the image is encoded and decoded. The sampler determines how the prediction evolves. The photographic finish should be designed as its own creative layer—and calibrated to the system that executes it.

**Zuanfilm Emulsion makes that finishing layer explicit, measurable and extensible.** It connects analog photographic intent with the technical diversity of modern AI image generation: not by claiming every model is identical, but by respecting the differences and building a calibrated path through them.

---

## Project links

- Source repository: https://github.com/zuanfilm/Zuanfilm-Emulsion
- Installation and technical documentation: see `README.md` and the `docs/` directory in the repository.

## Licensing note

Zuanfilm Emulsion is distributed under **APACHE2.0NC-1.0**, a custom source-available license based on the Apache License 2.0 text and supplemental terms that include an Anthropic exclusion and mandatory flow-down requirements. It is **not** the unmodified Apache-2.0 license and is **not OSI-approved open-source software**. Consult the complete `LICENSE` file for the binding terms before redistributing, modifying or incorporating the project.
