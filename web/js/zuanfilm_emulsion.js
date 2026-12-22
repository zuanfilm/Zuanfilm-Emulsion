// SPDX-FileCopyrightText: 2026 Zuanfilm
// SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
// No license is granted to Anthropic, PBC or its Affiliates.
// Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

import { app } from "../../scripts/app.js";
import { installZuanfilmHoverTips } from "./zuanfilm_hover_tips.js";
import {
  EMULSION_LANGUAGES,
  getEmulsionMessages,
  loadEmulsionLanguage,
  normalizeEmulsionLanguage,
  saveEmulsionLanguage,
  emulsionOptionLabel,
} from "./zuanfilm_emulsion_i18n.js";

const NODE_TYPE = "ZuanfilmEmulsion";
const TOP_COLOR_MOVIE_FILMS_NODE_TYPE = "ZuanfilmTopColorMovieFilms";
const NINETIES_MOVIE_FILMS_NODE_TYPE = "ZuanfilmNinetiesMovieFilms";
const TOP_HORROR_MOVIES_NODE_TYPE = "ZuanfilmTopHorrorMovies";
const TOP_ACTION_MOVIES_NODE_TYPE = "ZuanfilmTopActionMovies";
const SCI_FI_MOVIES_NODE_TYPE = "ZuanfilmSciFiMovies";
const ACTIVE_EMULSION_NODES = new Set();
const MOVIE_ATLAS_NODE_TYPES = new Set([
  TOP_COLOR_MOVIE_FILMS_NODE_TYPE,
  NINETIES_MOVIE_FILMS_NODE_TYPE,
  TOP_HORROR_MOVIES_NODE_TYPE,
  TOP_ACTION_MOVIES_NODE_TYPE,
  SCI_FI_MOVIES_NODE_TYPE,
]);
const LEGACY_TO_SPACE = {
  "1x1_stride1": "1×1 / stride 1",
  nonoverlap_2x2: "Legacy 2×2 / stride 2",
  overlap_2x2_stride1: "2×2 / stride 1",
  "3x3_stride3": "3×3 / stride 3",
  "3x3_stride2": "3×3 / stride 2",
  "3x3_stride1": "3×3 / stride 1",
  "4x4_stride2": "4×4 / stride 2",
};
const SPACE_TO_LEGACY = Object.fromEntries(
  Object.entries(LEGACY_TO_SPACE).map(([key, label]) => [label, key]),
);

function widgetByName(node, name) {
  return (node.widgets ?? []).find((widget) => widget.name === name);
}

// Primary selector rows use an inverted high-contrast palette so the two
// choices that determine the grading source are immediately recognizable.
// The selected widget keeps its native ComboWidget interaction and value;
// only its canvas drawing colors are overridden for the duration of a draw.
const INVERTED_SELECTOR_PALETTE = Object.freeze({
  background_color: "#FFFFFF",
  outline_color: "#D2D7DE",
  text_color: "#111418",
  secondary_text_color: "#20252B",
  disabledTextColor: "#747B84",
});

function drawInvertedSelectorRow(ctx, node, width, y, height, lowQuality = false) {
  const palette = INVERTED_SELECTOR_PALETTE;
  const rowWidth = Number.isFinite(Number(width)) ? Number(width) : (Number(node?.size?.[0]) || 0);
  const rowHeight = Number.isFinite(Number(height)) && Number(height) > 0
    ? Number(height)
    : (Number(this.height) || 20);
  const top = Number.isFinite(Number(y)) ? Number(y) : (Number(this.y ?? this.last_y) || 0);
  const left = 15;
  const right = Math.max(left, rowWidth - 15);
  const centerY = top + rowHeight * 0.52;
  const label = String(this.label || this.localized_name || this.displayName || this.name || "");

  let displayValue;
  try {
    displayValue = this._displayValue;
  } catch (_) {
    displayValue = undefined;
  }
  if (displayValue == null || displayValue === "") {
    const getOptionLabel = this.options?.getOptionLabel;
    if (typeof getOptionLabel === "function") {
      try { displayValue = getOptionLabel(String(this.value ?? "")); }
      catch (_) { displayValue = this.value; }
    } else {
      displayValue = this.value;
    }
  }

  ctx.save();
  ctx.fillStyle = palette.background_color;
  ctx.strokeStyle = palette.outline_color;
  ctx.lineWidth = 1;
  ctx.beginPath();
  if (!lowQuality && typeof ctx.roundRect === "function") {
    ctx.roundRect(left, top, Math.max(0, right - left), rowHeight, [rowHeight * 0.28]);
  } else {
    ctx.rect(left, top, Math.max(0, right - left), rowHeight);
  }
  ctx.fill();
  if (!lowQuality) ctx.stroke();

  if (!lowQuality) {
    const fontSize = Number(this.options?.font_size) || 12;
    ctx.font = `${fontSize}px Arial, sans-serif`;
    ctx.textBaseline = "middle";
    ctx.textAlign = "left";
    ctx.fillStyle = palette.secondary_text_color;
    ctx.fillText(label, left + 27, centerY, Math.max(0, right - left - 100));
    ctx.textAlign = "right";
    ctx.fillStyle = palette.text_color;
    ctx.fillText(String(displayValue ?? ""), right - 24, centerY, Math.max(0, right - left - 100));

    // Retain the native stepped-combo affordance. Pointer handling, callbacks,
    // serialization and the selected value remain owned by ComfyUI's widget.
    ctx.fillStyle = palette.text_color;
    ctx.beginPath();
    ctx.moveTo(left + 10, centerY);
    ctx.lineTo(left + 18, centerY - 5);
    ctx.lineTo(left + 18, centerY + 5);
    ctx.closePath?.();
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(right - 10, centerY);
    ctx.lineTo(right - 18, centerY - 5);
    ctx.lineTo(right - 18, centerY + 5);
    ctx.closePath?.();
    ctx.fill();
  }
  ctx.restore();
}

function applyInvertedSelectorStyle(node, widgetName) {
  const widget = widgetByName(node, widgetName);
  if (!widget) return false;

  // ComfyUI's canvas renderer prefers widget.draw() over drawWidget(). Install
  // the explicit renderer on the actual widget instance so both legacy POJOs
  // and adopted BaseWidget instances take the same visible drawing path.
  if (widget.draw !== drawInvertedSelectorRow) widget.draw = drawInvertedSelectorRow;
  widget.__zfeInvertedSelectorStyle = true;
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function installInvertedSelectorDrawGuard(node, widgetName) {
  if (!node || typeof node.drawWidgets !== "function") return false;
  const guardKey = `__zfeInvertedSelectorDrawGuard_${widgetName}`;
  if (node[guardKey]) return true;
  const originalDrawWidgets = node.drawWidgets;
  node.drawWidgets = function (...args) {
    applyInvertedSelectorStyle(this, widgetName);
    return originalDrawWidgets.apply(this, args);
  };
  node[guardKey] = true;
  return true;
}

const FILM_EMULSION_DISABLED_PALETTE = Object.freeze({
  background_color: "#343A42",
  outline_color: "#59616B",
  text_color: "#A0A8B2",
  secondary_text_color: "#929BA6",
  disabledTextColor: "#7E8792",
});

function isFilmsAtlasMode(node) {
  const mode = String(widgetByName(node, "mode")?.value ?? "");
  return mode === "Films Atlas" || mode === "LCS Descriptor" || mode === "Atlas Films";
}

function makeFilmEmulsionWidgetView(widget, node) {
  if (!isFilmsAtlasMode(node)) return widget;
  const view = Object.create(widget);
  for (const [name, value] of Object.entries(FILM_EMULSION_DISABLED_PALETTE)) {
    Object.defineProperty(view, name, {
      configurable: true,
      enumerable: true,
      value,
    });
  }
  Object.defineProperty(view, "getOutlineColor", {
    configurable: true,
    value: () => FILM_EMULSION_DISABLED_PALETTE.outline_color,
  });
  // BaseWidget normally hides the displayed value for computed-disabled rows.
  // Keep the selected stock visible while the muted palette communicates that
  // Film Emulsions is unavailable in Films Atlas mode.
  Object.defineProperty(view, "_displayValue", {
    configurable: true,
    enumerable: true,
    value: String(widget.value ?? ""),
  });
  Object.defineProperty(view, "computedDisabled", {
    configurable: true,
    enumerable: true,
    value: true,
  });
  return view;
}

function drawDisabledLegacyFilmEmulsion(ctx, node, width, y, height, lowQuality = false) {
  const palette = FILM_EMULSION_DISABLED_PALETTE;
  const rowWidth = Number(width) || Number(node?.size?.[0]) || 0;
  const rowHeight = Number(height) || Number(this.height) || 20;
  const top = Number(y) || Number(this.last_y) || 0;
  const left = 15;
  const right = Math.max(left, rowWidth - 15);
  const label = String(this.label || this.localized_name || this.name || "");
  const displayValue = this.options?.getOptionLabel
    ? this.options.getOptionLabel(String(this.value ?? ""))
    : this.value;
  const value = String(displayValue ?? "");

  ctx.save();
  ctx.fillStyle = palette.background_color;
  ctx.strokeStyle = palette.outline_color;
  ctx.lineWidth = 1;
  ctx.beginPath();
  if (!lowQuality && typeof ctx.roundRect === "function") {
    ctx.roundRect(left, top, Math.max(0, right - left), rowHeight, [rowHeight * 0.28]);
  } else {
    ctx.rect(left, top, Math.max(0, right - left), rowHeight);
  }
  ctx.fill();
  if (!lowQuality) ctx.stroke();

  const fontSize = Number(this.options?.font_size) || 12;
  ctx.font = `${fontSize}px Arial, sans-serif`;
  ctx.textBaseline = "middle";
  ctx.fillStyle = palette.secondary_text_color;
  ctx.textAlign = "left";
  ctx.fillText(label, left + 27, top + rowHeight * 0.52);
  ctx.fillStyle = palette.text_color;
  ctx.textAlign = "right";
  ctx.fillText(value, right - 24, top + rowHeight * 0.52);
  ctx.restore();
}

function applyFilmEmulsionAvailability(node) {
  const widget = widgetByName(node, "film_emulsion");
  if (!widget) return false;

  if (!widget.__zfeFilmAvailabilityState) {
    widget.__zfeFilmAvailabilityState = {
      originalDisabled: widget.disabled === true,
      originalOptionsDisabled: widget.options?.disabled === true,
      originalTooltip: widget.tooltip,
      originalDraw: widget.draw,
    };
  }
  const state = widget.__zfeFilmAvailabilityState;
  const unavailable = isFilmsAtlasMode(node);

  // Use ComfyUI's documented widget disabled state for Vue/LiteGraph renderers,
  // and the options flag for Vue widget components. Neither is serialized as
  // a widget value, so the selected emulsion is retained in the workflow.
  widget.disabled = Boolean(state.originalDisabled || unavailable);
  if (widget.options && typeof widget.options === "object") {
    widget.options.disabled = Boolean(state.originalOptionsDisabled || unavailable);
  }
  if (typeof widget.syncLiveDisabled === "function") widget.syncLiveDisabled();
  if (typeof node.updateComputedDisabled === "function") node.updateComputedDisabled();

  widget.tooltip = unavailable
    ? "Film Emulsions are unavailable while Films Atlas mode is active. Switch Mode to Film Emulsions to select a stock."
    : state.originalTooltip;

  if (!widget.__zfeFilmAvailabilityGuards) {
    const originalOnClick = widget.onClick;
    widget.onClick = function (...args) {
      if (isFilmsAtlasMode(node)) return;
      return originalOnClick?.apply(this, args);
    };

    const originalOnPointerDown = widget.onPointerDown;
    widget.onPointerDown = function (...args) {
      if (isFilmsAtlasMode(node)) return true;
      return originalOnPointerDown?.apply(this, args) ?? false;
    };

    const originalSetValue = widget.setValue;
    if (typeof originalSetValue === "function") {
      widget.setValue = function (...args) {
        if (isFilmsAtlasMode(node)) return;
        return originalSetValue.apply(this, args);
      };
    }
    widget.__zfeFilmAvailabilityGuards = true;
  }

  if (!widget.__zfeFilmAvailabilityDrawWrapped) {
    if (typeof widget.drawWidget === "function") {
      const originalDrawWidget = widget.drawWidget;
      widget.drawWidget = function (ctx, options) {
        return originalDrawWidget.call(makeFilmEmulsionWidgetView(this, node), ctx, options);
      };
    }
    if (typeof widget.draw === "function") {
      const originalDraw = widget.draw;
      widget.draw = function (ctx, owner, width, y, height, lowQuality) {
        if (isFilmsAtlasMode(node)) {
          const view = makeFilmEmulsionWidgetView(this, node);
          return originalDraw.call(view, ctx, owner, width, y, height, lowQuality);
        }
        return originalDraw.call(this, ctx, owner, width, y, height, lowQuality);
      };
    }
    if (typeof widget.drawWidget !== "function" && typeof widget.draw !== "function") {
      // For older plain LiteGraph combo objects, install the grey renderer only
      // while unavailable; removing it restores LiteGraph's native row drawing.
      widget.__zfeDisabledDrawFallback = function (ctx, owner, width, y, height, lowQuality) {
        if (!isFilmsAtlasMode(node)) return;
        return drawDisabledLegacyFilmEmulsion.call(this, ctx, owner, width, y, height, lowQuality);
      };
    }
    widget.__zfeFilmAvailabilityDrawWrapped = true;
  }

  if (widget.__zfeDisabledDrawFallback) {
    if (unavailable) widget.draw = widget.__zfeDisabledDrawFallback;
    else if (widget.draw === widget.__zfeDisabledDrawFallback) delete widget.draw;
  }

  widget.graph?.setDirtyCanvas?.(true, true);
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function chainFilmEmulsionAvailability(node) {
  const modeWidget = widgetByName(node, "mode");
  if (modeWidget && !modeWidget.__zfeFilmAvailabilityCallbackWrapped) {
    const previous = modeWidget.callback;
    modeWidget.callback = function (...args) {
      const result = previous?.apply(this, args);
      applyFilmEmulsionAvailability(node);
      queueRefresh(node);
      return result;
    };
    modeWidget.__zfeFilmAvailabilityCallbackWrapped = true;
  }
  applyFilmEmulsionAvailability(node);
}

function serializedWidgetIndex(node, targetWidget) {
  let index = 0;
  for (const widget of node.widgets ?? []) {
    if (widget?.options?.serialize === false || widget?.serialize === false) continue;
    if (widget === targetWidget) return index;
    index += 1;
  }
  return -1;
}

function removeLegacySlot(node, collectionName, slotName) {
  const slots = node?.[collectionName];
  if (!Array.isArray(slots)) return false;
  const index = slots.findIndex((slot) => slot?.name === slotName);
  if (index < 0) return false;

  // Old graphs carried a second compensation cable. The calibration bundle is
  // now inside LCS_PROFILE, so disconnect and remove the stale named slot.
  try {
    if (collectionName === "inputs") node.disconnectInput?.(index);
    else node.disconnectOutput?.(index);
  } catch (_) {
    // Some frontend builds have already discarded the stale connection.
  }
  try {
    if (collectionName === "inputs") node.removeInput?.(index);
    else node.removeOutput?.(index);
  } catch (_) {
    // Keep loading the graph even if a frontend has no slot-removal helper.
  }
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function queueCompositeProfileMigration(node, nodeKind) {
  queueMicrotask(() => {
    if (!node) return;
    if (nodeKind === "calibration") {
      removeLegacySlot(node, "outputs", "compensation_profile");
    } else if (nodeKind === "film") {
      removeLegacySlot(node, "inputs", "compensation_profile");
    }
  });
}

function nodeClassName(node) {
  return node?.comfyClass || node?.type || node?.properties?.["Node name for S&R"] || "";
}

function linkById(graph, linkId) {
  if (linkId == null) return null;
  const links = graph?.links;
  if (Array.isArray(links)) return links.find((link) => link?.id === linkId) ?? null;
  return links?.[linkId] ?? null;
}

function connectedSource(node, inputName) {
  const graph = node?.graph;
  const input = (node?.inputs ?? []).find((slot) => slot?.name === inputName);
  const link = linkById(graph, input?.link);
  if (!link) return null;
  const sourceNode = graph?.getNodeById?.(link.origin_id);
  if (!sourceNode) return null;
  return { node: sourceNode, slot: Number(link.origin_slot), link };
}

function traceCalibrationVae(source) {
  if (!source) return null;
  const kind = nodeClassName(source.node);
  if (kind !== "ZuanfilmVaeCalibration" && kind !== "ZuanfilmSharpnessCalibration") return null;
  return connectedSource(source.node, "vae");
}

function migratePublicInputNames(node) {
  if (!node) return;

  const widgetRenames = new Map([
    ["film_stock", "film_emulsion"],
    ["Anti-AI LCS", "Anti-AI"],
    ["LCS VAE Space", "antiAI_space"],
  ]);
  for (const widget of node.widgets ?? []) {
    const replacement = widgetRenames.get(widget?.name);
    if (replacement) {
      widget.name = replacement;
      if (widget.localized_name === "film_stock" || widget.localized_name === "Anti-AI LCS" || widget.localized_name === "LCS VAE Space") {
        widget.localized_name = replacement;
      }
    }
    if (widget?.name === "mode") {
      if (widget.value === "LCS Descriptor" || widget.value === "Atlas Films") widget.value = "Films Atlas";
      const values = widget.options?.values;
      if (Array.isArray(values)) {
        widget.options.values = values.map((value) => (value === "LCS Descriptor" || value === "Atlas Films") ? "Films Atlas" : value);
      }
    }
  }

  // ComfyUI represents visible widgets in both node.widgets and the serialized
  // node.inputs list. Rename both sides in place so widget_values ordering and
  // any existing links remain untouched.
  for (const slot of node.inputs ?? []) {
    const replacement = widgetRenames.get(slot?.name);
    if (!replacement) continue;
    slot.name = replacement;
    slot.localized_name = replacement;
    if (slot.widget) slot.widget.name = replacement;
  }

  // The public Atlas socket is now `films_atlas`. Preserve a legacy cable
  // by renaming its slot in place; if both old and new slots exist, reconnect
  // the first available legacy source before removing the stale slot.
  for (const legacyName of ["atlas_film", "lcs_desc"]) {
    const oldIndex = (node.inputs ?? []).findIndex((slot) => slot?.name === legacyName);
    const newIndex = (node.inputs ?? []).findIndex((slot) => slot?.name === "Films Atlas");
    if (oldIndex < 0) continue;
    if (newIndex < 0) {
      const slot = node.inputs[oldIndex];
      slot.name = "Films Atlas";
      slot.localized_name = "Films Atlas";
      if (slot.widget) slot.widget.name = "Films Atlas";
    } else if (oldIndex !== newIndex) {
      const source = connectedSource(node, legacyName);
      const current = node.inputs[newIndex];
      if (source && current?.link == null && typeof node.graph?.connect === "function") {
        try {
          node.graph.connect(source.node.id, source.slot, node.id, newIndex);
        } catch (error) {
          console.warn(`[Zuanfilm.Emulsion] Could not migrate the legacy ${legacyName} cable automatically; reconnect it to Films Atlas.`, error);
        }
      }
      removeLegacySlot(node, "inputs", legacyName);
    }
  }

  // Output index and links remain stable; only the public socket name changes.
  for (const slot of node.outputs ?? []) {
    if (slot?.name === "lcs_report") {
      slot.name = "report";
      slot.localized_name = "report";
    }
  }

  chainWidgetCallback(node, widgetByName(node, "antiAI_space"));
  node.__zuanfilmEmulsionPublicNamesMigrated = true;
}

function renameLegacySharpnessInput(node) {
  const slots = node?.inputs;
  if (!Array.isArray(slots)) return;
  const oldIndex = slots.findIndex((slot) => slot?.name === "sharpness");
  const newIndex = slots.findIndex((slot) => slot?.name === "Soft / Sharp");
  if (oldIndex >= 0 && newIndex < 0) {
    const slot = slots[oldIndex];
    slot.name = "Soft / Sharp";
    slot.localized_name = "Soft / Sharp";
    if (slot.widget) slot.widget.name = "Soft / Sharp";
  } else if (oldIndex >= 0 && newIndex >= 0 && oldIndex !== newIndex) {
    // A newer node schema already supplied the named widget. Remove the
    // serialized legacy slot without touching the value held by the widget.
    removeLegacySlot(node, "inputs", "sharpness");
  }
}

function migrateLegacyCalibrationConnections(node) {
  if (!node || node.__zuanfilmEmulsionCalibrationInputsMigrated) return;
  const graph = node.graph;
  if (!graph) return;

  // Old workflows connected LCS_PROFILE to Zuanfilm Emulsion and often routed the
  // same VAE through two calibration nodes. Trace those links back to the
  // original VAE loader before removing the obsolete profile sockets.
  const profileSource = connectedSource(node, "profile") || connectedSource(node, "vae");
  const sharpnessSource = connectedSource(node, "sharpness_profile");
  const profileVae = traceCalibrationVae(profileSource);
  const sharpnessVae = traceCalibrationVae(sharpnessSource);
  let inferredVae = profileVae || sharpnessVae;

  if (profileVae && sharpnessVae) {
    const sameSource = profileVae.node.id === sharpnessVae.node.id && profileVae.slot === sharpnessVae.slot;
    if (!sameSource) {
      console.warn("[Zuanfilm.Emulsion] Legacy calibration nodes used different VAEs. Zuanfilm Emulsion will use the VAE connected to Zuanfilm VAE Calibration; verify the source before rendering.");
    }
  }

  // Remove old profile cables; Zuanfilm Emulsion now owns these calibrations.
  for (const staleName of ["profile", "sharpness_profile", "compensation_profile"]) {
    removeLegacySlot(node, "inputs", staleName);
  }
  renameLegacySharpnessInput(node);

  let vaeIndex = (node.inputs ?? []).findIndex((slot) => slot?.name === "vae");
  if (vaeIndex < 0 && typeof node.addInput === "function") {
    node.addInput("vae", "VAE");
    vaeIndex = (node.inputs ?? []).findIndex((slot) => slot?.name === "vae");
  }
  if (vaeIndex >= 0 && inferredVae) {
    const currentSource = connectedSource(node, "vae");
    const isAlreadyCorrect = currentSource &&
      currentSource.node.id === inferredVae.node.id && currentSource.slot === inferredVae.slot;
    if (!isAlreadyCorrect) {
      if (node.inputs[vaeIndex]?.link != null) node.disconnectInput?.(vaeIndex);
      try {
        graph.connect(inferredVae.node.id, inferredVae.slot, node.id, vaeIndex);
      } catch (error) {
        console.warn("[Zuanfilm.Emulsion] Could not automatically reconnect the original VAE to Zuanfilm Emulsion. Connect the VAE loader output to the new VAE input manually.", error);
      }
    }
  }
  if (!connectedSource(node, "vae")) {
    console.warn("[Zuanfilm.Emulsion] Legacy calibration migration could not identify a connected VAE source. Connect the exact VAE used by the workflow to the Zuanfilm Emulsion VAE input.");
  }
  node.__zuanfilmEmulsionCalibrationInputsMigrated = true;
  graph.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
}

function queueLegacyCalibrationMigration(node) {
  queueMicrotask(() => migrateLegacyCalibrationConnections(node));
}

function queueRefresh(node, resize = false) {
  if (!node) return;
  node.__zfeRefreshResizePending = Boolean(node.__zfeRefreshResizePending || resize);
  if (node.__zfeRefreshQueued) return;
  node.__zfeRefreshQueued = true;
  queueMicrotask(() => {
    node.__zfeRefreshQueued = false;
    const shouldResize = Boolean(node.__zfeRefreshResizePending);
    node.__zfeRefreshResizePending = false;
    if (shouldResize) ensureEmulsionMinimumWidth(node);
    node.graph?.setDirtyCanvas?.(true, true);
    app.canvas?.setDirty?.(true, true);
  });
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, Number(value)));
}

function legacyGainToSigned(value) {
  const gain = clamp(value, 0, 3);
  return gain < 1 ? -100 * (1 - gain) : 100 * ((gain - 1) / 2);
}

function migrateLegacyControlScale(node) {
  if (!node || node.__zuanfilmEmulsionControlScaleMigrated) return;
  const versionWidget = widgetByName(node, "control_scale_version");
  if (!versionWidget) return;
  const versionIndex = serializedWidgetIndex(node, versionWidget);
  const storedValues = node.widgets_values;
  if (!Array.isArray(storedValues)) return;

  const filmStrength = widgetByName(node, "film_strength");
  const contrast = widgetByName(node, "contrast");
  const exposure = widgetByName(node, "exposure");
  const legacyBrightness = widgetByName(node, "brightness");
  const temperature = widgetByName(node, "temperature");
  const tint = widgetByName(node, "tint");
  const saturation = widgetByName(node, "saturation");
  const sharpness = widgetByName(node, "Soft / Sharp") || widgetByName(node, "sharpness");
  const antiAi = widgetByName(node, "Anti-AI") || widgetByName(node, "Anti-AI LCS");

  // If a frontend serialized the former widget by name rather than by its
  // preserved position, recover its nonzero value into Exposure first.
  if (exposure && legacyBrightness && Number(exposure.value) === 0 && Number(legacyBrightness.value) !== 0) {
    exposure.value = Number(legacyBrightness.value);
  }
  if (legacyBrightness) legacyBrightness.value = 0;

  // Workflows with a serialized marker have already-normalized widget values.
  // v1-v4 use the same 0..2x mapping as v6 and need only a marker update.
  // v5 used 0..4x: doubling its UI coordinate preserves the previous result
  // through 2x (25 -> 50, 50 -> 100). Previous requests above 2x are safely
  // reduced to 2x (75/100 -> 100), the new global maximum.
  if (versionIndex >= 0 && storedValues.length > versionIndex) {
    const previousVersion = Number(versionWidget.value);
    if (previousVersion === 5 && filmStrength) {
      const oldValue = clamp(filmStrength.value, 0, 100);
      const migratedValue = clamp(oldValue * 2, 0, 100);
      filmStrength.value = migratedValue;
      const strengthIndex = serializedWidgetIndex(node, filmStrength);
      if (strengthIndex >= 0 && storedValues.length > strengthIndex) {
        storedValues[strengthIndex] = migratedValue;
      }
    }
    if (Number.isFinite(previousVersion) && previousVersion >= 1 && previousVersion < 6) {
      versionWidget.value = 6;
      storedValues[versionIndex] = 6;
    }
    node.__zuanfilmEmulsionControlScaleMigrated = true;
    return;
  }

  // Pre-marker workflows stored legacy normalized/internal values. Convert
  // those once, then mark them as v6's 0..2x range.
  if (filmStrength) filmStrength.value = clamp(Number(filmStrength.value) * 50, 0, 100);
  if (contrast) contrast.value = legacyGainToSigned(contrast.value);
  if (exposure) exposure.value = clamp(Number(exposure.value) * 100, -100, 100);
  if (temperature) temperature.value = clamp(Number(temperature.value) * 100, -100, 100);
  if (tint) tint.value = clamp(Number(tint.value) * 100, -100, 100);
  if (saturation) saturation.value = legacyGainToSigned(saturation.value);
  if (sharpness) {
    const oldValue = clamp(sharpness.value, -5, 5);
    sharpness.value = oldValue < 0 ? oldValue * 10 : oldValue * 20;
  }
  if (antiAi) antiAi.value = clamp(Number(antiAi.value) * 100, 0, 100);
  versionWidget.value = 6;
  if (versionIndex >= 0 && storedValues.length > versionIndex) storedValues[versionIndex] = 6;
  node.__zuanfilmEmulsionControlScaleMigrated = true;
}

function chainWidgetCallback(node, widget) {
  if (!widget || widget.__zuanfilmEmulsionVisibilityWrapped) return;
  const previous = widget.callback;
  widget.callback = function (...args) {
    const result = previous?.apply(this, args);
    queueRefresh(node);
    return result;
  };
  widget.__zuanfilmEmulsionVisibilityWrapped = true;
}

const EMULSION_BRAND_HEADER_HEIGHT = 120;
const ATLAS_BRAND_HEADER_HEIGHT = 104;
const EMULSION_RESET_WIDGET_HEIGHT = 32;
const EMULSION_MIN_NODE_WIDTH = 480;
const EMULSION_ORBITRON_STYLESHEET = "https://fonts.googleapis.com/css2?family=Orbitron:wght@400;500;600&display=swap";
const EMULSION_RESET_DEFAULTS = Object.freeze({
  mode: "Film Emulsions",
  film_emulsion: "Neutral",
  film_strength: 50.0,
  contrast: 0.0,
  exposure: 0.0,
  temperature: 0.0,
  tint: 0.0,
  saturation: 0.0,
  start_step: 5,
  end_step: 6,
  "Anti-AI": 100.0,
  antiAI_space: "1×1 / stride 1",
  cache_mode: "use_cache",
  "Soft Focus": 0.0,
  Texture: 0.0,
  // Keep legacy serialized controls neutral so they cannot reintroduce an
  // old signed effect or compensation setting after the reset.
  "Soft / Sharp": 0.0,
  ai_source_compensation: true,
  ai_compensation_geometry: "1x1_stride1",
  brightness: 0.0,
  control_scale_version: 6,
});
const EMULSION_MATRIX_RAIN_SPEED_MULTIPLIER = 3;
const EMULSION_MATRIX_GLYPHS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789";
const EMULSION_BRAND_TEXT_COLORS = Object.freeze({
  maker: "#79D992",
  wordmark: "#83E89B",
  tagline: "#6FC482",
  glyphHead: "#A5FFB8",
  glyphNear: "#58C978",
  glyphTrail: "#1D7940",
  glyphGlow: "#52E47B",
});

function wrapEmulsionMinimumWidth(nodeType) {
  const prototype = nodeType?.prototype;
  if (!prototype || prototype.__zfeMinimumWidthWrapped) return;
  const originalComputeSize = prototype.computeSize;
  if (typeof originalComputeSize !== "function") return;

  // Both LiteGraph's resize constraint and ComfyUI's Vue-node minNodeWidth
  // derive their minimum from computeSize()[0]. Keep that single shared source
  // of truth so neither renderer can shrink the node below the UX-safe width.
  prototype.computeSize = function (...args) {
    const computed = originalComputeSize.apply(this, args);
    if (!Array.isArray(computed) || computed.length < 2) return computed;
    const normalized = Array.from(computed);
    normalized[0] = Math.max(
      EMULSION_MIN_NODE_WIDTH,
      Number(normalized[0]) || 0,
    );
    return normalized;
  };
  prototype.__zfeMinimumWidthWrapped = true;
}

function ensureEmulsionMinimumWidth(node) {
  if (!node || !Array.isArray(node.size)) return false;
  const currentWidth = Number(node.size[0]) || 0;
  const computed = typeof node.computeSize === "function" ? node.computeSize() : null;
  const requiredWidth = Math.max(
    EMULSION_MIN_NODE_WIDTH,
    Array.isArray(computed) ? Number(computed[0]) || 0 : 0,
  );
  if (currentWidth >= requiredWidth) return false;

  const currentHeight = Number(node.size[1]) || (Array.isArray(computed) ? Number(computed[1]) || 0 : 0);
  const nextSize = [requiredWidth, currentHeight];
  if (typeof node.setSize === "function") node.setSize(nextSize);
  else node.size = nextSize;
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function createEmulsionMatrixRain(canvas, container) {
  // Compact, deterministic Katakana rain inspired by Rebels Animated Nodes'
  // Matrix Rain and the LCS DiGiTaL glyph palette documented in the maintainer context.
  // It is deliberately isolated to this 120 px decorative header.
  const context = canvas?.getContext?.("2d", { alpha: true });
  if (!context || typeof window === "undefined" || typeof window.requestAnimationFrame !== "function") {
    return () => {};
  }

  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)");
  const columns = [];
  let frameId = 0;
  let resizeObserver = null;
  let disposed = false;
  let lastTime = 0;
  let width = 0;
  let height = EMULSION_BRAND_HEADER_HEIGHT;
  let pixelRatio = 1;
  let randomState = 0x5a55414e; // "ZUAN", fixed seed: repeatable initial field.

  const nextRandom = () => {
    // xorshift32: no Math.random() dependency and stable seeded setup.
    randomState ^= randomState << 13;
    randomState ^= randomState >>> 17;
    randomState ^= randomState << 5;
    return (randomState >>> 0) / 0x100000000;
  };

  const glyphAt = (columnIndex, glyphIndex, cycle) => {
    // Deterministic glyph selection from column / trail / cycle identity.
    let value = (0x9e3779b9 ^ (columnIndex * 0x85ebca6b) ^ (glyphIndex * 0xc2b2ae35) ^ (cycle * 0x27d4eb2f)) >>> 0;
    value ^= value >>> 16;
    value = Math.imul(value, 0x7feb352d) >>> 0;
    value ^= value >>> 15;
    value = Math.imul(value, 0x846ca68b) >>> 0;
    value ^= value >>> 16;
    value >>>= 0;
    return EMULSION_MATRIX_GLYPHS[value % EMULSION_MATRIX_GLYPHS.length];
  };

  const configureCanvas = () => {
    const rect = container.getBoundingClientRect?.();
    const measuredWidth = Math.max(1, Math.round(rect?.width || container.clientWidth || 320));
    const measuredHeight = Math.max(1, Math.round(rect?.height || container.clientHeight || EMULSION_BRAND_HEADER_HEIGHT));
    const nextRatio = Math.min(2, Math.max(1, Number(window.devicePixelRatio) || 1));
    if (measuredWidth === width && measuredHeight === height && nextRatio === pixelRatio) return;
    width = measuredWidth;
    height = measuredHeight;
    pixelRatio = nextRatio;
    canvas.width = Math.round(width * pixelRatio);
    canvas.height = Math.round(height * pixelRatio);
    canvas.style.width = "100%";
    canvas.style.height = "100%";
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);

    const columnStep = 13;
    const count = Math.max(4, Math.ceil(width / columnStep));
    columns.length = 0;
    randomState = 0x5a55414e;
    for (let i = 0; i < count; i += 1) {
      columns.push({
        x: (i + 0.35 + nextRandom() * 0.3) * (width / count),
        y: -nextRandom() * (height + 38),
        speed: (5.5 + nextRandom() * 8.5) * EMULSION_MATRIX_RAIN_SPEED_MULTIPLIER,
        trail: 7 + Math.floor(nextRandom() * 5),
        cycle: Math.floor(nextRandom() * 97),
      });
    }
  };

  const drawFrame = (time) => {
    if (disposed) return;
    if (document.hidden || reducedMotion?.matches) {
      frameId = 0;
      return;
    }
    configureCanvas();
    // Keep the decorative overlay at 30 drawn frames per second; it should
    // never compete with ComfyUI's canvas or workflow interactions.
    if (lastTime && time - lastTime < 1000 / 30) {
      frameId = window.requestAnimationFrame(drawFrame);
      return;
    }
    const delta = lastTime ? Math.min(0.05, Math.max(0, (time - lastTime) / 1000)) : 1 / 30;
    lastTime = time;
    context.clearRect(0, 0, width, height);
    context.font = "10px 'Courier New', monospace";
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.shadowBlur = 0;

    const rowStep = 10;
    for (let i = 0; i < columns.length; i += 1) {
      const column = columns[i];
      const headY = column.y;
      for (let trail = column.trail; trail >= 0; trail -= 1) {
        const y = headY - trail * rowStep;
        if (y < -rowStep || y > height + rowStep) continue;
        const glyph = glyphAt(i, trail, column.cycle);
        if (trail === 0) {
          context.globalAlpha = 0.78;
          context.fillStyle = EMULSION_BRAND_TEXT_COLORS.glyphHead;
          context.shadowColor = EMULSION_BRAND_TEXT_COLORS.glyphGlow;
          context.shadowBlur = 4;
        } else {
          context.globalAlpha = Math.max(0.10, 0.42 - trail * 0.075);
          context.fillStyle = trail === 1
            ? EMULSION_BRAND_TEXT_COLORS.glyphNear
            : EMULSION_BRAND_TEXT_COLORS.glyphTrail;
          context.shadowBlur = 0;
        }
        context.fillText(glyph, column.x, y);
      }
      column.y += column.speed * delta;
      if (column.y - column.trail * rowStep > height + 8) {
        column.y = -rowStep * (1 + Math.floor(nextRandom() * 5));
        column.cycle += 1;
        column.speed = (5.5 + nextRandom() * 8.5) * EMULSION_MATRIX_RAIN_SPEED_MULTIPLIER;
        column.trail = 7 + Math.floor(nextRandom() * 5);
      }
    }
    context.globalAlpha = 1;
    context.shadowBlur = 0;
    frameId = window.requestAnimationFrame(drawFrame);
  };

  const start = () => {
    if (disposed || document.hidden || reducedMotion?.matches || frameId) return;
    lastTime = 0;
    frameId = window.requestAnimationFrame(drawFrame);
  };
  const stop = () => {
    if (frameId) window.cancelAnimationFrame(frameId);
    frameId = 0;
    lastTime = 0;
  };
  const handleVisibility = () => {
    if (document.hidden || reducedMotion?.matches) stop();
    else start();
  };
  const handleMotionPreference = () => handleVisibility();

  configureCanvas();
  if (typeof ResizeObserver === "function") {
    resizeObserver = new ResizeObserver(() => {
      if (!disposed) configureCanvas();
    });
    resizeObserver.observe(container);
  }
  document.addEventListener?.("visibilitychange", handleVisibility);
  reducedMotion?.addEventListener?.("change", handleMotionPreference);
  start();

  return () => {
    disposed = true;
    stop();
    resizeObserver?.disconnect?.();
    document.removeEventListener?.("visibilitychange", handleVisibility);
    reducedMotion?.removeEventListener?.("change", handleMotionPreference);
    context.clearRect(0, 0, width, height);
  };
}

function ensureOrbitronStylesheet() {
  if (!document?.head?.appendChild) return null;
  const existing = document.getElementById?.("zfe-orbitron-font");
  if (existing) return existing;

  const link = document.createElement("link");
  link.id = "zfe-orbitron-font";
  link.rel = "stylesheet";
  link.href = EMULSION_ORBITRON_STYLESHEET;
  link.crossOrigin = "anonymous";
  link.__zfeFontLoadState = "loading";
  link.addEventListener?.("load", () => {
    link.__zfeFontLoadState = "loaded";
  }, { once: true });
  link.addEventListener?.("error", () => {
    link.__zfeFontLoadState = "failed";
  }, { once: true });
  document.head.appendChild(link);
  return link;
}

function createEmulsionBrandHeader() {
  // Compact Matrix-inspired identity: geometric Orbitron wordmark, measured to
  // span exactly the technical descriptor beneath it, over restrained rain.
  ensureOrbitronStylesheet();
  const brand = document.createElement("div");
  brand.style.display = "grid";
  brand.style.gridTemplateColumns = "30px auto 30px";
  brand.style.alignItems = "center";
  brand.style.columnGap = "5px";
  brand.style.width = "100%";
  brand.style.minWidth = "0";
  brand.style.justifyContent = "center";
  brand.style.position = "relative";
  brand.style.overflow = "hidden";
  brand.style.isolation = "isolate";
  brand.style.top = "-5px";
  brand.style.flexShrink = "0";
  brand.style.height = `${EMULSION_BRAND_HEADER_HEIGHT}px`;
  brand.style.minHeight = `${EMULSION_BRAND_HEADER_HEIGHT}px`;
  brand.style.maxHeight = `${EMULSION_BRAND_HEADER_HEIGHT}px`;
  brand.style.boxSizing = "border-box";
  brand.style.padding = "0 4px";
  brand.style.flex = `0 0 ${EMULSION_BRAND_HEADER_HEIGHT}px`;

  const makeGuide = (reverse = false) => {
    const guide = document.createElement("div");
    guide.style.position = "relative";
    guide.style.zIndex = "1";
    guide.style.display = "flex";
    guide.style.alignItems = "center";
    guide.style.gap = "5px";
    guide.style.minWidth = "0";

    const rule = document.createElement("span");
    rule.style.display = "block";
    rule.style.flex = "1";
    rule.style.height = "1px";
    rule.style.background = reverse
      ? "linear-gradient(to left, rgba(116,174,126,0.08), rgba(116,174,126,0.58))"
      : "linear-gradient(to right, rgba(116,174,126,0.08), rgba(116,174,126,0.58))";

    const terminal = document.createElement("span");
    terminal.style.display = "block";
    terminal.style.width = "5px";
    terminal.style.height = "5px";
    terminal.style.flexShrink = "0";
    terminal.style.border = "1px solid rgba(135,196,143,0.68)";
    terminal.style.transform = "rotate(45deg)";
    if (reverse) guide.append(terminal, rule);
    else guide.append(rule, terminal);
    return guide;
  };

  const rainCanvas = document.createElement("canvas");
  rainCanvas.setAttribute("aria-hidden", "true");
  rainCanvas.style.position = "absolute";
  rainCanvas.style.inset = "0";
  rainCanvas.style.width = "100%";
  rainCanvas.style.height = "100%";
  rainCanvas.style.pointerEvents = "none";
  rainCanvas.style.zIndex = "0";

  const lockup = document.createElement("div");
  lockup.style.position = "relative";
  lockup.style.zIndex = "1";
  lockup.style.display = "flex";
  lockup.style.flexDirection = "column";
  lockup.style.alignItems = "center";
  lockup.style.justifyContent = "center";
  lockup.style.gap = "0px";
  lockup.style.minWidth = "0";
  lockup.style.width = "max-content";
  lockup.style.maxWidth = "100%";

  const maker = document.createElement("div");
  maker.textContent = "@zuanfilm";
  maker.style.fontFamily = '"Courier New", monospace';
  maker.style.fontSize = "9px";
  maker.style.fontWeight = "700";
  maker.style.letterSpacing = "0.22em";
  maker.style.paddingLeft = "0.22em";
  maker.style.color = EMULSION_BRAND_TEXT_COLORS.maker;
  maker.style.textShadow = "0 0 5px rgba(71,211,111,0.24)";
  maker.style.opacity = "0.94";

  const wordmark = document.createElement("div");
  wordmark.textContent = "EMULSION";
  wordmark.style.fontFamily = '"Orbitron", "Rajdhani", "Bahnschrift Light SemiCondensed", sans-serif';
  wordmark.style.fontSize = "28px";
  wordmark.style.fontWeight = "400";
  // Fixed optical tracking avoids browser-metric fitting that previously
  // compressed the glyphs horizontally on some hosts/font-load states.
  wordmark.style.letterSpacing = "0.22em";
  wordmark.style.textTransform = "uppercase";
  wordmark.style.fontStretch = "normal";
  wordmark.style.width = "max-content";
  wordmark.style.maxWidth = "100%";
  wordmark.style.flexShrink = "0";
  wordmark.style.whiteSpace = "nowrap";
  wordmark.style.textAlign = "center";
  wordmark.style.transform = "none";
  wordmark.style.lineHeight = "1";
  wordmark.style.color = EMULSION_BRAND_TEXT_COLORS.wordmark;
  wordmark.style.textShadow = "0 0 7px rgba(52,218,99,0.24)";

  const verticalGuide = document.createElement("span");
  verticalGuide.style.display = "block";
  verticalGuide.style.width = "1px";
  verticalGuide.style.height = "4px";
  verticalGuide.style.marginTop = "1px";
  verticalGuide.style.background = "linear-gradient(to bottom, rgba(132,194,140,0.72), rgba(132,194,140,0.06))";

  const tagline = document.createElement("div");
  tagline.textContent = "VAE-CALIBRATED LATENT FILM RESPONSE";
  tagline.style.fontFamily = '"Courier New", monospace';
  tagline.style.fontSize = "7px";
  tagline.style.fontWeight = "600";
  tagline.style.letterSpacing = "0.16em";
  tagline.style.paddingLeft = "0.16em";
  tagline.style.color = EMULSION_BRAND_TEXT_COLORS.tagline;
  tagline.style.textShadow = "0 0 4px rgba(49,184,83,0.20)";
  tagline.style.opacity = "0.94";
  tagline.style.textAlign = "center";
  tagline.style.whiteSpace = "nowrap";

  lockup.append(maker, wordmark, verticalGuide, tagline);
  brand.append(rainCanvas, makeGuide(false), lockup, makeGuide(true));

  brand._zfeTagline = tagline;
  brand._zfeStartMatrixRain = () => {
    if (!brand._zfeDisposeMatrixRain) {
      brand._zfeDisposeMatrixRain = createEmulsionMatrixRain(rainCanvas, brand);
    }
  };
  brand.setAttribute("role", "img");
  brand.setAttribute("aria-label", "@zuanfilm — Emulsion, VAE-calibrated latent film response");
  return brand;
}

function resetEmulsionControls(node) {
  if (!node || !Array.isArray(node.widgets)) return false;
  let changed = false;
  for (const [name, value] of Object.entries(EMULSION_RESET_DEFAULTS)) {
    const widget = widgetByName(node, name);
    if (!widget) continue;
    const previousValue = widget.value;
    const equal = previousValue === value || (
      typeof previousValue === "number" && typeof value === "number" &&
      Math.abs(previousValue - value) < 1e-12
    );
    if (equal) continue;
    widget.value = value;
    changed = true;
    if (typeof widget.callback === "function") {
      try {
        widget.callback.call(widget, value, app.canvas, node, null, null);
      } catch (error) {
        console.warn(`[Zuanfilm.Emulsion] Reset callback failed for ${name}; the default value was still applied.`, error);
      }
    }
  }

  queueRefresh(node);
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return changed;
}

function createEmulsionResetControl(node) {
  const container = document.createElement("div");
  container.style.display = "flex";
  container.style.alignItems = "center";
  container.style.justifyContent = "space-between";
  container.style.gap = "8px";
  container.style.width = "100%";
  container.style.height = `${EMULSION_RESET_WIDGET_HEIGHT}px`;
  container.style.minHeight = `${EMULSION_RESET_WIDGET_HEIGHT}px`;
  container.style.maxHeight = `${EMULSION_RESET_WIDGET_HEIGHT}px`;
  container.style.boxSizing = "border-box";
  container.style.padding = "1px 14px 3px 4px";

  const languageGroup = document.createElement("div");
  languageGroup.style.display = "inline-flex";
  languageGroup.style.alignItems = "center";
  languageGroup.style.gap = "6px";
  languageGroup.style.minWidth = "0";
  languageGroup.style.flex = "1 1 auto";

  const languageIcon = document.createElement("span");
  languageIcon.textContent = "🌐";
  languageIcon.style.fontSize = "14px";
  languageIcon.style.lineHeight = "1";
  languageIcon.style.opacity = "0.88";
  languageIcon.setAttribute("role", "img");

  const languageSelect = document.createElement("select");
  languageSelect.style.width = "142px";
  languageSelect.style.minWidth = "112px";
  languageSelect.style.maxWidth = "100%";
  languageSelect.style.height = "25px";
  languageSelect.style.padding = "2px 6px";
  languageSelect.style.border = "1px solid var(--border-color, #555)";
  languageSelect.style.borderRadius = "3px";
  languageSelect.style.background = "var(--comfy-input-bg, #20242A)";
  languageSelect.style.color = "var(--fg-color, inherit)";
  languageSelect.style.font = "inherit";
  languageSelect.style.fontSize = "11px";
  languageSelect.style.boxSizing = "border-box";
  languageSelect.setAttribute("aria-label", "Emulsion interface language");
  for (const language of EMULSION_LANGUAGES) {
    const option = document.createElement("option");
    option.value = language.code;
    option.textContent = language.label;
    languageSelect.append(option);
  }
  languageSelect.value = loadEmulsionLanguage();
  languageIcon.setAttribute("aria-label", getEmulsionMessages(languageSelect.value).language);
  languageIcon.title = getEmulsionMessages(languageSelect.value).language;
  languageGroup.append(languageIcon, languageSelect);

  const button = document.createElement("button");
  button.type = "button";
  button.style.width = "160px";
  button.style.minWidth = "144px";
  button.style.maxWidth = "160px";
  button.style.flex = "0 0 160px";
  button.style.boxSizing = "border-box";
  button.style.whiteSpace = "nowrap";
  button.style.overflow = "hidden";
  button.style.textOverflow = "ellipsis";
  button.style.textAlign = "center";
  button.style.height = "25px";
  // Match the native ComfyUI slider typography and neutral widget surface.
  // The button remains a compact DOM control, but no longer reads as a second
  // branded CTA competing with the Emulsion wordmark.
  button.style.border = "1px solid rgba(255,255,255,0.13)";
  button.style.borderRadius = "2px";
  button.style.background = "rgba(255,255,255,0.045)";
  button.style.color = "inherit";
  button.style.fontFamily = "inherit";
  button.style.fontSize = "12px";
  button.style.fontWeight = "400";
  button.style.letterSpacing = "normal";
  button.style.textShadow = "none";
  button.style.textTransform = "none";
  button.style.cursor = "pointer";
  button.style.padding = "0 8px";
  button.style.outline = "none";
  button.style.boxShadow = "none";
  languageSelect.addEventListener("pointerdown", (event) => event.stopPropagation?.());
  languageSelect.addEventListener("change", () => setEmulsionLanguageForAllNodes(node, languageSelect.value));
  button.addEventListener("pointerdown", (event) => event.stopPropagation?.());
  button.addEventListener("click", (event) => {
    event.preventDefault?.();
    event.stopPropagation?.();
    resetEmulsionControls(node);
  });
  button.addEventListener("mouseenter", () => {
    button.style.borderColor = "rgba(255,255,255,0.24)";
    button.style.background = "rgba(255,255,255,0.085)";
  });
  button.addEventListener("mouseleave", () => {
    button.style.borderColor = "rgba(255,255,255,0.13)";
    button.style.background = "rgba(255,255,255,0.045)";
  });
  button.addEventListener("focus", () => {
    button.style.borderColor = "rgba(131,232,155,0.62)";
    button.style.outline = "2px solid rgba(131,232,155,0.32)";
    button.style.outlineOffset = "1px";
  });
  button.addEventListener("blur", () => {
    button.style.borderColor = "rgba(255,255,255,0.13)";
    button.style.outline = "none";
    button.style.outlineOffset = "0";
  });
  container.append(languageGroup, button);
  container._zfeResetButton = button;
  container._zfeLanguageSelect = languageSelect;
  container._zfeLanguageIcon = languageIcon;
  node.__zfeResetButton = button;
  node.__zfeLanguageSelect = languageSelect;
  node.__zfeLanguageIcon = languageIcon;
  return container;
}

function originalDisplayMetadata(target) {
  if (!target || target.__zfeLocaleOriginal) return;
  target.__zfeLocaleOriginal = {
    label: target.label,
    localized_name: target.localized_name,
    tooltip: target.tooltip,
    optionsTooltip: target.options?.tooltip,
  };
}

function findPropertyDescriptor(target, propertyName) {
  let current = target;
  while (current) {
    const descriptor = Object.getOwnPropertyDescriptor(current, propertyName);
    if (descriptor) return descriptor;
    current = Object.getPrototypeOf(current);
  }
  return null;
}

function getLiteGraphContextMenuConstructor() {
  // ComfyUI has exposed LiteGraph as a browser global across legacy and
  // modern frontend builds. Keep the lookup guarded: if a frontend does not
  // expose it, the native combo handler remains the fallback.
  const candidates = [
    globalThis.__COMFY_LITEGRAPH_INSTANCE__?.ContextMenu,
    globalThis.LiteGraph?.ContextMenu,
    globalThis.litegraph?.ContextMenu,
    app.canvas?.constructor?.ContextMenu,
  ];
  return candidates.find((candidate) => typeof candidate === "function") || null;
}

function installLocalizedComboLabels(widget, node) {
  if (!widget?.options || typeof widget.options !== "object") return;
  if (widget.__zfeLocalizedComboInstalled) return;

  // Do NOT assign options.getOptionLabel. Some ComfyUI frontend combinations
  // route that flag through ComboWidget's incremental ContextMenu.addItem()
  // path, while their ContextMenu implementation only supports constructor
  // values. That mismatch throws `addItem is not a function` when the menu is
  // opened. We localize through the stable array-based ContextMenu constructor
  // instead, preserving the canonical values stored in the workflow.
  const originalOnClick = widget.onClick;
  const contextMenuConstructor = getLiteGraphContextMenuConstructor();
  if (
    typeof originalOnClick === "function" &&
    typeof widget.setValue === "function" &&
    contextMenuConstructor
  ) {
    widget.onClick = function (eventOptions = {}) {
      const rawValues = this.options?.values;
      if (!Array.isArray(rawValues)) {
        return originalOnClick.call(this, eventOptions);
      }

      const values = rawValues.slice();
      const labels = values.map((value) =>
        emulsionOptionLabel(this.name, String(value ?? ""), node.__zfeLanguage || "en"),
      );
      const { e, node: ownerNode, canvas } = eventOptions;
      if (!e || !canvas) return originalOnClick.call(this, eventOptions);

      // Preserve the native stepped-combo arrows. Only replace the center-area
      // dropdown menu; the left/right controls remain owned by ComfyUI.
      const clickX = Number(e.canvasX) - (Number(ownerNode?.pos?.[0]) || 0);
      const widgetWidth = Number(this.width) || Number(ownerNode?.size?.[0]) || 0;
      if (
        Number.isFinite(clickX) &&
        widgetWidth > 0 &&
        (clickX < 40 || clickX > widgetWidth - 40)
      ) {
        return originalOnClick.call(this, eventOptions);
      }

      new contextMenuConstructor(labels, {
        scale: Math.max(1, Number(canvas.ds?.scale) || 1),
        event: e,
        className: "dark",
        callback: (selectedLabel) => {
          const selectedIndex = labels.indexOf(String(selectedLabel ?? ""));
          if (selectedIndex >= 0) {
            this.setValue(values[selectedIndex], { e, node: ownerNode, canvas });
          }
        },
      });
    };
  }

  // The current selection is display-only: localize it without changing
  // widget.value, options.values, callback payloads or workflow serialization.
  const displayDescriptor = findPropertyDescriptor(widget, "_displayValue");
  const originalDisplayGetter = displayDescriptor?.get;
  const originalDisplayValue = displayDescriptor && "value" in displayDescriptor
    ? displayDescriptor.value
    : undefined;
  try {
    Object.defineProperty(widget, "_displayValue", {
      configurable: true,
      enumerable: false,
      get() {
        const canonicalValue = String(this.value ?? "");
        const localizedValue = emulsionOptionLabel(
          this.name,
          canonicalValue,
          node.__zfeLanguage || "en",
        );
        if (localizedValue !== canonicalValue) return localizedValue;
        if (typeof originalDisplayGetter === "function") {
          try { return originalDisplayGetter.call(this); }
          catch (_) { /* Fall through to the canonical value. */ }
        }
        return originalDisplayValue ?? canonicalValue;
      },
    });
  } catch (error) {
    console.warn("[Zuanfilm.Emulsion] Could not install the localized combo display label; canonical widget values remain unchanged.", error);
  }

  widget.__zfeLocalizedComboInstalled = true;
}

function applyEmulsionLanguage(node, code) {
  if (!isEmulsionNode(node)) return false;
  const language = normalizeEmulsionLanguage(code);
  const translation = getEmulsionMessages(language);
  node.__zfeLanguage = language;

  for (const widget of node.widgets ?? []) {
    const name = widget?.name;
    if (!name) continue;
    originalDisplayMetadata(widget);
    const label = translation.labels[name];
    if (label) {
      widget.label = label;
      widget.localized_name = label;
    }
    const tooltip = translation.tooltips[name];
    if (tooltip) {
      widget.tooltip = tooltip;
      if (widget.options && typeof widget.options === "object") widget.options.tooltip = tooltip;
      for (const element of [widget.element, widget.inputEl, widget.domElement]) {
        if (!element) continue;
        element.title = tooltip;
        element.setAttribute?.("title", tooltip);
      }
    }
    if (["mode", "cache_mode", "antiAI_space"].includes(name)) {
      installLocalizedComboLabels(widget, node);
    }
  }

  for (const input of node.inputs ?? []) {
    const name = input?.name;
    if (!name) continue;
    originalDisplayMetadata(input);
    const label = translation.labels[name];
    if (label) {
      input.label = label;
      input.localized_name = label;
    }
    const tooltip = translation.tooltips[name];
    if (tooltip) {
      input.tooltip = tooltip;
      if (input.options && typeof input.options === "object") input.options.tooltip = tooltip;
    }
  }

  for (const output of node.outputs ?? []) {
    const name = output?.name;
    const label = translation.labels[name];
    if (!label) continue;
    originalDisplayMetadata(output);
    output.label = label;
    output.localized_name = label;
  }

  if (node.__zfeResetButton) {
    node.__zfeResetButton.textContent = translation.reset;
    node.__zfeResetButton.title = translation.resetTitle;
    node.__zfeResetButton.setAttribute("aria-label", translation.resetAria);
    node.__zfeResetButton.dir = language === "ar" ? "rtl" : "ltr";
  }
  if (node.__zfeLanguageSelect) {
    node.__zfeLanguageSelect.value = language;
    node.__zfeLanguageSelect.setAttribute("aria-label", translation.language);
    node.__zfeLanguageSelect.dir = language === "ar" ? "rtl" : "ltr";
  }
  if (node.__zfeLanguageIcon) {
    node.__zfeLanguageIcon.setAttribute("aria-label", translation.language);
    node.__zfeLanguageIcon.title = translation.language;
  }
  const header = (node.widgets ?? []).find((candidate) => candidate?.name === "zfe_brand_header")?.element;
  if (header?._zfeTagline) header._zfeTagline.textContent = translation.tagline;

  node.setDirtyCanvas?.(true, true);
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function setEmulsionLanguageForAllNodes(sourceNode, code) {
  const language = saveEmulsionLanguage(code);
  for (const node of ACTIVE_EMULSION_NODES) applyEmulsionLanguage(node, language);
  if (sourceNode) applyEmulsionLanguage(sourceNode, language);
}

function activateEmulsionLocalization(node) {
  if (!isEmulsionNode(node)) return false;
  ACTIVE_EMULSION_NODES.add(node);
  return applyEmulsionLanguage(node, loadEmulsionLanguage());
}

function isEmulsionNode(node) {
  return nodeClassName(node) === NODE_TYPE ||
    node?.constructor?.nodeData?.name === NODE_TYPE ||
    node?.title === "Zuanfilm Emulsion";
}

function getMovieAtlasHeaderConfig(node) {
  const className = nodeClassName(node) || node?.constructor?.nodeData?.name;
  if (className === TOP_COLOR_MOVIE_FILMS_NODE_TYPE || node?.title === "Top Color Movie Films") {
    return {
      widgetName: "zftcmf_brand_header",
      markerName: "__zuanfilmTopColorMovieFilmsHeaderAdded",
      wordmark: "TOP COLOR MOVIE FILMS",
      tagline: "100 CURATED CINEMATIC COLOR REFERENCES",
      ariaLabel: "Zuanfilm — Top Color Movie Films, 100 curated cinematic color references",
    };
  }
  if (className === NINETIES_MOVIE_FILMS_NODE_TYPE || node?.title === "90s Movie Films") {
    return {
      widgetName: "zfnmf_brand_header",
      markerName: "__zuanfilmNinetiesMovieFilmsHeaderAdded",
      wordmark: "90S MOVIE FILMS",
      tagline: "100 CURATED 1990s CINEMATIC COLOR REFERENCES",
      ariaLabel: "Zuanfilm — 90s Movie Films, 100 curated 1990s cinematic color references",
    };
  }
  if (className === TOP_HORROR_MOVIES_NODE_TYPE || node?.title === "Top Horror Movies") {
    return {
      widgetName: "zthm_brand_header",
      markerName: "__zuanfilmTopHorrorMoviesHeaderAdded",
      wordmark: "TOP HORROR MOVIES",
      tagline: "100 CURATED HORROR CINEMA REFERENCES",
      ariaLabel: "Zuanfilm — Top Horror Movies, 100 curated horror cinema references",
    };
  }
  if (className === TOP_ACTION_MOVIES_NODE_TYPE || node?.title === "Top Action Movies") {
    return {
      widgetName: "ztam_brand_header",
      markerName: "__zuanfilmTopActionMoviesHeaderAdded",
      wordmark: "TOP ACTION MOVIES",
      tagline: "100 CURATED ACTION CINEMA REFERENCES",
      ariaLabel: "Zuanfilm — Top Action Movies, 100 curated action cinema references",
    };
  }
  if (className === SCI_FI_MOVIES_NODE_TYPE || node?.title === "Sci-Fi Movies") {
    return {
      widgetName: "zsfm_brand_header",
      markerName: "__zuanfilmSciFiMoviesHeaderAdded",
      wordmark: "SCI-FI MOVIES",
      tagline: "150 HIGH-VARIATION SCIENCE-FICTION COLOR REFERENCES",
      ariaLabel: "Zuanfilm — Sci-Fi Movies, 150 high-variation science-fiction color and tone references",
    };
  }
  return null;
}

function isMovieAtlasNode(node) {
  return getMovieAtlasHeaderConfig(node) !== null;
}

function createTopColorMovieFilmsBrandHeader(config = {}) {
  // A distinct silver/white cinema identity. It shares the Emulsion Orbitron
  // display face but uses a clean film-gate frame instead of Matrix phosphor.
  ensureOrbitronStylesheet();
  const header = document.createElement("div");
  header.style.position = "relative";
  header.style.display = "flex";
  header.style.flexDirection = "column";
  header.style.alignItems = "center";
  header.style.justifyContent = "center";
  header.style.gap = "5px";
  header.style.width = "100%";
  header.style.minWidth = "0";
  header.style.height = `${ATLAS_BRAND_HEADER_HEIGHT}px`;
  header.style.minHeight = `${ATLAS_BRAND_HEADER_HEIGHT}px`;
  header.style.maxHeight = `${ATLAS_BRAND_HEADER_HEIGHT}px`;
  header.style.flex = `0 0 ${ATLAS_BRAND_HEADER_HEIGHT}px`;
  header.style.boxSizing = "border-box";
  header.style.margin = "0";
  header.style.padding = "8px 20px 9px";
  header.style.overflow = "hidden";
  header.style.isolation = "isolate";
  header.style.background = [
    "radial-gradient(ellipse at 50% 48%, rgba(220,232,248,0.105), transparent 62%)",
    "linear-gradient(112deg, rgba(255,255,255,0.025), transparent 34%, rgba(173,194,220,0.055) 72%, transparent)",
    "linear-gradient(180deg, rgba(10,14,21,0.02), rgba(4,7,12,0.24))",
  ].join(", ");
  header.style.borderBottom = "1px solid rgba(233,240,249,0.16)";

  const frame = document.createElement("div");
  frame.setAttribute("aria-hidden", "true");
  frame.style.position = "absolute";
  frame.style.inset = "7px 9px";
  frame.style.pointerEvents = "none";
  frame.style.borderTop = "1px solid rgba(239,245,252,0.10)";
  frame.style.borderBottom = "1px solid rgba(239,245,252,0.07)";
  frame.style.zIndex = "0";

  const makeCorner = (top, left) => {
    const corner = document.createElement("span");
    corner.setAttribute("aria-hidden", "true");
    corner.style.position = "absolute";
    corner.style.width = "13px";
    corner.style.height = "10px";
    corner.style.top = top ? "0" : "auto";
    corner.style.bottom = top ? "auto" : "0";
    corner.style.left = left ? "0" : "auto";
    corner.style.right = left ? "auto" : "0";
    corner.style.borderTop = top ? "1px solid rgba(244,248,253,0.58)" : "none";
    corner.style.borderBottom = top ? "none" : "1px solid rgba(244,248,253,0.34)";
    corner.style.borderLeft = left ? "1px solid rgba(244,248,253,0.58)" : "none";
    corner.style.borderRight = left ? "none" : "1px solid rgba(244,248,253,0.58)";
    return corner;
  };
  frame.append(makeCorner(true, true), makeCorner(true, false), makeCorner(false, true), makeCorner(false, false));

  const topLabel = document.createElement("div");
  topLabel.textContent = "CINEMA COLOR ARCHIVE";
  topLabel.style.position = "relative";
  topLabel.style.zIndex = "1";
  topLabel.style.fontFamily = '"Courier New", monospace';
  topLabel.style.fontSize = "8px";
  topLabel.style.fontWeight = "600";
  topLabel.style.letterSpacing = "0.22em";
  topLabel.style.paddingLeft = "0.22em";
  topLabel.style.color = "#D9E0EA";
  topLabel.style.opacity = "0.82";
  topLabel.style.whiteSpace = "nowrap";

  const wordmark = document.createElement("div");
  wordmark.textContent = config.wordmark || "TOP COLOR MOVIE FILMS";
  wordmark.style.position = "relative";
  wordmark.style.zIndex = "1";
  wordmark.style.fontFamily = '"Orbitron", "Rajdhani", "Bahnschrift Light SemiCondensed", sans-serif';
  wordmark.style.fontSize = "13.2px";
  wordmark.style.fontWeight = "500";
  wordmark.style.letterSpacing = "0.085em";
  wordmark.style.paddingLeft = "0.085em";
  wordmark.style.textTransform = "uppercase";
  wordmark.style.fontStretch = "normal";
  wordmark.style.width = "max-content";
  wordmark.style.maxWidth = "100%";
  wordmark.style.flexShrink = "0";
  wordmark.style.whiteSpace = "nowrap";
  wordmark.style.textAlign = "center";
  wordmark.style.transform = "none";
  wordmark.style.lineHeight = "1";
  wordmark.style.color = "#F4F6FA";
  wordmark.style.textShadow = "0 0 9px rgba(224,235,249,0.22), 0 1px 1px rgba(0,0,0,0.55)";

  const lightLine = document.createElement("div");
  lightLine.setAttribute("aria-hidden", "true");
  lightLine.style.position = "relative";
  lightLine.style.zIndex = "1";
  lightLine.style.width = "46%";
  lightLine.style.height = "1px";
  lightLine.style.flexShrink = "0";
  lightLine.style.background = "linear-gradient(90deg, transparent, rgba(235,242,251,0.62), transparent)";
  lightLine.style.boxShadow = "0 0 5px rgba(228,238,250,0.18)";

  const tagline = document.createElement("div");
  tagline.textContent = config.tagline || "100 CURATED CINEMATIC COLOR REFERENCES";
  tagline.style.position = "relative";
  tagline.style.zIndex = "1";
  tagline.style.fontFamily = '"Courier New", monospace';
  tagline.style.fontSize = "7px";
  tagline.style.fontWeight = "600";
  tagline.style.letterSpacing = "0.17em";
  tagline.style.paddingLeft = "0.17em";
  tagline.style.color = "#C7D0DC";
  tagline.style.opacity = "0.86";
  tagline.style.textAlign = "center";
  tagline.style.whiteSpace = "nowrap";

  header.append(frame, topLabel, wordmark, lightLine, tagline);
  header.setAttribute("role", "img");
  header.setAttribute("aria-label", config.ariaLabel || "Zuanfilm — Top Color Movie Films, 100 curated cinematic color references");
  return header;
}

function addMovieAtlasBrandHeader(node) {
  const config = getMovieAtlasHeaderConfig(node);
  if (!config) return false;
  const widgets = Array.isArray(node.widgets) ? node.widgets : [];
  let widget = widgets.find((candidate) => candidate?.name === config.widgetName);
  if (!widget) {
    if (typeof node.addDOMWidget !== "function") {
      console.warn(`[Zuanfilm.Emulsion][Atlases] Cannot mount the ${config.wordmark} header: addDOMWidget() is unavailable.`);
      return false;
    }
    try {
      widget = node.addDOMWidget(config.widgetName, "custom", createTopColorMovieFilmsBrandHeader(config), {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => ATLAS_BRAND_HEADER_HEIGHT,
        getMaxHeight: () => ATLAS_BRAND_HEADER_HEIGHT,
        getHeight: () => ATLAS_BRAND_HEADER_HEIGHT,
        margin: 0,
      });
    } catch (error) {
      console.error(`[Zuanfilm.Emulsion][Atlases] Failed to create the ${config.wordmark} header.`, error);
      return false;
    }
  }
  if (!widget) return false;

  // Rebind the non-serialized DOM references when the extension is reloaded
  // while a graph is already open. The widget itself remains the same and is
  // never added to workflow serialization.
  const controlElement = widget.element;
  if (controlElement) {
    node.__zfeResetButton = controlElement._zfeResetButton || node.__zfeResetButton || null;
    node.__zfeLanguageSelect = controlElement._zfeLanguageSelect || node.__zfeLanguageSelect || null;
    node.__zfeLanguageIcon = controlElement._zfeLanguageIcon || node.__zfeLanguageIcon || null;
  }

  widget.computeSize = (width) => [
    Number(width) || Number(node.size?.[0]) || 0,
    ATLAS_BRAND_HEADER_HEIGHT,
  ];
  widget.computeLayoutSize = () => ({
    minWidth: 0,
    minHeight: ATLAS_BRAND_HEADER_HEIGHT,
    maxHeight: ATLAS_BRAND_HEADER_HEIGHT,
  });

  const currentWidgets = Array.isArray(node.widgets) ? node.widgets : widgets;
  const index = currentWidgets.findIndex((candidate) => candidate?.name === config.widgetName);
  if (index > 0) {
    const [headerWidget] = currentWidgets.splice(index, 1);
    currentWidgets.unshift(headerWidget);
  }
  node[config.markerName] = true;
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function addEmulsionResetControl(node) {
  if (!isEmulsionNode(node)) return false;
  const widgets = Array.isArray(node.widgets) ? node.widgets : [];
  let widget = widgets.find((candidate) => candidate?.name === "zfe_reset_defaults");
  if (!widget) {
    if (typeof node.addDOMWidget !== "function") {
      console.warn("[Zuanfilm.Emulsion] Cannot mount the reset control: this ComfyUI node does not expose addDOMWidget().");
      return false;
    }
    try {
      widget = node.addDOMWidget("zfe_reset_defaults", "custom", createEmulsionResetControl(node), {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => EMULSION_RESET_WIDGET_HEIGHT,
        getMaxHeight: () => EMULSION_RESET_WIDGET_HEIGHT,
        getHeight: () => EMULSION_RESET_WIDGET_HEIGHT,
        margin: 0,
      });
    } catch (error) {
      console.error("[Zuanfilm.Emulsion] Failed to create the reset control DOM widget.", error);
      return false;
    }
  }
  if (!widget) return false;

  widget.computeSize = (width) => [
    Number(width) || Number(node.size?.[0]) || 0,
    EMULSION_RESET_WIDGET_HEIGHT,
  ];
  widget.computeLayoutSize = () => ({
    minWidth: 0,
    minHeight: EMULSION_RESET_WIDGET_HEIGHT,
    maxHeight: EMULSION_RESET_WIDGET_HEIGHT,
  });

  const currentWidgets = Array.isArray(node.widgets) ? node.widgets : widgets;
  const headerIndex = currentWidgets.findIndex((candidate) => candidate?.name === "zfe_brand_header");
  const resetIndex = currentWidgets.findIndex((candidate) => candidate?.name === "zfe_reset_defaults");
  if (headerIndex >= 0 && resetIndex >= 0 && resetIndex !== headerIndex + 1) {
    const [resetWidget] = currentWidgets.splice(resetIndex, 1);
    currentWidgets.splice(headerIndex + 1, 0, resetWidget);
  }
  node.__zuanfilmEmulsionResetControlAdded = true;
  return true;
}

function addEmulsionBrandHeader(node) {
  if (!isEmulsionNode(node)) return false;
  ensureEmulsionMinimumWidth(node);

  const widgets = Array.isArray(node.widgets) ? node.widgets : [];
  let widget = widgets.find((candidate) => candidate?.name === "zfe_brand_header");
  if (!widget) {
    if (typeof node.addDOMWidget !== "function") {
      console.warn("[Zuanfilm.Emulsion] Cannot mount the brand header: this ComfyUI node does not expose addDOMWidget().");
      return false;
    }
    try {
      widget = node.addDOMWidget("zfe_brand_header", "custom", createEmulsionBrandHeader(), {
        serialize: false,
        hideOnZoom: false,
        getMinHeight: () => EMULSION_BRAND_HEADER_HEIGHT,
        getMaxHeight: () => EMULSION_BRAND_HEADER_HEIGHT,
        getHeight: () => EMULSION_BRAND_HEADER_HEIGHT,
        margin: 0,
      });
    } catch (error) {
      console.error("[Zuanfilm.Emulsion] Failed to create the brand header DOM widget.", error);
      return false;
    }
  }
  if (!widget) return false;

  const headerElement = widget.element;
  headerElement?._zfeStartMatrixRain?.();
  if (typeof headerElement?._zfeDisposeMatrixRain === "function") {
    node.__zuanfilmEmulsionMatrixRainDispose = headerElement._zfeDisposeMatrixRain;
  }

  // ComfyUI has both the legacy LiteGraph sizing path and the newer Vue-node
  // layout path. Set both APIs so the non-serialized header receives its own
  // fixed row in either renderer instead of silently collapsing to zero height.
  widget.computeSize = (width) => [
    Number(width) || Number(node.size?.[0]) || 0,
    EMULSION_BRAND_HEADER_HEIGHT,
  ];
  widget.computeLayoutSize = () => ({
    minWidth: 0,
    minHeight: EMULSION_BRAND_HEADER_HEIGHT,
    maxHeight: EMULSION_BRAND_HEADER_HEIGHT,
  });

  const currentWidgets = Array.isArray(node.widgets) ? node.widgets : widgets;
  const index = currentWidgets.findIndex((candidate) => candidate?.name === "zfe_brand_header");
  if (index > 0) {
    const [headerWidget] = currentWidgets.splice(index, 1);
    currentWidgets.unshift(headerWidget);
  }
  node.__zuanfilmEmulsionBrandHeaderAdded = true;
  addEmulsionResetControl(node);
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

app.registerExtension({
  name: "ZuanfilmEmulsion.InternalCalibrationAndSpaceMigration",
  // Use the extension-level lifecycle hook as the primary installation path.
  // This remains reliable even when a frontend build or another extension
  // wraps/overrides the node class's onNodeCreated method.
  nodeCreated(node) {
    if (isMovieAtlasNode(node)) {
      addMovieAtlasBrandHeader(node);
      applyInvertedSelectorStyle(node, "film");
      installInvertedSelectorDrawGuard(node, "film");
      installZuanfilmHoverTips(node);
      return;
    }
    if (isEmulsionNode(node)) {
      installZuanfilmHoverTips(node);
      migratePublicInputNames(node);
      renameLegacySharpnessInput(node);
      applyInvertedSelectorStyle(node, "mode");
      installInvertedSelectorDrawGuard(node, "mode");
      chainFilmEmulsionAvailability(node);
      const mounted = addEmulsionBrandHeader(node);
      if (!mounted && !node?.__zuanfilmEmulsionBrandHeaderAdded) {
        console.warn(
          "[Zuanfilm.Emulsion] Brand header lifecycle matched the node, but DOM-widget mounting did not complete.",
          { type: node?.type, comfyClass: node?.comfyClass, hasAddDOMWidget: typeof node?.addDOMWidget === "function" },
        );
      }
      activateEmulsionLocalization(node);
    }
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name === "ZuanfilmVaeCalibration") {
      const originalConfigure = nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure = function (...args) {
        const result = originalConfigure?.apply(this, args);
        queueCompositeProfileMigration(this, "calibration");
        return result;
      };
      const originalGraphConfigured = nodeType.prototype.onGraphConfigured;
      nodeType.prototype.onGraphConfigured = function (...args) {
        const result = originalGraphConfigured?.apply(this, args);
        queueCompositeProfileMigration(this, "calibration");
        return result;
      };
      return;
    }
    if (MOVIE_ATLAS_NODE_TYPES.has(nodeData.name)) {
      // Recover the inverted white/dark selector row through the native node
      // lifecycle as well as the extension nodeCreated hook. This keeps all
      // five Atlas nodes consistent across supported ComfyUI lifecycle paths.
      const originalAtlasCreated = nodeType.prototype.onNodeCreated;
      nodeType.prototype.onNodeCreated = function (...args) {
        const result = originalAtlasCreated?.apply(this, args);
        addMovieAtlasBrandHeader(this);
        applyInvertedSelectorStyle(this, "film");
        installInvertedSelectorDrawGuard(this, "film");
        installZuanfilmHoverTips(this);
        return result;
      };
      return;
    }
    if (nodeData.name !== NODE_TYPE) return;

    wrapEmulsionMinimumWidth(nodeType);
    const originalCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function (...args) {
      const result = originalCreated?.apply(this, args);
      migratePublicInputNames(this);
      renameLegacySharpnessInput(this);
      applyInvertedSelectorStyle(this, "mode");
      installInvertedSelectorDrawGuard(this, "mode");
      chainFilmEmulsionAvailability(this);
      addEmulsionBrandHeader(this);
      activateEmulsionLocalization(this);
      for (const name of ["antiAI_space", "Soft / Sharp"]) {
        chainWidgetCallback(this, widgetByName(this, name));
      }
      const scaleVersion = widgetByName(this, "control_scale_version");
      if (scaleVersion) scaleVersion.value = 6;
      queueRefresh(this);
      return result;
    };

    const originalConnectionsChange = nodeType.prototype.onConnectionsChange;
    nodeType.prototype.onConnectionsChange = function (...args) {
      const result = originalConnectionsChange?.apply(this, args);
      queueRefresh(this);
      return result;
    };

    const originalConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function (...args) {
      const result = originalConfigure?.apply(this, args);
      migratePublicInputNames(this);
      renameLegacySharpnessInput(this);
      migrateLegacyControlScale(this);
      chainFilmEmulsionAvailability(this);
      // Configuration may restore canonical widget labels after nodeCreated;
      // reapply the browser-local language only after workflow migrations.
      activateEmulsionLocalization(this);
      queueCompositeProfileMigration(this, "film");
      queueLegacyCalibrationMigration(this);
      queueRefresh(this, true);
      return result;
    };

    const originalGraphConfigured = nodeType.prototype.onGraphConfigured;
    nodeType.prototype.onGraphConfigured = function (...args) {
      const result = originalGraphConfigured?.apply(this, args);
      migratePublicInputNames(this);
      renameLegacySharpnessInput(this);
      migrateLegacyControlScale(this);
      chainFilmEmulsionAvailability(this);
      activateEmulsionLocalization(this);
      queueCompositeProfileMigration(this, "film");
      queueLegacyCalibrationMigration(this);
      queueRefresh(this, true);
      return result;
    };

    const originalRemoved = nodeType.prototype.onRemoved;
    nodeType.prototype.onRemoved = function (...args) {
      ACTIVE_EMULSION_NODES.delete(this);
      this.__zuanfilmEmulsionMatrixRainDispose?.();
      this.__zuanfilmEmulsionMatrixRainDispose = null;
      return originalRemoved?.apply(this, args);
    };
  },
});
