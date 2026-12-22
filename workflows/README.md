# Workflow Baselines

This folder contains ten original ComfyUI workflow JSONs supplied for the Zuanfilm Emulsion project. The graph files are retained byte-for-byte; this package adds only this index and the checksum manifest.

## Workflow inventory

| Workflow | Model / family | Evidence status in project documentation |
|---|---|---|
| `Zuanfilm-emulsion-Anima.json` | Anima | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-Emulsion-Flux2Klein.json` | FLUX.2 Klein | Included in the nine previously host-tested workflow identities |
| `zuanfilm-emulsion-H3-IMAGE.json` | MiniMax H3 Image | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-emulsion-ideogram4.json` | Ideogram 4 | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-Emulsion-Krea2.json` | Krea 2 Turbo | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-emulsion-Mossfet_V2.json` | MOSS / Kromoss | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-Emulsion-Qwen21.json` | Qwen Image 2.1 | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-emulsion-ZTurbo16.json` | Z-Image Turbo | Included in the nine previously host-tested workflow identities |
| `Zuanfilm_Emulsion-ideogram_4_6.json` | Ideogram 4.6 | Included in the nine previously host-tested workflow identities |
| `Zuanfilm-Emulsion_Ming.json` | Ming Image | Additional supplied example; not counted among the nine host-tested identities |

## Important compatibility notes

- Inclusion in this folder does not certify every checkpoint, VAE variant, sampler, ComfyUI version or third-party node version.
- The workflows may require custom nodes, checkpoints, VAEs, LoRAs and other model assets not included in this repository. Open each graph and resolve missing-node/model prompts in your own ComfyUI installation.
- The nine host-tested identities remain the evidence record in the main [README](../README.md#previously-host-tested-workflow-examples). The Ming Image graph is included as a useful baseline but is not promoted to host-tested status by inclusion.
- These workflows are not Steppe-integrated. No Steppe nodes, weights or dependencies are bundled. Steppe interoperability remains a separate experimental integration direction.
- The `workflows/` directory is included in both the GitHub source archive and the Comfy Registry package. The project `.comfyignore` intentionally leaves it publishable, and `[tool.comfy].includes = ["workflows"]` force-includes the folder in registry packaging. `MANIFEST.in` still excludes it from Python sdist/wheel distributions.

## Structural validation

Each file parsed as JSON, contains exactly one `ZuanfilmEmulsion` node, has unique node IDs, and has no link endpoints that reference missing nodes. This is a structural check, not a ComfyUI execution or image-quality validation.

| File | Nodes | Links | SHA-256 |
|---|---:|---:|---|
| `Zuanfilm-Emulsion-Flux2Klein.json` | 28 | 36 | `4ff158d87c33ff594748fb1ce9398e5458fda6d3e3b4e3bb2135f069ef37a9d8` |
| `Zuanfilm-Emulsion-Krea2.json` | 16 | 17 | `ea0726a9ccf95b32b89d308c43d98619af81b29f173b0cd94707e4dba54aaf60` |
| `Zuanfilm-Emulsion-Qwen21.json` | 18 | 20 | `f5e08bdfcf1443f2525bbf72767ff5794a39d31faaa544b48763c61d1db85270` |
| `Zuanfilm-Emulsion_Ming.json` | 27 | 30 | `a7fce28941b5319e82c35ec10f61a140c85ae51ca35005d5acece53deb90bf7b` |
| `Zuanfilm-emulsion-Anima.json` | 24 | 31 | `e694aca78b553c4c37a993090cee4317784e3fc9a5a84be53b296da82b257374` |
| `Zuanfilm-emulsion-Mossfet_V2.json` | 25 | 28 | `61ac775d3e943eeacce43ceb66cab355b4f633cffd35d57e9ce21ec85f549638` |
| `Zuanfilm-emulsion-ZTurbo16.json` | 20 | 20 | `b8a5b7cd17c36a380ada9317a1cdf49fc80ab14bbbada3de0716674f68dfabee` |
| `Zuanfilm-emulsion-ideogram4.json` | 34 | 43 | `13c2ac90c5a8cdfa4d16c47fe90cbda19fd32b2f2186d92dfee25cb71ebb028e` |
| `Zuanfilm_Emulsion-ideogram_4_6.json` | 28 | 34 | `053a9c6bcec588326b203fd57a74182753ce1eb4b8bf9d309a447c253e8c9906` |
| `zuanfilm-emulsion-H3-IMAGE.json` | 39 | 44 | `1a0cdc9e735fd9701820ba2ca65c99a187c77fe94126c40edf07fd72e814f362` |
