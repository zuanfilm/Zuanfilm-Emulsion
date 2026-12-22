# Licensing and import audit

**Package scope:** Zuanfilm Emulsion `0.9.33-alpha.1.post46` public GitHub source archive and Comfy Registry package. The static license/import audit was performed against the post44 licensing baseline and remains applicable to post45, which changed only localized combo-dropdown frontend handling. Post46 adds documentation, the independent repository-only project pitch and ten declarative workflow JSON examples; the workflows are included in both distributable archives, but add no executable source code, runtime dependencies or third-party source modules. The report-path resolver remains independent of the optional ComfyUI `folder_paths` utility.
**Audit date:** 2026-12-21.
**Method:** static source inventory, Python import scan, package-manifest inspection,
and a focused review of host-integration and acknowledged research-reference points.

## Result summary

- The audited production source contains 42 Python source files and 4 JavaScript source files; both the GitHub and Comfy Registry archives also contain ten declarative workflow JSONs, not executable Python/JavaScript source.
- No ComfyUI source tree, GPL license text, ComfyUI core source file, or copied `nodes.py`
  file is bundled in the package.
- No Python module imports `comfy`, `comfy.*`, `folder_paths`, or the host's `nodes.py`.
  The repository has a project-local `nodes/` package, imported through package-relative
  paths; that is not the ComfyUI host's `nodes.py`.
- The node integration uses the package's ComfyUI node-registration contract
  (`NODE_CLASS_MAPPINGS`, display-name mappings, `INPUT_TYPES`, and standard tensor-based
  VAE/latent interfaces). The frontend JavaScript imports ComfyUI's documented extension
  entry surface at `../../scripts/app.js` to register the browser extension.
- The optional report writer no longer imports a ComfyUI Python utility module. It resolves
  an explicit directory from `ZUANFILM_EMULSION_REPORT_DIR`, or uses an existing `output/`
  directory beneath the process working directory (the normal ComfyUI launch directory).
  If neither can be resolved, optional report persistence reports itself unavailable.
- No imports of `cv2`/OpenCV, `scipy`, `einops`, or the `numpy` package were found. The code
  does call `torch.Tensor.numpy()` for tensor fingerprint serialization; that is a PyTorch
  interoperability method, not a direct `numpy` import or a vendored NumPy component.
- The declared third-party Python requirement is `safetensors>=0.4.2`. PyTorch is supplied
  by the ComfyUI runtime and is not bundled by this package. No OpenCV-contrib package,
  external GPL source module, or binary dependency payload was found in the archive.

The Comfy Registry package force-includes `workflows/` through `[tool.comfy].includes = ["workflows"]`; `.comfyignore` does not exclude it. The Python sdist/wheel remains code-focused and omits `workflows/` through `MANIFEST.in`.

## Host and dependency license observations

- The ComfyUI repository identifies its project license as GNU GPL version 3.0. This package
  integrates with the running host through its node and frontend extension surfaces but does
  not bundle or directly import ComfyUI Python core modules. The `app.js` import is the host
  frontend extension entry surface; no host implementation file is copied into this package.
- PyTorch describes its project as BSD-style licensed. The installed PyTorch runtime is
  supplied by ComfyUI, not redistributed in this archive.
- Safetensors distributes its source under Apache License 2.0. It remains an external
  dependency and is not copied into or relicensed by this package.
- No direct imports of NumPy, SciPy, or einops were found. No OpenCV or OpenCV-contrib
  dependency is declared or bundled.

## Research-reference provenance

The README acknowledges the public `facok/ComfyUI-LCS` project as a technical reference for
the native latent shared-detail calibration. The upstream repository README labels that
project MIT-licensed. No runtime dependency or direct import from `ComfyUI-LCS` is present.
The local implementation has its own VAE bridge, dynamic patch-window extraction/rebuild,
staged calibration diagnostics, multi-band profile contract, decoder-backed measurements,
and tonal-compensation pipeline. It shares the broad research method of probing latent
frequency response with sinusoidal stimuli and deriving directions with PCA; method-level
similarity is not by itself evidence that source code was copied.

A static archive review cannot prove the historical provenance of every expression or
establish the legal status of a combined extension in every jurisdiction. It also cannot
replace a review of private development history, commits, or any material not present in
this archive. If any source passage was copied or adapted from third-party code, the
corresponding original license and notices must be identified and retained; this custom
license cannot extinguish rights already granted by a third-party license.

## License identity and redistribution requirements

The package now uses the custom SPDX identifier `LicenseRef-APACHE-2.0NC-1.0` and the
complete license in the repository `LICENSE` file. Its terms consist of Apache License 2.0
plus the Supplemental Terms. Every redistribution, derivative-work distribution, and
sublicense must carry the full, unmodified Anthropic exclusion clause (Section 2 of the
Supplement) and the complete custom license text. A short label or URL alone is not enough.

Because the license excludes a named organization, it is not the unmodified Apache-2.0
license and should not be described as OSI-approved Open Source. Keep the custom
`LicenseRef-APACHE-2.0NC-1.0` identifier in source headers and package metadata.

## Ongoing controls

1. Do not copy code from ComfyUI core (`comfy/`, `nodes.py`, or other GPL-covered files)
   into this repository unless the project intentionally changes its licensing strategy.
2. Keep host integration at documented extension boundaries and PyTorch tensor interfaces;
   disclose any additional host utility calls.
3. Do not vendor GPL-licensed filters, image-processing modules, or copied implementations.
4. Review and preserve upstream notices for every future dependency or copied code fragment.
5. Keep the full APACHE2.0NC-1.0 exclusion clause verbatim in every distributed derivative
   and sublicense.

This is a technical static audit, not a legal opinion or a guarantee of enforceability.
