# Production VAE Calibration Protocols

**Current public reference:** Zuanfilm Emulsion 0.9.33-alpha.1.post46  
**Production profile contract:** `LCS_PROFILE@1.4.0` (reads `@1.3.0`, `@1.2.0` and `@1.1.0`)  
**Protocol selection:** exact connected VAE fingerprint

## Overview

The protocol and calibration implementation described here is unchanged from the post43 production source baseline. Post45 addressed frontend dropdown compatibility; post46 is a documentation/workflow-example release. It includes workflow JSONs in the GitHub source archive and Comfy Registry package but does not change calibration algorithms, profile identities, VAE adapters or sampler execution.

Zuanfilm Emulsion 0.9.33-alpha.1.post46 documents the production OKLCH V2 and Qwen semantic-hue calibration policies in the public image package. The migration changes the color stimuli used to measure the connected VAE; it does not change the film-transform equations, VAE bridge, model adapters, sampler hook, Anti-AI runtime, Soft Focus or Texture algorithms.

The protocol is selected from the exact fingerprint calculated from the connected VAE object. Checkpoint names, model labels, VAE filenames, latent-channel counts and runtime-adapter labels are not identity substitutes. Standard OKLCH V2 is the default for every fingerprint, including new and otherwise unreviewed VAEs. Two narrowly scoped exact-fingerprint routes are retained: the supervised semantic-hue variant for Qwen Image 2.1 (`720bc47b46da9133`) and the legacy HSV exception for Z-Image Turbo (`62c3219dde05b7ec`). The Qwen variant is not a new default for other VAEs. This is a deliberate research-led default, not a claim that every unseen VAE has already received owner-run photographic validation.

## Protocol definitions

| Protocol | Training stimuli | Holdout | Intended use |
|---|---:|---:|---|
| `oklch_v2` | 512 | 128 | Default production protocol for all connected VAE fingerprints without a narrower exact-fingerprint route |
| `oklch_v2_semantic_hue` | 512 | 128 | Exact Qwen Image 2.1 BF16 VAE fingerprint `720bc47b46da9133`; supervised OKLab basis with independent semantic-hue/OKLab holdout gates |
| `legacy_hsv_v1` | 212 actual images | 48 | Exact Z-Image exception and controlled rollback/fallback |

The legacy training sequence consists of 192 deterministic HSV samples, 12 neutral-ramp values and eight semantic anchors. It retains the existing 48-sample historical holdout.

The OKLCH V2 candidate contains 384 chromatic samples, 64 neutral samples and 64 additional samples (eight semantic anchors, 28 near-gamut-boundary samples and 28 deterministic Halton space-filling samples). Its independent holdout contains 128 stimuli. The stimulus manifest is deterministic and has a SHA-256 identity. The current production implementation fixes stimulus seed `20261207`, VAE training sampling seed `27`, and holdout sampling seed `28` (seed offset +1). The VAE sampling RNG is forked and restored so calibration does not advance the caller's generation RNG.

All four compensation geometries (1×1, 2×2, 3×3 and 4×4) are fitted from the same encoded stimulus batches. The canonical film basis remains the 2×2 profile. Compensation subprofiles remain internal to the composite `LCS_PROFILE`.

## Fingerprint-scoped selection

The 0.9.33-alpha.1.post37 policy retains the 0.9.3 OKLCH V2 default, adds one exact-fingerprint supervised semantic-hue route for Qwen Image 2.1, and preserves the exact-fingerprint legacy HSV exception for Z-Image. The alpha.18 reports inform the standard OKLCH V2 comparison and Z-Image exception; they do not define an allowlist for access to the Qwen-specific supervised method.

| Connected VAE fingerprint | Evaluation annotation | Production protocol |
|---|---|---|
| `720bc47b46da9133` | Qwen Image 2.1 | OKLCH V2 semantic hue |
| `501dc0b0f51450e4` | MiniMax H3 Image report identity | OKLCH V2 |
| `33299cc0f2e5a5a7` | Krea 2 / Anima shared VAE identity | OKLCH V2 |
| `8efa3a3c9ef3b613` | Kromoss BF16 report identity | OKLCH V2 |
| `369ae6b0004c376e` | Ideogram 4 report identity | OKLCH V2 |
| `62c3219dde05b7ec` | Z-Image Turbo | Legacy HSV exception |
| Any other fingerprint | New or unreviewed identity | OKLCH V2 default |

Three report fingerprints differ from previously recorded compatibility-matrix identities: H3 (`e027c66c6f71f1c5` in an earlier host-accepted record), Kromoss (`b2953868a5ef5d00`) and Ideogram 4 (`4250497e3852206a`). They are not aliased. These earlier fingerprints are distinct identities and follow the OKLCH V2 default until new evidence justifies an explicit exception. No unreviewed fingerprint falls back to legacy merely because it is absent from the alpha.18 reports.

Krea 2 and Anima share the same exact fingerprint in these reports; their measured VAE color geometry can share one profile. Keep their separate checkpoint, runtime-adapter and sampler integration evidence. Kromoss and Ideogram 4 have distinct fingerprints even though several measured PCA results are numerically identical; do not merge their profile/cache identities.

## Alpha.18 comparison evidence

The primary decision metric compares the production and OKLCH candidate subspaces on the identical independent 128-stimulus holdout, with all four patch geometries. The reported relative improvement is reduction in held-out 3D latent projection residual. It is not decoded-image color error, ΔE or photographic quality.

| VAE report identity | 512 candidate residual improvement | Decision |
|---|---:|---|
| Qwen Image 2.1 | +16.02% | OKLCH V2 |
| MiniMax H3 | +17.79% | OKLCH V2 |
| Krea 2 / Anima | +4.89% | OKLCH V2 |
| Kromoss BF16 | +7.85% | OKLCH V2 |
| Ideogram 4 | +7.85% | OKLCH V2 |
| Z-Image Turbo | −1.62% | Retain legacy HSV |

The candidate's residual direction is consistent across the four patch spaces for each reported identity. Top-three explained variance moves differently for some VAEs, so production profiles retain both explained-variance and holdout-residual diagnostics. These are latent-space measures and do not prove improved photographic fidelity for natural images. Decoder-backed and matched ComfyUI photographic review remains an owner validation requirement after the migration.

The Qwen row in this historical alpha.18 comparison describes the earlier PCA-era standard OKLCH V2 candidate. It is not the supervised semantic-hue basis now selected for the exact Qwen fingerprint; do not compare its residual-improvement percentage directly with the semantic-hue holdout hue/OKLab metrics above.

## Qwen Image 2.1 semantic-hue calibration and host acceptance

The semantic-hue fitting implementation is an internal VAE-calibration service. The public Emulsion node does not expose a calibration node, profile cable or `LCS_PROFILE` input socket; its connected VAE fingerprint selects the protocol automatically. Maintainer diagnostic tooling may call the same service directly when evaluating additional VAE identities.

The exact Qwen Image 2.1 BF16 VAE fingerprint `720bc47b46da9133` selects `oklch_v2_semantic_hue`. The method uses 512 deterministic training stimuli and 128 disjoint holdout stimuli. It evaluates 24 supervised ridge/chroma candidates against sRGB-derived OKLab `L/a/b` targets, with a PCA baseline retained for comparison only. The accepted run selected `supervised_oklab_ridge_1e-05_chroma_0.5`.

The accepted independent holdout reported a semantic-hue median error of `2.6549°`, p95 error of `8.3644°`, maximum error of `19.1488°`, and normalized OKLab target RMSE of `0.04136`. Its hue-anchor geometry was cyclically valid, with gaps from `33.887°` to `76.345°` and an anchor-radius ratio of `0.4113`. The holdout hue metrics used 101 chromatic holdout samples; the 128-stimulus holdout also contains neutral stimuli. The PCA baseline was rejected because its semantic hue geometry was invalid.

The owner's post36 ComfyUI final report then confirmed a real Qwen Image 2.1 generation using the same connected VAE object/profile: `runtime.status=complete`, eight observed callback invocations, active steps 6 and 7, zero failed steps, an empty runtime error list, and all four finite-value checks true. At the time of that post36 host test, local final-report writing was enabled and the report was written at the terminal post-CFG callback. Current public releases disable JSON report persistence by default; see [Privacy and local data](privacy-and-local-data.md). The runtime latent format was `QwenImage21`; the observed latent was `[1,64,68,120]`, float32 on CUDA. This establishes host-functional calibration handoff and sampler execution for this exact pairing. It does not certify every Qwen VAE/checkpoint variant or replace matched photographic review.

The reported canonical `heldout_relative_projection_residual` is explicitly a held-out 3D latent-subspace projection residual, not decoded-image color error. The profile preserves the orthogonal source-latent residual; a high projection residual must not be presented as a failed decoded-image reconstruction. The shared decoder-backed tonal compensation remains `bounded_partial`; do not advertise it as fully solved. The post36 host run set Soft Focus to zero, so it does not validate the separate experimental Qwen 8× negative-Soft Focus gain.

See [`docs/qwen-image-2.1.md`](qwen-image-2.1.md) for the host workflow and operation-level detail.

## Profile and cache identity

`LCS_PROFILE@1.4.0` records: exact VAE fingerprint, calibration method, 512 training count, 128 holdout count, deterministic RGB stimulus seed, VAE training sampling seed, independent holdout VAE sampling seed, and stimulus-manifest SHA-256. Validation requires all of these fields for newly written OKLCH V2 `@1.4.0` profiles. Earlier `LCS_PROFILE@1.3.0`, `@1.2.0` and `@1.1.0` artifacts remain readable; legacy profiles retain empty seed-provenance defaults.

OKLCH cache files use a protocol-specific name containing the exact VAE fingerprint, training/holdout budget, stimulus seed, VAE training/holdout sampling seeds, manifest digest prefix and image size. The new seed-bearing name intentionally does not select earlier 0.9.3 OKLCH cache files because those files do not persist both VAE sampling seeds. Those files are left untouched; the first 0.9.31 run creates a new `@1.4.0` profile. Legacy HSV cache filenames remain byte-for-byte unchanged. The dependent sharpness-profile identity includes both VAE sampling seeds for new `@1.4.0` OKLCH profiles; old `@1.3.0` OKLCH sharpness identity and legacy HSV identities retain their prior digest behavior.

Use `Cache Mode = recalibrate` to deliberately rebuild the selected protocol's profile. `use_cache` only reuses a cache entry after fingerprint and method/provenance checks pass. A profile generated for one fingerprint is never reused for another.

## Runtime and rollback boundaries

The migration does not change: VAE bridge behavior, latent-format adapters, sampler scheduling, LCS projection/reconstruction equations, orthogonal residual preservation, Film Strength mapping, descriptor/Atlas behavior, Anti-AI application, Soft Focus displacement, Texture response or their control semantics. Calibration is the only production path that changes.

For the exact Z-Image fingerprint, legacy HSV remains selected. All other fingerprints use OKLCH V2 unless a future evidence-backed exception is explicitly added. For a migrated VAE, the previous legacy cache remains on disk as a rollback artifact; do not rename, overwrite or reuse it as an OKLCH profile. To return a VAE to legacy in a rollback build, add its exact fingerprint to the explicit exception policy and retain the exact old legacy cache identity.

## Validation status

The exact Qwen Image 2.1 semantic-hue profile and runtime transform have passed an owner ComfyUI host generation using the accepted 512/128 holdout profile. Its final runtime report records eight post-CFG callbacks, active steps 6 and 7, zero failed steps, no runtime errors, four passing finite-value checks and terminal callback finalization. That post36 run used the then-current maintainer profile-handoff path. Post39 removes the handoff socket from the public graph and invokes the same fingerprint-selected calibration service internally; a fresh host run of this no-socket graph is still recommended. Matched photographic review remains separate. The public image distribution does not ship the maintainer regression suite or research diagnostics; those remain in the maintainer workspace.
