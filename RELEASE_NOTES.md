# Zuanfilm Emulsion 1.0.0

## 1.0.0 — First stable public release

- Promotes the post46 public source baseline to the first stable release.
- Includes the ten downloadable ComfyUI workflow baselines.
- Preserves the established production calibration, grading transforms, model adapters and node interfaces.
- Retains the APACHE2.0NC-1.0 license and redistribution requirements.

---

## Previous development baseline — 0.9.33-alpha.1.post46

## post46 — Public documentation and workflow baseline pack

- Adds ten original ComfyUI workflow JSONs under `workflows/`, with an index and SHA-256 manifest. The JSON graphs are preserved as supplied.
- Nine workflows correspond to the nine previously documented host-tested workflow identities; the Ming Image workflow is an additional example and is not promoted to host-tested status by its inclusion.
- Adds the standalone `pitch.md` project overview for artists, workflow authors and model developers.
- Updates version references in the technical implementation, calibration protocol and licensing/import audit documents.
- Includes `workflows/` in both the GitHub source archive and Comfy Registry package. `pitch.md` remains repository-only. `MANIFEST.in` excludes workflow JSONs from Python sdist/wheel distributions.
- No grading, calibration, latent-transform, sampler, report or model-adapter behavior changes. Runtime implementation is carried forward from post45.

## Previous release — 0.9.33-alpha.1.post45

## post45 — Combo dropdown compatibility fix

- Fixes the Mode dropdown regression introduced by interface localization.
- Stops assigning `options.getOptionLabel`, which can activate ComfyUI's incremental `ContextMenu.addItem()` path on frontend builds whose ContextMenu implementation does not expose that method.
- Uses the stable array-based ContextMenu constructor for localized option labels when the host exposes a ContextMenu constructor.
- Falls back to the native combo click handler when that constructor or widget API is unavailable.
- Keeps canonical combo values, widget callbacks, serialized workflows and grading inputs unchanged.
- Localizes the selected combo display value without modifying `widget.value` or `options.values`.
- Scope is limited to the main-node frontend selector handling; no calibration, transform, sampler, Atlas or report logic changed.


## APACHE2.0NC-1.0 licensing and static import audit

- Replaces the plain Apache-2.0 declaration with the custom `APACHE2.0NC-1.0` license: Apache-2.0 plus an explicit Anthropic exclusion and mandatory full-text flow-down.
- Adds SPDX `LicenseRef-APACHE-2.0NC-1.0` headers to all package Python and JavaScript source files.
- Updates PEP 639 package metadata and includes both the complete LICENSE and the LicenseRef text.
- Adds a static import/provenance audit. No ComfyUI core source or Python host utility module is bundled or imported. The optional report writer now resolves its destination through `ZUANFILM_EMULSION_REPORT_DIR` or an existing working-directory `output/` folder.
- No grading equations, calibration logic, workflow values, node interfaces or localization behavior changed.

## Main-node interface localization

- Adds ten interface languages to the Zuanfilm Emulsion main node: English, Simplified Chinese, Japanese, Spanish, Portuguese, French, Russian, German, Hindi and Arabic.
- Localizes visible widget and socket labels, mode/cache/Anti-AI geometry option captions, hover guidance, the reset control and the brand tagline.
- Stores the language preference in browser-local storage and synchronizes all active Emulsion main nodes in the current browser.
- Keeps language selection outside serialized node widgets and workflows. Canonical widget names, combo values, film-emulsion identifiers, socket ordering, model inputs, reports and grading behavior remain unchanged.


## Privacy and production-boundary update

- Local JSON execution-report persistence is disabled by default. The `report` STRING remains an in-memory configuration/runtime interface. Users may explicitly opt in to local JSON files by setting `ZUANFILM_EMULSION_WRITE_REPORTS=1` before starting ComfyUI.
- Production OKLCH V2 stimulus generation is isolated in `emulsion/stimuli.py`. Cross-VAE research evaluators and generated research reports are not included in the public distribution.
- VAE and detail calibration are internal production services under `emulsion/`. Standalone calibration/diagnostic node facades are not included in the public ComfyUI registry or GitHub package.
- Fingerprint-scoped calibration caches remain local and are required for normal operation. They are not uploaded by the package.
- Added public privacy/local-data documentation and detailed maintainer data-lifecycle documentation.

## Runtime compatibility

- Preserves the production 512-stimulus OKLCH V2 calibration path and independent 128-stimulus holdout.
- Preserves automatic exact-fingerprint selection of the supervised semantic-hue calibration route for the accepted Qwen Image 2.1 VAE.
- Preserves the reversible singleton-temporal still-image adapter: identifiable 5D tensors with a singleton temporal axis are normalized for spatial transforms and restored before the model's input processing boundary. Genuine multi-frame video tensors are not processed by the public image package.
- No photographic transform equations, film responses, Anti-AI, Soft Focus or Texture equations are changed.

See `docs/privacy-and-local-data.md` for the precise local-data lifecycle and optional report-writing instructions.
