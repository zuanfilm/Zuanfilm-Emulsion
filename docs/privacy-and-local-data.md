# Privacy and local data

Zuanfilm Emulsion is designed to keep calibration and execution data on the local ComfyUI installation. The public Python package does not implement telemetry, report upload, or automatic transmission of calibration artifacts. The node frontend currently requests the Orbitron stylesheet from Google Fonts for its decorative header when the UI loads; this ordinary third-party font request exposes standard request metadata (such as IP address and browser headers) to Google Fonts, but it does not send prompts, images, latent tensors, calibration profiles, or execution reports.

## What is written automatically

### VAE calibration cache

Production calibration profiles are generated and cached locally because later runs need to reuse measured VAE-specific profiles without repeating calibration. The cache is stored beneath the custom-node installation:

```text
ComfyUI/custom_nodes/Zuanfilm-Emulsion/data/cache/
```

The cache contains fingerprint-scoped `.safetensors` profile artifacts and, when Soft Focus response calibration is requested, a JSON measurement sidecar. These are calibration outputs, not source images, prompts, generated images, or uploaded reports. Keep the cache between updates if you want warm-cache reuse. The `data/cache/` directory is excluded from source/package manifests and should not be committed.

### Frontend font request

The decorative Orbitron wordmark uses the Google Fonts CSS endpoint. If you prefer a network-free interface, block `fonts.googleapis.com` / `fonts.gstatic.com`; the frontend falls back to local system fonts. No workflow content is sent as part of this font request.

### ComfyUI terminal logging

The node writes operational status and error messages to the ComfyUI console/log as normal application diagnostics. Logs can include VAE fingerprint identifiers, tensor dimensions, cache file names, stage timings, and error messages. They are controlled by the host's logging configuration and are not transmitted by this package.

## JSON execution reports are opt-in

The `report` STRING output is an in-memory configuration/calibration snapshot. It does not write a file by itself. Automatic JSON persistence is **disabled by default**.

To explicitly enable local JSON report files, set this environment variable before starting ComfyUI:

**Windows PowerShell (current session):**

```powershell
$env:ZUANFILM_EMULSION_WRITE_REPORTS = "1"
```

**Windows Command Prompt (current session):**

```bat
set ZUANFILM_EMULSION_WRITE_REPORTS=1
```

**Linux/macOS:**

```bash
export ZUANFILM_EMULSION_WRITE_REPORTS=1
```

When enabled, the node writes a configuration snapshot before sampling and a final runtime report after the terminal post-CFG callback beneath:

```text
ComfyUI/output/ZuanfilmEmulsion/reports/
```

This default is resolved as an existing `output/` directory beneath the process working directory (the usual ComfyUI launch directory). To choose a different location, set `ZUANFILM_EMULSION_REPORT_DIR` before starting ComfyUI. For example:

```powershell
$env:ZUANFILM_EMULSION_REPORT_DIR = "D:\EmulsionReports"
```

```bash
export ZUANFILM_EMULSION_REPORT_DIR="$HOME/EmulsionReports"
```

The report writer uses only this explicit path or the existing working-directory `output/` folder; it does not import ComfyUI Python utility modules to resolve paths.

The report includes model/VAE identity metadata, latent shapes and dtypes, selected controls, calibration diagnostics, callback/step status, finite checks, timing data, and errors. It does not serialize the latent tensor values, source image pixels, generated image pixels, or prompt text. The files remain local; the package contains no code to upload them.

To return to the default no-file behavior, unset the variable or set it to `0`, then restart ComfyUI:

```powershell
Remove-Item Env:ZUANFILM_EMULSION_WRITE_REPORTS -ErrorAction SilentlyContinue
```

```bash
unset ZUANFILM_EMULSION_WRITE_REPORTS
```

The setting is read when the report is configured, so changing it after a generation has started does not enable persistence for that run.

## Research and development material

Cross-VAE evaluation tools, experimental stimulus comparisons, research reports, host-validation logs, and development fixtures are maintained separately in the maintainer workspace. They are not included in the public GitHub source or wheel. The public production package contains only the deterministic stimulus builder required by its supported calibration protocols.

## Inspecting or deleting local data

You can inspect `data/cache/` and the configured report directory (by default `ComfyUI/output/ZuanfilmEmulsion/reports/` when launched from the ComfyUI root) directly. Removing calibration cache files forces the affected profiles to be measured again; removing optional report files does not affect calibration or image generation.
