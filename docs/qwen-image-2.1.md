# Qwen Image 2.1 — fingerprint-specific semantic-hue calibration

Zuanfilm Emulsion uses a supervised semantic-hue variant of OKLCH V2 for the exact connected Qwen Image 2.1 VAE fingerprint `720bc47b46da9133`. Protocol selection is based on the VAE fingerprint, not the checkpoint label. A different Qwen checkpoint, VAE file or fingerprint is a separate calibration identity and follows the ordinary fingerprint policy unless independently evaluated.

## Integrated production workflow

The public package does not ship a separate semantic-hue calibration node, an `LCS_PROFILE` input socket or a profile cable. Connect the Qwen `MODEL` and the exact same `VAE` object used by the workflow's final image decoder to the single **Zuanfilm Emulsion** node. Emulsion selects and executes the supervised semantic-hue protocol internally when it identifies the exact fingerprint.

For the first controlled run, use `Cache Mode = recalibrate`. The node performs the required color calibration and builds the composite `LCS_PROFILE` internally. When Soft Focus or Texture is nonzero, it also requests the shared detail profile. Keep Soft Focus and Texture at zero while establishing the color/sampler path. For ordinary subsequent generations, use `Cache Mode = use_cache` so the valid fingerprint-matched profile is reused.

The model route, conditioning nodes, sampler and final VAE decode remain part of the user's normal Qwen workflow. Emulsion changes the MODEL path through its post-CFG sampler hook; it does not replace the Qwen conditioning or VAE decode nodes.

## Calibration method and accepted result

The accepted calibration uses 512 deterministic training stimuli and 128 disjoint independent holdout stimuli at the configured 256-pixel stimulus size. It fits a three-axis latent basis against sRGB-derived OKLab `L/a/b` targets, evaluates 24 ridge/chroma candidates, and retains PCA as a comparison baseline rather than an automatic fallback. Candidate acceptance requires valid semantic anchor geometry and the independent holdout hue/OKLab gates. If no candidate passes, calibration fails closed rather than persisting or handing off an unaccepted profile.

The host-accepted run selected:

`supervised_oklab_ridge_1e-05_chroma_0.5`

| Independent holdout diagnostic | Result |
|---|---:|
| Chromatic samples used for hue statistics | 101 |
| Median semantic-hue error | 2.6549° |
| 95th-percentile semantic-hue error | 8.3644° |
| Maximum semantic-hue error | 19.1488° |
| Normalized OKLab target RMSE | 0.04136 |
| Semantic anchor geometry | Cyclically valid |

The PCA comparison baseline was rejected because its semantic anchor geometry was not cyclically valid and its holdout median hue error was substantially higher. These hue statistics are computed on the 101 chromatic samples in the 128-stimulus holdout.

## Host runtime evidence

The owner-provided final runtime report for the exact connected VAE records:

- VAE fingerprint: `720bc47b46da9133`.
- Runtime latent adapter: `QwenImage21`.
- Observed latent shape: `[1,64,68,120]`.
- Runtime processing dtype/device: `torch.float32` on `cuda:0`.
- Final report status: `complete`.
- Post-CFG callback invocations: `8`.
- Active sampling steps: `6` and `7`.
- Failed steps: `0`.
- Runtime errors: `0`.
- Finite-value checks: all four passed.
- Finalization: terminal post-CFG callback.

The `report` STRING output is always available in memory. A final runtime JSON is written under the resolved report directory only when `ZUANFILM_EMULSION_WRITE_REPORTS=1` is set before ComfyUI starts. By default this is an existing `output/` folder beneath the process working directory (normally `ComfyUI/output/`); `ZUANFILM_EMULSION_REPORT_DIR` overrides it. The configuration snapshot and final runtime JSON are different artifacts; use the latter to verify actual sampler execution when persistence is explicitly enabled.

## Post39 graph-contract qualification

The owner-provided completed runtime report was captured on the earlier post36 owner workflow, which supplied the accepted profile through an internal profile handoff. Post42 retains that boundary: the public node accepts the connected VAE and performs exact-fingerprint profile selection and calibration internally. The semantic-hue fit, acceptance gates and runtime transform remain production implementation details; no profile cable or calibration node is exposed. The post36 report validates the earlier maintainer handoff execution, not a fresh host run of the current public no-socket workflow.

## Scope and limits

This is host-functional evidence for the recorded Qwen Image 2.1 model/VAE/workflow tuple. It is not a blanket compatibility guarantee for all Qwen variants, samplers, resolutions, ComfyUI builds or future releases, and it is not photographic acceptance for every scene.

The canonical held-out projection residual is a latent-subspace metric, not decoded-image color error or Delta E. The color transform preserves the orthogonal source-latent residual. The tested detail/tonal-compensation record remains `bounded_partial`, so only explicitly measured safe regions are available. The host runtime test used Soft Focus strength zero; it does not validate the separate experimental Qwen-specific Soft Focus gain path. Matched visual A/B review remains necessary for photographic acceptance.

For the general fingerprint and cache policy, see [Calibration Protocols](calibration-protocols.md) and [Technical Implementation](technical_implementation.md).
