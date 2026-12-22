# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Unified Zuanfilm Emulsion grading node."""
from __future__ import annotations

import json
import logging
import math
import re

from ..emulsion.contracts import LCSProfile
from ..emulsion.descriptors import LCS_DESC_TYPE, LCSDescriptor, parse_lcs_descriptor
from ..emulsion.emulsions import FilmEmulsionSelection, list_film_stocks, load_film_stock, resolve_film_stock_id
from ..emulsion.hook import build_post_cfg_hook
from ..emulsion.geometry import GEOMETRIES, resolve_compensation_geometry
from ..emulsion.sharpness import (
    LCSSharpnessProfile,
    QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN,
    QWEN_IMAGE_21_VAE_FINGERPRINT,
)
from ..emulsion.controls import (
    CONTROL_SCALE_VERSION,
    DEFAULT_FILM_STRENGTH_UI,
    MAX_FILM_STRENGTH,
    SUPPORTED_CONTROL_SCALE_VERSIONS,
    resolve_soft_focus_texture,
    resolve_ui_controls,
)
from ..emulsion.report import make_lcs_runtime_report

log = logging.getLogger("Zuanfilm.Emulsion")


_ATLAS_SWITCH_REPORT_SCHEMA = "ZUANFILM_ATLAS_SWITCH_REPORT@1.0.0"


def _normalize_atlas_switch_report(raw_report, descriptor):
    """Validate Atlas Switch provenance against the exact selected LCS_DESC identity."""
    descriptor_identity = {
        "id": getattr(descriptor, "id", None),
        "name": getattr(descriptor, "name", None),
        "category": getattr(descriptor, "category", None),
        "version": getattr(descriptor, "descriptor_version", None),
    }
    if raw_report is None or raw_report == "":
        return {
            "used": False,
            "provenance_status": "switch_report_not_connected",
            "selected_descriptor": descriptor_identity,
            "events": [],
        }
    if isinstance(raw_report, str):
        try:
            report = json.loads(raw_report)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise ValueError(f"Atlas Switch Report is not valid JSON: {exc}") from exc
    elif isinstance(raw_report, dict):
        report = raw_report
    else:
        raise TypeError("Atlas Switch Report must be a JSON STRING emitted by Zuanfilm Atlas Switch.")
    if not isinstance(report, dict) or report.get("schema") != _ATLAS_SWITCH_REPORT_SCHEMA:
        raise ValueError(f"Atlas Switch Report must use {_ATLAS_SWITCH_REPORT_SCHEMA}.")
    if report.get("status") != "success" or report.get("output_contract") != LCS_DESC_TYPE:
        raise ValueError("Atlas Switch Report does not describe a successful LCS_DESC selection.")
    if report.get("pass_through") is not True or report.get("descriptor_mutated") is not False:
        raise ValueError("Atlas Switch Report does not certify an unchanged descriptor pass-through.")
    selected_input = str(report.get("selected_input") or "")
    if not re.fullmatch(r"input_[1-9][0-9]*", selected_input):
        raise ValueError("Atlas Switch Report has an invalid selected input socket key.")
    selected = report.get("selected_descriptor")
    if not isinstance(selected, dict) or selected.get("id") != descriptor_identity["id"]:
        raise ValueError(
            "Atlas Switch Report descriptor ID does not match the LCS_DESC connected to Emulsion. "
            "Connect both outputs from the same Atlas Switch node."
        )
    if selected.get("name") and descriptor_identity["name"] and selected["name"] != descriptor_identity["name"]:
        raise ValueError("Atlas Switch Report descriptor name does not match the connected LCS_DESC.")
    events = report.get("events", [])
    if not isinstance(events, list):
        raise ValueError("Atlas Switch Report events must be a JSON array.")
    return {
        "used": True,
        "provenance_status": "validated_switch_report",
        "switch_schema": report.get("schema"),
        "switch_node": report.get("node"),
        "switch_node_id": report.get("switch_node_id"),
        "selected_atlas_id": report.get("selected_atlas_id"),
        "selected_atlas_label": report.get("selected_source_label"),
        "selected_atlas_node_id": report.get("selected_source_node_id"),
        "selected_atlas_node_type": report.get("selected_source_node_type"),
        "selected_input_socket": selected_input,
        "selected_descriptor": descriptor_identity,
        "connected_input_keys": list(report.get("connected_input_keys") or []),
        "switch_event_sequence": [dict(event) for event in events if isinstance(event, dict)][-100:],
        "switch_passthrough_verified": True,
        "descriptor_mutated": False,
        "output_contract": LCS_DESC_TYPE,
    }


def _has_valid_qwen_negative_soft_gain_record(
    color_profile: LCSProfile,
    sharpness_profile: LCSSharpnessProfile,
    calibration_metadata: dict,
) -> bool:
    """Require a completed, decoder-measured 8x record before the Qwen test gain.

    This authorizes only the experimental visual-validation path. The hook
    still independently requires the live ``QwenImage21`` latent adapter and
    exact matching VAE fingerprints. It does not imply production acceptance.
    """
    if (
        str(getattr(color_profile, "vae_fingerprint", "")) != QWEN_IMAGE_21_VAE_FINGERPRINT
        or str(getattr(sharpness_profile, "vae_fingerprint", "")) != QWEN_IMAGE_21_VAE_FINGERPRINT
    ):
        return False
    sharpness_metadata = calibration_metadata.get("sharpness_profile", {})
    if not isinstance(sharpness_metadata, dict):
        return False
    response = sharpness_metadata.get("negative_soft_focus_response", {})
    if not isinstance(response, dict) or response.get("status") not in {"completed", "cache_hit"}:
        return False
    identity = response.get("identity", {})
    if not isinstance(identity, dict) or identity.get("vae_fingerprint") != QWEN_IMAGE_21_VAE_FINGERPRINT:
        return False
    qwen_sweep = response.get("qwen_gain_sweep", {})
    if not isinstance(qwen_sweep, dict):
        return False
    if (
        qwen_sweep.get("vae_fingerprint") != QWEN_IMAGE_21_VAE_FINGERPRINT
        or float(qwen_sweep.get("configured_runtime_gain", 0.0)) != QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN
        or not bool(qwen_sweep.get("runtime_experiment_enabled", False))
    ):
        return False
    gain_results = qwen_sweep.get("gain_results", {})
    gain_eight = gain_results.get(str(QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN), {}) if isinstance(gain_results, dict) else {}
    expected_strengths = ("-2.5", "-5.0", "-7.5", "-10.0")
    if not isinstance(gain_eight, dict):
        return False
    for strength in expected_strengths:
        measurement = gain_eight.get(strength, {})
        if not isinstance(measurement, dict):
            return False
        safety = measurement.get("decoder_safety_observations", {})
        if (
            measurement.get("status") != "completed"
            or int(measurement.get("valid_probe_count", 0)) < 9
            or not isinstance(safety, dict)
            or safety.get("finite_pixels") is not True
        ):
            return False
        numeric_safety = (
            "maximum_absolute_mean_luminance_shift",
            "maximum_low_clipping_fraction",
            "maximum_high_clipping_fraction",
            "maximum_low_clipping_increase",
            "maximum_high_clipping_increase",
            "maximum_luminance_std_ratio",
        )
        try:
            if not all(math.isfinite(float(safety[key])) for key in numeric_safety):
                return False
        except (KeyError, TypeError, ValueError):
            return False
    return True


class ZuanfilmEmulsion:
    """Single MODEL/VAE entry point for photographic grading and internal calibration orchestration."""

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # The sampler hook and LCS_REPORT hold per-execution mutable state.
        # Force a fresh ModelPatcher clone and report for each queued prompt;
        # otherwise ComfyUI may reuse a prior report object from its node cache.
        return float("NaN")

    @classmethod
    def INPUT_TYPES(cls):
        stocks = [row[2] for row in list_film_stocks()] or ["Kodak Portra 400"]
        default_stock = "Neutral" if "Neutral" in stocks else stocks[0]
        return {
            "required": {
                "model": ("MODEL",),
                "vae": ("VAE",),
                "mode": (["Film Emulsions", "Films Atlas"], {
                    "tooltip": (
                        "Choose the source of the look. Film Emulsions uses the built-in photographic "
                        "emulsion selector. Films Atlas uses the portable LCS_DESC mapping connected to "
                        "the Films Atlas socket; built-in and external Atlas collections are supported. "
                        "These paths are alternatives; they are not blended."
                    ),
                }),
                "film_emulsion": (stocks, {
                    "default": default_stock,
                    "tooltip": (
                        "Select the built-in film-emulsion response. Neutral is an identity reference; "
                        "the named emulsions shape calibrated latent lightness, chroma and optional hue "
                        "behavior. This selector is used in Film Emulsions mode; it does not choose or "
                        "change the connected VAE."
                    ),
                }),
                "film_strength": ("FLOAT", {
                    "default": DEFAULT_FILM_STRENGTH_UI, "min": 0.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Sets the strength of the selected photographic emulsion or cinematic Atlas response in the calibrated latent color space. "
                        "UI 0 is an exact bypass; 50 is the nominal 1.0× response; 100 reaches the shared "
                        "global maximum of 2.0×. The same continuous linear mapping applies in Film Emulsions "
                        "and Films Atlas modes, so every slider movement changes the requested strength. "
                        "Individual profiles may define a lower maximum. Anti-AI, Soft Focus and Texture are separate stages."
                    ),
                }),
                "contrast": ("FLOAT", {
                    "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Adjusts variation in the calibrated latent lightness coordinate after the "
                        "selected stock's tone curve. Negative values compress lightness differences "
                        "toward the per-image mean; positive values expand them. UI 0 = 1.00× (neutral), "
                        "−100 = 0.50× and +100 = 1.50×. This transforms the measured LCS lightness "
                        "component, not RGB pixels or every latent channel independently."
                    ),
                }),
                "exposure": ("FLOAT", {
                    "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Offsets the calibrated latent lightness coordinate after the stock tone curve. "
                        "UI −100…+100 maps to normalized LCS lightness −0.30…+0.30; negative moves "
                        "toward darker tones and positive toward lighter tones. Through ±60 the offset "
                        "is direct. Beyond ±60, a progressively activated calibrated soft toe (negative) "
                        "or highlight shoulder (positive) protects the deepest shadows or brightest "
                        "highlights while leaving the midtones unchanged. UI 0 is neutral."
                    ),
                }),
                "temperature": ("FLOAT", {
                    "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Moves latent chroma along a warm/cool axis measured from this VAE's color anchors. "
                        "Negative values shift cooler (blue/cyan direction); positive values shift warmer "
                        "(red/yellow direction). UI −100…+100 maps to −0.25…+0.25 in normalized LCS "
                        "chroma coordinates. It changes the chromatic component while retaining the "
                        "separate lightness coordinate; it is not a white-balance operation on decoded RGB."
                    ),
                }),
                "tint": ("FLOAT", {
                    "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Moves latent chroma along a VAE-measured green↔magenta axis. Negative values "
                        "move toward green; positive values move toward magenta. UI −100…+100 maps to "
                        "−0.25…+0.25 in normalized LCS chroma coordinates. The axis is orthogonalized "
                        "against Temperature's warm/cool direction to reduce cross-coupling. It acts in "
                        "the calibrated latent color subspace, not on decoded RGB pixels."
                    ),
                }),
                "saturation": ("FLOAT", {
                    "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Scales chroma magnitude in the calibrated latent color subspace around the neutral axis after the selected "
                        "emulsion's own tone-dependent saturation curve. UI 0 = 1.00× (neutral), "
                        "−100 = 0.50× and +100 = 1.50×. The stock's regional chroma response and this "
                        "global multiplier are blended by Film Strength. Hue direction is not rotated by "
                        "this control; use Temperature, Tint or the emulsion's hue response for direction."
                    ),
                }),
                "Soft / Sharp": ("FLOAT", {
                    "default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0,
                    "hidden": True,
                    "tooltip": "Legacy signed value retained invisibly to migrate saved Soft / Sharp workflows into Soft Focus and Texture.",
                }),
                "start_step": ("INT", {
                    "default": 5, "min": 0, "max": 1000, "step": 1,
                    "tooltip": (
                        "First inclusive sampler step at which the post-CFG denoised prediction (x₀) "
                        "may be modified. The active step is resolved from the sampler's sigma schedule; "
                        "the node passes through unchanged when the schedule cannot be identified."
                    ),
                }),
                "end_step": ("INT", {
                    "default": 6, "min": 0, "max": 1000, "step": 1,
                    "tooltip": (
                        "Last inclusive sampler step at which the post-CFG denoised prediction (x₀) "
                        "may be modified. Each selected callback applies the full configured response; "
                        "the effect is not divided by the number of selected steps, so interventions "
                        "can accumulate along the denoising trajectory. Must be greater than or equal "
                        "to Start Step."
                    ),
                }),
                # Deprecated compatibility widgets remain hidden so existing
                # workflow widget order is preserved. Anti-AI is authoritative.
                "ai_source_compensation": ("BOOLEAN", {
                    "default": True,
                    "hidden": True,
                    "tooltip": "Deprecated workflow compatibility value; use Anti-AI = 0 to bypass source compensation.",
                }),
                "ai_compensation_geometry": ([
                    "1x1_stride1", "nonoverlap_2x2", "overlap_2x2_stride1",
                    "3x3_stride3", "3x3_stride2", "3x3_stride1", "4x4_stride2",
                ], {
                    "default": "1x1_stride1",
                    "hidden": True,
                    "tooltip": "Deprecated workflow compatibility value; use antiAI_space to choose compensation patch geometry.",
                }),
                "Anti-AI": ("FLOAT", {
                    "default": 100.0, "min": 0.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Controls the strength of the calibrated source-normalization correction applied "
                        "to denoised latents before the selected film response. UI 0 is an exact bypass; "
                        "100 applies the full measured correction; intermediate values linearly blend "
                        "the correction delta. The correction acts only in the VAE-calibrated three-axis "
                        "LCS color subspace and preserves the orthogonal latent residual. It is separate "
                        "from Film Strength, Soft Focus and Texture."
                    ),
                }),
                "antiAI_space": ([item.label for item in GEOMETRIES], {
                    "default": "1×1 / stride 1",
                    "tooltip": (
                        "Selects the spatial window geometry used only by Anti-AI source compensation. "
                        "Patch size chooses the matching VAE-calibrated subspace (1×1 through 4×4 latent "
                        "cells); stride sets the distance between windows. A smaller stride than patch "
                        "size creates overlap, whose correction deltas are coverage-normalized before "
                        "being added to the untouched latent. This does not change the fixed 2×2 film "
                        "transform geometry or Soft Focus/Texture profile. Default: 1×1 / stride 1."
                    ),
                }),
                "control_scale_version": ("INT", {"default": CONTROL_SCALE_VERSION, "min": 1, "max": CONTROL_SCALE_VERSION, "hidden": True}),
                # Hidden compatibility widget: old saved workflows may still
                # serialize the former visible `brightness` input by name.
                "brightness": ("FLOAT", {"default": 0.0, "min": -100.0, "max": 100.0, "step": 1.0, "hidden": True}),
                "cache_mode": (["use_cache", "recalibrate"], {
                    "default": "use_cache",
                    "tooltip": (
                        "Shared policy for the VAE color profile and any required detail profiles. "
                        "use_cache reuses valid fingerprint-matched artifacts and creates missing or invalid "
                        "ones. recalibrate rebuilds the color profile and all dependent calibration stages "
                        "requested by Soft Focus and/or Texture. Detail calibration is skipped when both are 0."
                    ),
                }),
                # New controls are appended after the original widget sequence.
                # This preserves positional values in saved ComfyUI workflows.
                "Soft Focus": ("FLOAT", {
                    "default": 0.0, "min": 0.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Controls the calibrated negative Soft Focus response independently of Texture. "
                        "UI 0 is an exact bypass; 100 reaches the existing maximum internal displacement "
                        "strength of 10. The operation displaces the denoised latent along this exact VAE's "
                        "measured soft-focus frequency direction, then applies its separate decoder-measured "
                        "lightness compensation across shadow, midtone and highlight regions when available. "
                        "It does not blur decoded RGB pixels or add grain. A nonzero value requires the "
                        "shared LCS_SHARPNESS_PROFILE and, when available, its negative Soft Focus response "
                        "sidecar for the connected VAE. It can be active together with Texture."
                    ),
                }),
                "Texture": ("FLOAT", {
                    "default": 0.0, "min": 0.0, "max": 100.0, "step": 1.0,
                    "tooltip": (
                        "Enhances existing latent detail independently of Soft Focus. UI 0 is an exact "
                        "bypass; 100 reaches the existing maximum internal Texture strength of 5. The "
                        "calibrated response separates microtexture, fine-detail and medium-structure "
                        "frequency bands, projects their detail into this VAE's measured latent color "
                        "subspace, and modulates the bands with a coherent spatial gain field. The field "
                        "modulates existing detail only: it does not inject random noise, synthesize grain, "
                        "or recreate missing information. A nonzero value requires the shared "
                        "LCS_SHARPNESS_PROFILE for the connected VAE. It can be active together with Soft Focus."
                    ),
                }),
            },
            "optional": {
                "Films Atlas": (LCS_DESC_TYPE, {
                    "tooltip": (
                        "Connect a built-in Atlas collection node, an external source, or the Film Atlas output from "
                        "Zuanfilm Atlas Switch. The switch needs only this one descriptor connection; its selection "
                        "and connection events are written to the ComfyUI terminal log. Set Mode to Films Atlas."
                    ),
                }),
            },
        }

    RETURN_TYPES = ("MODEL", "STRING")
    RETURN_NAMES = ("model", "report")
    FUNCTION = "apply"
    CATEGORY = "Zuanfilm/Emulsion/Grade"
    DESCRIPTION = (
        "Analog character. Digital precision. Built for the AI age. Zuanfilm Emulsion is a VAE-calibrated photographic color-response node. "
        "Neutral applies no emulsion response, allowing Contrast, Exposure, Temperature, Tint and Saturation "
        "to work as manual controls. Anti-AI is an independent source-normalization correction controlled "
        "by its continuous strength and the VAE-calibrated antiAI_space geometry. Connect the same VAE "
        "used by the MODEL workflow; the node internally selects the VAE calibration protocol by exact fingerprint, "
        "loads or generates the composite color profile, and lazily calibrates Soft Focus and/or Texture when either "
        "control is nonzero. Calibration is managed by this unified node; no external calibration-profile socket is exposed. "
        "unified node. Choose a bundled Film Emulsion or connect an LCS_DESC mapping from an Atlas through "
        "the Films Atlas input in Films Atlas mode. The report STRING output is a configuration-time JSON "
        "snapshot; optional local JSON persistence is disabled unless explicitly enabled by the user."
    )

    VAE_CALIBRATION_SETTINGS = {"sample_count": 192, "image_size": 256, "batch_size": 4}
    SHARPNESS_CALIBRATION_SETTINGS = {"image_size": 256, "batch_size": 4}

    @classmethod
    def _calibrate_profiles(
        cls, vae, cache_mode: str, *, sharpness_required: bool,
        negative_soft_focus_required: bool = False,
    ):
        """Run fingerprint-routed VAE calibration and dependent detail services internally.

        Protocol selection, including the supervised semantic-hue route for an
        evidence-backed exact VAE fingerprint, is owned by the calibration service.
        The public grading node never accepts an externally supplied LCS_PROFILE.
        """
        from ..emulsion.vae_calibration_service import ZuanfilmVaeCalibration
        from ..emulsion.detail_calibration_service import ZuanfilmDetailCalibrationService

        log.info(
            "[Zuanfilm.Emulsion][calibration][orchestration] START vae=%s cache_mode=%s "
            "sharpness_required=%s negative_soft_focus_response_required=%s.",
            f"{type(vae).__module__}.{type(vae).__qualname__}", cache_mode,
            sharpness_required, negative_soft_focus_required,
        )
        profile, vae_metadata = ZuanfilmVaeCalibration.calibrate_profile(
            vae,
            **cls.VAE_CALIBRATION_SETTINGS,
            cache_mode=cache_mode,
        )
        if sharpness_required:
            sharpness_profile, sharpness_metadata = ZuanfilmDetailCalibrationService.calibrate_profile(
                vae,
                profile,
                **cls.SHARPNESS_CALIBRATION_SETTINGS,
                cache_mode=cache_mode,
                negative_soft_focus_required=negative_soft_focus_required,
            )
        else:
            sharpness_profile = None
            sharpness_metadata = {
                "status": "deferred_zero_strength",
                "cache_mode": cache_mode,
            "reason": "Soft Focus and Texture are both zero; the shared detail profile is deferred until required.",
            }
        response_metadata = sharpness_metadata.get("negative_soft_focus_response", {})
        log.info(
            "[Zuanfilm.Emulsion][calibration][orchestration] COMPLETE vae_profile_status=%s "
            "sharpness_profile_status=%s sharpness_profile_available=%s "
            "negative_soft_focus_response_status=%s.",
            vae_metadata.get("status"), sharpness_metadata.get("status"),
            sharpness_profile is not None, response_metadata.get("status", "not_requested"),
        )
        return profile, sharpness_profile, {
            "cache_mode": cache_mode,
            "vae_profile": vae_metadata,
            "sharpness_profile": sharpness_metadata,
        }

    def apply(
        self,
        model,
        vae,
        mode="Film Emulsions",
        film_emulsion="Neutral",
        film_strength=DEFAULT_FILM_STRENGTH_UI,
        contrast=0.0,
        exposure=0.0,
        temperature=0.0,
        tint=0.0,
        saturation=0.0,
        soft_focus=0.0,
        texture=0.0,
        start_step=5,
        end_step=6,
        films_atlas=None,
        atlas_switch_report=None,
        ai_source_compensation=True,
        ai_compensation_geometry="nonoverlap_2x2",
        brightness=None,
        soft_sharp=None,
        **kwargs,
    ):
        # The public ComfyUI names use Film Emulsion / Films Atlas / Anti-AI.
        # Retain old direct-call and serialized-workflow aliases so existing
        # Python integrations and saved graphs continue to load unchanged.
        legacy_film_emulsion = kwargs.pop("film_stock", None)
        if legacy_film_emulsion is not None:
            if film_emulsion != "Neutral":
                raise TypeError("Specify only one of film_emulsion or its legacy alias film_stock.")
            film_emulsion = legacy_film_emulsion
        public_atlas = kwargs.pop("Films Atlas", None)
        legacy_atlas_values = [
            value for value in (kwargs.pop("atlas_film", None), kwargs.pop("lcs_desc", None), kwargs.pop("films_atlas", None))
            if value is not None
        ]
        if public_atlas is not None:
            if films_atlas is not None or legacy_atlas_values:
                raise TypeError("Specify only one Films Atlas input or legacy Atlas alias.")
            films_atlas = public_atlas
        elif legacy_atlas_values:
            if films_atlas is not None or len(legacy_atlas_values) > 1:
                raise TypeError("Specify only one of films_atlas, atlas_film or lcs_desc.")
            films_atlas = legacy_atlas_values[0]
        # Semantic-hue calibration is an internal fingerprint-routed protocol.
        # Reject stale/direct profile injection instead of silently accepting it;
        # no such socket is part of the public ComfyUI node contract.
        supplied_semantic_profile = kwargs.pop("Semantic Hue Calibration", None)
        supplied_semantic_profile = kwargs.pop("semantic_hue_profile", supplied_semantic_profile)
        if supplied_semantic_profile is not None:
            raise TypeError(
                "External semantic-hue LCS_PROFILE injection is not supported by the public node. "
                "Connect the exact workflow VAE; Emulsion selects and runs calibration internally."
            )
        legacy_switch_report = kwargs.pop("Atlas Switch Report", None)
        if legacy_switch_report is not None:
            if atlas_switch_report is not None:
                raise TypeError("Specify only one of atlas_switch_report or Atlas Switch Report.")
            atlas_switch_report = legacy_switch_report

        anti_ai_lcs = kwargs.pop("Anti-AI", None)
        legacy_anti_ai = kwargs.pop("Anti-AI LCS", None)
        if anti_ai_lcs is None:
            anti_ai_lcs = 100.0 if legacy_anti_ai is None else legacy_anti_ai
        lcs_vae_space = kwargs.pop("antiAI_space", None)
        legacy_space = kwargs.pop("LCS VAE Space", None)
        if lcs_vae_space is None:
            lcs_vae_space = legacy_space
        # Deprecated switch/geometry fields remain accepted only for workflow
        # compatibility; Anti-AI is the authoritative continuous intensity.
        control_scale_version = int(kwargs.pop("control_scale_version", CONTROL_SCALE_VERSION))
        cache_mode = str(kwargs.pop("cache_mode", "use_cache"))
        # Accept the former signed control and migrate its value into the
        # corresponding independent non-negative control. The legacy mapping
        # preserves the exact asymmetric internal endpoints: -10 for Soft
        # Focus and +5 for Texture.
        legacy_soft_sharp = kwargs.pop("Soft / Sharp", None)
        if legacy_soft_sharp is None:
            legacy_soft_sharp = kwargs.pop("soft_sharp", soft_sharp)
        legacy_sharpness = kwargs.pop("sharpness", None)
        if legacy_soft_sharp is None and legacy_sharpness is not None:
            legacy_soft_sharp = legacy_sharpness
        soft_focus = kwargs.pop("Soft Focus", soft_focus)
        texture = kwargs.pop("Texture", texture)
        if legacy_soft_sharp is not None and abs(float(legacy_soft_sharp)) > 1e-12:
            if float(soft_focus) != 0.0 or float(texture) != 0.0:
                raise TypeError("Specify the legacy Soft / Sharp control or the new Soft Focus/Texture controls, not both.")
            legacy_value = float(legacy_soft_sharp)
            if legacy_value < 0.0:
                soft_focus = abs(legacy_value)
            else:
                texture = legacy_value
        if brightness is not None and abs(float(exposure)) <= 1e-12:
            exposure = brightness
        if kwargs:
            unknown = ", ".join(sorted(kwargs))
            raise TypeError(f"Unexpected Zuanfilm Emulsion input(s): {unknown}.")
        if cache_mode not in ("use_cache", "recalibrate"):
            raise ValueError("Cache Mode must be 'use_cache' or 'recalibrate'.")

        mode = str(mode)
        # Preserve saved workflows that still contain the former visible label.
        if mode == "Film Stock":
            mode = "Film Emulsions"
        elif mode in {"Atlas Films", "LCS Descriptor"}:
            mode = "Films Atlas"
        start_step, end_step = int(start_step), int(end_step)
        if control_scale_version not in SUPPORTED_CONTROL_SCALE_VERSIONS:
            raise ValueError(
                f"Unsupported LCS control scale version {control_scale_version}; "
                f"supported versions are {SUPPORTED_CONTROL_SCALE_VERSIONS}."
            )
        ui_controls = {
            "film_strength": float(film_strength),
            "contrast": float(contrast),
            "exposure": float(exposure),
            "temperature": float(temperature),
            "tint": float(tint),
            "saturation": float(saturation),
            "soft_focus": float(soft_focus),
            "texture": float(texture),
            "anti_ai_lcs": float(anti_ai_lcs),
        }
        # The signed grading controls retain their existing v3 mapping. The
        # new non-negative Soft Focus and Texture sliders use independent
        # 0..100 mappings to their established, asymmetric internal ranges.
        resolved = resolve_ui_controls(
            film_strength=ui_controls["film_strength"],
            contrast=ui_controls["contrast"],
            exposure=ui_controls["exposure"],
            temperature=ui_controls["temperature"],
            tint=ui_controls["tint"],
            saturation=ui_controls["saturation"],
            sharpness=0.0,
            anti_ai_lcs=ui_controls["anti_ai_lcs"],
            control_scale_version=control_scale_version,
        )
        film_strength = resolved["film_strength"]
        contrast, exposure, saturation = resolved["contrast"], resolved["exposure"], resolved["saturation"]
        temperature, tint = resolved["temperature"], resolved["tint"]
        detail_strengths = resolve_soft_focus_texture(
            soft_focus=ui_controls["soft_focus"],
            texture=ui_controls["texture"],
        )
        soft_focus_strength = detail_strengths["soft_focus"]
        texture_strength = detail_strengths["texture"]
        detail_active = soft_focus_strength > 0.0 or texture_strength > 0.0
        geometry_value = ai_compensation_geometry if lcs_vae_space is None else lcs_vae_space
        geometry = resolve_compensation_geometry(geometry_value)
        ai_source_compensation_strength = resolved["anti_ai_lcs"]
        compensation_active = ai_source_compensation_strength > 0.0
        if start_step < 0 or end_step < start_step:
            raise ValueError("Sampling window must satisfy 0 <= start_step <= end_step.")
        if not 0.0 <= film_strength <= MAX_FILM_STRENGTH:
            raise ValueError(f"Film Strength must be within [0, {MAX_FILM_STRENGTH:g}].")
        if not 0.0 <= contrast <= 3.0 or not -1.0 <= exposure <= 1.0 or not 0.0 <= saturation <= 3.0:
            raise ValueError("Contrast, Exposure or Saturation is outside its supported range.")
        if not -1.0 <= temperature <= 1.0 or not -1.0 <= tint <= 1.0:
            raise ValueError("Temperature and Tint must be within [-1, 1].")
        if not 0.0 <= soft_focus_strength <= 10.0:
            raise ValueError("Soft Focus strength must be within [0, 10].")
        if not 0.0 <= texture_strength <= 5.0:
            raise ValueError("Texture strength must be within [0, 5].")
        emulsion = None
        if mode == "Film Emulsions":
            preset = load_film_stock(resolve_film_stock_id(film_emulsion))
            emulsion = FilmEmulsionSelection(preset=preset, strength=film_strength)
            emulsion.validate()
            film_active = film_strength > 0.0 and not (
                abs(contrast - 1.0) <= 1e-8
                and abs(exposure) <= 1e-8
                and abs(saturation - 1.0) <= 1e-8
                and abs(temperature) <= 1e-8
                and abs(tint) <= 1e-8
                and not compensation_active
                and abs(float(preset.parameters["temperature"])) <= 1e-8
                and abs(float(preset.global_tint)) <= 1e-8
                and preset.tone_response.is_identity
                and preset.saturation_response.is_identity
                and (
                    preset.hue_response is None
                    or not preset.hue_response.enabled
                    or preset.hue_response.is_identity
                )
            )
        elif mode == "Films Atlas":
            if isinstance(films_atlas, dict):
                # Structural interoperability: independent Atlas nodes can emit
                # the public mapping without importing Zuanfilm.Emulsion's internal class.
                descriptor = parse_lcs_descriptor(films_atlas)
            elif isinstance(films_atlas, LCSDescriptor):
                descriptor = films_atlas
                descriptor.validate()
            else:
                raise TypeError(
                    "Connect a JSON-compatible LCS_DESC mapping from an independent Atlas node "
                    "to films_atlas when Mode is 'Films Atlas'."
                )
            preset = descriptor.to_film_stock_preset()
            emulsion = FilmEmulsionSelection(preset=preset, strength=film_strength)
            emulsion.validate()
            film_active = film_strength > 0.0 and not (
                abs(contrast - 1.0) <= 1e-8
                and abs(exposure) <= 1e-8
                and abs(saturation - 1.0) <= 1e-8
                and abs(temperature) <= 1e-8
                and abs(tint) <= 1e-8
                and not compensation_active
                and abs(float(preset.parameters["temperature"])) <= 1e-8
                and abs(float(preset.global_tint)) <= 1e-8
                and preset.tone_response.is_identity
                and preset.saturation_response.is_identity
                and (preset.hue_response is None or not preset.hue_response.enabled or preset.hue_response.is_identity)
            )
        else:
            raise ValueError(f"Unsupported Zuanfilm Emulsion mode: {mode!r}. Choose Film Emulsions or Films Atlas.")

        if atlas_switch_report is not None and mode != "Films Atlas":
            raise ValueError("Legacy Atlas Switch Report metadata can only be supplied in Films Atlas mode.")
        # New workflows use one LCS_DESC wire only. Atlas Switch emits detailed
        # provenance as a structured terminal log record; this deprecated
        # parser remains solely for direct Python integrations / old callers.
        atlas_switch_metadata = (
            _normalize_atlas_switch_report(atlas_switch_report, descriptor)
            if atlas_switch_report is not None and mode == "Films Atlas" else None
        )

        # Calibration orchestration is internal to the public Zuanfilm Emulsion node.
        # The exact VAE fingerprint selects the appropriate production protocol.
        profile, sharpness_profile, calibration_metadata = self._calibrate_profiles(
            vae,
            cache_mode,
            sharpness_required=detail_active,
            negative_soft_focus_required=(soft_focus_strength > 0.0),
        )
        if not isinstance(profile, LCSProfile):
            raise TypeError("Internal VAE calibration did not return an LCS_PROFILE.")
        profile.validate()
        negative_soft_focus_gain_authorized = False
        if detail_active:
            if not isinstance(sharpness_profile, LCSSharpnessProfile):
                raise TypeError("Internal detail calibration did not return an LCS_SHARPNESS_PROFILE.")
            sharpness_profile.validate(profile)
            if soft_focus_strength > 0.0:
                negative_soft_focus_gain_authorized = _has_valid_qwen_negative_soft_gain_record(
                    profile, sharpness_profile, calibration_metadata
                )
                if negative_soft_focus_gain_authorized:
                    log.warning(
                        "[Zuanfilm.Emulsion][runtime][negative_soft_focus_gain] QWEN_8X_RESPONSE_RECORD_AUTHORIZED "
                        "vae_fingerprint=%s gain=%.2fx scope=experimental_visual_validation_only.",
                        profile.vae_fingerprint,
                        QWEN_IMAGE_21_NEGATIVE_SOFT_GAIN,
                    )
            sharpness_summary = sharpness_profile.summary()
            if soft_focus_strength > 0.0:
                tonal = sharpness_profile.tonal_compensation
                tonal_summary = sharpness_summary["tonal_compensation"]
                coefficients = tonal.coefficients
                active_bins = int((coefficients.abs() > 1e-8).sum().item())
                target_bins = int(tonal.target_mask.sum().item())
                total_bins = int(tonal.target_mask.numel())
                shadow_bins = sum(value <= 0.22 for value in tonal.tone_positions)
                highlight_bins = sum(value >= 0.70 for value in tonal.tone_positions)
                if tonal.state in {"decoder_verified", "bounded_partial"}:
                    log.info(
                        "[Zuanfilm.Emulsion][runtime][tonal_compensation] ENABLED state=%s strength=%.4f "
                        "schema=%s lookup_policy=%s calibrated_strengths=%s "
                        "application=uniform_per_source_frame active_bins=%d/%d "
                        "target_bins=%d/%d shadow_knots=%d highlight_knots=%d "
                        "sample_count=%d calibration_status=%s reason=%s.",
                        tonal.state, -soft_focus_strength, tonal.profile_schema,
                        tonal_summary.get("runtime_lookup_policy", "legacy_unmasked"),
                        tuple(float(value) for value in tonal.soft_strengths), active_bins, total_bins,
                        target_bins, total_bins, shadow_bins, highlight_bins, tonal.sample_count,
                        tonal.diagnostics.status, tonal.diagnostics.reason or "none",
                    )
                elif tonal.state == "estimated_geometry_fallback":
                    log.warning(
                        "[Zuanfilm.Emulsion][runtime][tonal_compensation] ESTIMATED_GEOMETRY_FALLBACK "
                        "strength=%.4f application=uniform_per_source_frame max_tone_correction=%.5f "
                        "decoder_verified=false calibration_status=%s reason=%s. "
                        "The spatially uniform correction is limited to the measured latent LCS coordinate drift.",
                        -soft_focus_strength, 0.005, tonal.diagnostics.status,
                        tonal.diagnostics.reason or "decoder measurements unavailable",
                    )
                else:
                    log.warning(
                        "[Zuanfilm.Emulsion][runtime][tonal_compensation] UNAVAILABLE strength=%.4f "
                        "calibration_status=%s reason=%s. Original Soft response remains active.",
                        -soft_focus_strength, tonal.diagnostics.status,
                        tonal.diagnostics.reason or "tonal profile was not calibrated",
                    )
            if texture_strength > 0.0:
                micro_diag = sharpness_summary["microdetail_reconstruction"]["diagnostics"]
                log.info(
                    "[Zuanfilm.Emulsion][runtime][texture] strength=%.4f microdetail_calibration_available=%s "
                    "confidence=%.4f samples=%d calibration_status=%s reason=%s.",
                    texture_strength, sharpness_profile.microdetail_reconstruction_available,
                    sharpness_profile.microdetail_reconstruction_confidence,
                    sharpness_profile.microdetail_reconstruction_samples,
                    micro_diag.get("status", "unknown"), micro_diag.get("reason", "none"),
                )

        compensation_effective = bool(
            emulsion is not None and compensation_active and film_strength > 0.0
        )
        # Geometry-specific basis resolution is intentionally left to the sampler
        # hook so the runtime can validate the selected basis against the actual latent.

        report_film_stock = (
            film_emulsion if mode == "Film Emulsions"
            else descriptor.id
        )
        report = make_lcs_runtime_report(
            profile=profile,
            mode=mode,
            film_stock=report_film_stock,
            film_strength=film_strength,
            effective_film_strength=(emulsion.effective_strength if emulsion is not None else film_strength),
            film_strength_ceiling=(
                min(float(preset.max_strength), MAX_FILM_STRENGTH)
                if emulsion is not None else MAX_FILM_STRENGTH
            ),
            contrast=contrast,
            exposure=exposure,
            saturation=saturation,
            temperature=temperature,
            tint=tint,
            sharpness=(
                -soft_focus_strength if soft_focus_strength > 0.0 and texture_strength == 0.0
                else texture_strength if texture_strength > 0.0 and soft_focus_strength == 0.0
                else 0.0
            ),
            sharpness_profile=sharpness_profile,
            soft_focus=soft_focus_strength,
            texture=texture_strength,
            start_step=start_step,
            end_step=end_step,
            geometry=geometry,
            anti_ai_lcs_strength=ai_source_compensation_strength,
            compensation_active=compensation_effective,
            emulsion_active=emulsion is not None and film_active,
            model=model,
            vae=vae,
            ui_controls=ui_controls,
            control_scale_version=control_scale_version,
            cache_mode=cache_mode,
            calibration_metadata=calibration_metadata,
            negative_soft_focus_gain_authorized=negative_soft_focus_gain_authorized,
        )
        if atlas_switch_metadata is not None:
            report.set_atlas_switch_report(atlas_switch_metadata)
        # The STRING socket is evaluated before KSampler; preserve that immutable
        # configuration snapshot and reserve a second file for terminal callback data.
        report.configure_artifacts()
        active_sharpness_profile = sharpness_profile if detail_active else None

        if not film_active and not detail_active:
            report.set_status(
                "bypassed" if ai_source_compensation_strength == 0.0 else "passthrough",
                runtime_status="bypassed",
            )
            report.finalize()
            return (model, report.to_json())
        try:
            if not callable(getattr(model, "clone", None)):
                raise TypeError("The connected MODEL does not expose clone(); expected a ComfyUI ModelPatcher.")
            patched_model = model.clone()
            set_hook = getattr(patched_model, "set_model_sampler_post_cfg_function", None)
            if not callable(set_hook):
                raise RuntimeError(
                    "This ComfyUI MODEL does not expose set_model_sampler_post_cfg_function(). "
                    "Update ComfyUI to a build with the post-CFG sampler hook API."
                )
        except Exception as exc:
            report.record_error(step_index=None, stage="sampler_hook_registration", error=exc)
            report.finalize(reason="sampler_hook_registration_error")
            raise

        try:
            hook = build_post_cfg_hook(
                profile=profile,
                start_step=start_step,
                end_step=end_step,
                film_emulsion=emulsion,
                film_contrast=contrast,
                film_exposure=exposure,
                film_saturation=saturation,
                film_temperature=temperature,
                film_tint=tint,
                sharpness_profile=active_sharpness_profile,
                soft_focus_strength=soft_focus_strength,
                texture_strength=texture_strength,
                film_ai_source_compensation_geometry=geometry.key,
                film_ai_source_compensation_strength=ai_source_compensation_strength,
                film_ai_source_compensation=(compensation_effective if emulsion is not None else False),
                lcs_report=report,
                negative_soft_focus_gain_authorized=negative_soft_focus_gain_authorized,
            )
            set_hook(hook)
        except Exception as exc:
            report.record_error(step_index=None, stage="sampler_hook_registration", error=exc)
            report.finalize(reason="sampler_hook_registration_error")
            raise
        log.info(
            "[Zuanfilm.Emulsion] Applied unified mode=%s emulsion=%s temperature=%.3f tint=%.3f anti_ai_lcs_strength=%.2f compensation_geometry=%s soft_focus=%.2f texture=%.2f cache_mode=%s step_window=%d..%d.",
            mode,
            (film_emulsion if mode == "Film Emulsions" else descriptor.id),
            temperature,
            tint,
            ai_source_compensation_strength if emulsion is not None else 0.0,
            geometry.key,
            soft_focus_strength, texture_strength, cache_mode, start_step, end_step,
        )
        return (patched_model, report.to_json())
