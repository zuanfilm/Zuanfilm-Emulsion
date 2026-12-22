// SPDX-FileCopyrightText: 2026 Zuanfilm
// SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
// No license is granted to Anthropic, PBC or its Affiliates.
// Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

import { app } from "../../scripts/app.js";
import { installZuanfilmHoverTips } from "./zuanfilm_hover_tips.js";

const NODE_TYPE = "ZuanfilmAtlasSwitch";
const INPUT_RE = /^input_(\d+)$/;
const SELECT_WIDGET = "selected_atlas";
const LOOK_PICKER_WIDGET = "selected_look_picker_v1";
const LOOK_SELECTOR_WIDGET_NAMES = [
  "film",
  "film_stock",
  "entry",
  "entry_id",
  "selected_entry",
  "selected_entry_id",
  "atlas_entry",
  "atlas_entry_id",
];
const KNOWN_ATLAS_LABELS = {
  ZuanfilmTopColorMovieFilms: "Top Color Movie Films",
  ZuanfilmNinetiesMovieFilms: "90s Movie Films",
  ZuanfilmTopHorrorMovies: "Top Horror Movies",
  ZuanfilmTopActionMovies: "Top Action Movies",
  ZuanfilmSciFiMovies: "Sci-Fi Movies",
};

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
  try { displayValue = this._displayValue; } catch (_) { displayValue = undefined; }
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
    ctx.font = `${Number(this.options?.font_size) || 12}px Arial, sans-serif`;
    ctx.textBaseline = "middle";
    ctx.textAlign = "left";
    ctx.fillStyle = palette.secondary_text_color;
    ctx.fillText(label, left + 27, centerY, Math.max(0, right - left - 100));
    ctx.textAlign = "right";
    ctx.fillStyle = palette.text_color;
    ctx.fillText(String(displayValue ?? ""), right - 24, centerY, Math.max(0, right - left - 100));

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
  const target = widget(node, widgetName);
  if (!target) return false;
  // Install an explicit draw() renderer. ComfyUI canvas rendering dispatches
  // draw() first when present, so a drawWidget-only palette override can be
  // bypassed by adopted/legacy widget implementations.
  if (target.draw !== drawInvertedSelectorRow) target.draw = drawInvertedSelectorRow;
  target.__zfeInvertedSelectorStyle = true;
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

function isEmulsionNode(node) {
  return node && (node.comfyClass === "ZuanfilmEmulsion" || node.type === "ZuanfilmEmulsion" ||
    node.constructor?.type === "ZuanfilmEmulsion" || node.title === "Zuanfilm Emulsion");
}

function syncSwitchWidthToEmulsion(node) {
  if (!node || node.__zfeWidthSyncInProgress) return false;
  const graph = node.graph || app.graph;
  const output = (node.outputs || []).find((item) => item?.name === "Film Atlas" || item?.type === "LCS_DESC") || (node.outputs || [])[0];
  const linkedIds = Array.isArray(output?.links) ? output.links : [];
  const candidates = [];
  for (const linkId of linkedIds) {
    const link = linkById(graph, linkId);
    if (!link) continue;
    const targetId = link.target_id ?? link.targetId ?? link[3];
    const target = graph?.getNodeById?.(targetId);
    if (isEmulsionNode(target) && !candidates.includes(target)) candidates.push(target);
  }
  // Some ComfyUI builds expose graph links but do not retain output.links.
  // Resolve those links directly before falling back to a single-node graph.
  if (!candidates.length) {
    const rawLinks = graph?.links instanceof Map
      ? [...graph.links.values()]
      : Array.isArray(graph?.links) ? graph.links : Object.values(graph?.links || {});
    for (const link of rawLinks) {
      const originId = link?.origin_id ?? link?.originId ?? link?.[1];
      if (String(originId) !== String(node.id)) continue;
      const targetId = link?.target_id ?? link?.targetId ?? link?.[3];
      const target = graph?.getNodeById?.(targetId);
      if (isEmulsionNode(target) && !candidates.includes(target)) candidates.push(target);
    }
  }
  // A single Emulsion node is an unambiguous fallback for partially wired
  // graphs; with multiple unrelated Emulsion nodes, do not guess a target.
  if (!candidates.length) {
    const all = (graph?._nodes || []).filter(isEmulsionNode);
    if (all.length === 1) candidates.push(all[0]);
  }
  if (candidates.length !== 1) return false;
  const targetWidth = Number(candidates[0]?.size?.[0]) || 0;
  const currentWidth = Number(node.size?.[0]) || 0;
  const computed = node.computeSize?.();
  const computedHeight = Number(Array.isArray(computed) ? computed[1] : 0) || 0;
  const currentHeight = Number(node.size?.[1]) || 0;
  const targetHeight = Math.max(computedHeight, currentHeight, 160);
  const nextWidth = targetWidth > 0 ? targetWidth : currentWidth;
  if (nextWidth <= 0 || (Math.abs(nextWidth - currentWidth) < 0.5 &&
      Math.abs(targetHeight - currentHeight) < 0.5)) return false;
  node.__zfeWidthSyncInProgress = true;
  try {
    node.setSize?.([nextWidth, targetHeight]);
    if (!node.setSize) node.size = [nextWidth, targetHeight];
  } finally {
    node.__zfeWidthSyncInProgress = false;
  }
  node.graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
  return true;
}

function atlasInputs(node) {
  return (node.inputs || [])
    .map((input, index) => ({ input, index }))
    .filter(({ input }) => INPUT_RE.test(String(input?.name || "")))
    .sort((a, b) => {
      const ai = Number(String(a.input.name).match(INPUT_RE)?.[1] || 0);
      const bi = Number(String(b.input.name).match(INPUT_RE)?.[1] || 0);
      return ai - bi;
    });
}

function selectedKey(value) {
  const matches = [...String(value || "").matchAll(/\binput_(\d+)\b/gi)];
  return matches.length ? `input_${matches[matches.length - 1][1]}` : null;
}

function widget(node, name) {
  return (node.widgets || []).find((item) => String(item?.name || "") === name);
}

function linkById(graph, linkId) {
  if (linkId == null) return null;
  const links = graph?.links;
  if (links instanceof Map) return links.get(linkId) || null;
  if (Array.isArray(links)) return links.find((link) => link?.id === linkId || link?.[0] === linkId) || null;
  return links?.[linkId] || null;
}

function sourceNodeForInput(node, input) {
  if (input?.link == null) return null;
  const graph = node.graph || app.graph;
  const link = linkById(graph, input.link);
  if (!link) return null;
  const originId = link.origin_id ?? link.originId ?? link[1];
  return graph?.getNodeById?.(originId) || null;
}

function normalizeLabel(raw) {
  let value = String(raw || "").trim();
  value = value.replace(/^Zuanfilm\s+/i, "");
  return value || "Atlas source";
}

function sourceTitle(node, input, index) {
  const source = sourceNodeForInput(node, input);
  if (!source) return `Connect Atlas ${index}`;
  const type = String(source.comfyClass || source.type || source.constructor?.type || "");
  const known = KNOWN_ATLAS_LABELS[type];
  const rawTitle = String(source.title || "").trim();
  if (rawTitle && rawTitle !== type && rawTitle !== "Node") return normalizeLabel(rawTitle);
  if (known) return known;
  const display = source.constructor?.nodeData?.display_name || source.constructor?.title;
  if (display) return normalizeLabel(display);
  if (type) return normalizeLabel(type.replace(/([a-z])([A-Z])/g, "$1 $2"));
  return `Atlas ${index}`;
}

function addAtlasInput(node, index) {
  node.addInput(`input_${index}`, "LCS_DESC", {
    label: `Connect Atlas ${index}`,
    tooltip: "Connect any Zuanfilm or external Atlas that emits LCS_DESC. A new socket appears after the final socket is connected.",
  });
}

function normalizeSockets(node) {
  let slots = atlasInputs(node);
  if (!slots.length) {
    addAtlasInput(node, 1);
    slots = atlasInputs(node);
  }

  // Keep exactly one empty trailing socket so adding another Atlas is a single
  // connection gesture. Remove only redundant empty sockets at the tail.
  while (slots.length > 1) {
    const last = slots[slots.length - 1];
    const previous = slots[slots.length - 2];
    if (last.input.link == null && previous.input.link == null) {
      node.removeInput(last.index);
      slots = atlasInputs(node);
    } else {
      break;
    }
  }

  slots = atlasInputs(node);
  if (slots.length && slots[slots.length - 1].input.link != null) {
    const lastNumber = Number(String(slots[slots.length - 1].input.name).match(INPUT_RE)?.[1] || slots.length);
    addAtlasInput(node, lastNumber + 1);
    slots = atlasInputs(node);
  }

  for (const { input, index } of slots) {
    const n = Number(String(input.name).match(INPUT_RE)?.[1] || index + 1);
    const label = input.link == null ? `Connect Atlas ${n}` : sourceTitle(node, input, n);
    input.label = label;
    input.name = `input_${n}`; // Stable backend key; never renumber connected sockets.
    input.tooltip = input.link == null
      ? "Connect an LCS_DESC Atlas. A new socket appears after the final socket is connected."
      : `Descriptor source: ${label}. The selected LCS_DESC is passed through unchanged.`;
  }
}

function ensureSelectionDropdown(node) {
  const existing = widget(node, SELECT_WIDGET);
  if (!existing) return null;
  if (existing.type === "combo" && Array.isArray(existing.options?.values)) return existing;

  // A backend STRING is prompt-valid for arbitrary dynamic option values. The
  // frontend must replace it with a real combo, not merely mutate `type`.
  const oldIndex = (node.widgets || []).indexOf(existing);
  const oldValue = existing.value;
  const oldOptions = existing.options && typeof existing.options === "object" ? existing.options : {};
  if (oldIndex >= 0) node.widgets.splice(oldIndex, 1);

  const initialValues = Array.isArray(oldOptions.values) && oldOptions.values.length
    ? oldOptions.values : ["Connect an Atlas"];
  const callback = () => {
    if (!node.__zfeAtlasSwitchSuppressEvents) {
      const key = selectedKey(widget(node, SELECT_WIDGET)?.value);
      if (key && key !== node.__zfeAtlasSwitchLastRecordedInput) {
        node.__zfeAtlasSwitchLastRecordedInput = key;
        recordSwitchEvent(node, "atlas_selection_changed");
      }
    }
    requestAnimationFrame(() => refreshSelectedLookPicker(node, true));
    node.setDirtyCanvas?.(true, true);
    node.graph?.setDirtyCanvas?.(true, true);
  };
  const created = node.addWidget("combo", SELECT_WIDGET, oldValue || initialValues[0], callback, {
    values: initialValues,
    serialize: true,
  });
  const dropdown = created && created.name === SELECT_WIDGET ? created : widget(node, SELECT_WIDGET);
  if (!dropdown) return null;

  // Preserve the original serialized widget position when replacing STRING.
  const newIndex = (node.widgets || []).indexOf(dropdown);
  if (oldIndex >= 0 && newIndex >= 0 && newIndex !== oldIndex) {
    node.widgets.splice(newIndex, 1);
    node.widgets.splice(Math.min(oldIndex, node.widgets.length), 0, dropdown);
  }
  dropdown.options = { ...(dropdown.options || {}), values: initialValues, serialize: true };
  if (!dropdown.tooltip) dropdown.tooltip = "Choose one connected Atlas source. Only the selected LCS_DESC is passed through unchanged.";
  if (dropdown.options && !dropdown.options.tooltip) dropdown.options.tooltip = dropdown.tooltip;
  applyInvertedSelectorStyle(node, SELECT_WIDGET);
  return dropdown;
}

function selectedAtlasSource(node) {
  const key = selectedKey(widget(node, SELECT_WIDGET)?.value);
  if (!key) return null;
  const slot = atlasInputs(node).find(({ input }) => String(input?.name || "") === key);
  return slot ? sourceNodeForInput(node, slot.input) : null;
}


function metadataWidget(node, name) {
  return widget(node, name);
}

function syncSwitchMetadata(node) {
  const source = selectedAtlasSource(node);
  const sourceId = source?.id == null ? "" : String(source.id);
  const switchId = node?.id == null ? "" : String(node.id);
  const sourceWidget = metadataWidget(node, "selected_source_node_id");
  const switchWidget = metadataWidget(node, "switch_node_id");
  const typeWidget = metadataWidget(node, "selected_source_node_type");
  const atlasIdWidget = metadataWidget(node, "selected_source_atlas_id");
  const sourceType = source ? String(source.comfyClass || source.type || source.constructor?.type || "") : "";
  const atlasIds = {
    ZuanfilmTopColorMovieFilms: "top_color_movie_films",
    ZuanfilmNinetiesMovieFilms: "nineties_movie_films",
    ZuanfilmTopHorrorMovies: "top_horror_movies",
    ZuanfilmTopActionMovies: "top_action_movies",
    ZuanfilmSciFiMovies: "sci_fi_movies",
  };
  const atlasId = atlasIds[sourceType] || (sourceType ? sourceType.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase() : "");
  if (sourceWidget) sourceWidget.value = sourceId;
  if (switchWidget) switchWidget.value = switchId;
  if (typeWidget) typeWidget.value = sourceType;
  if (atlasIdWidget) atlasIdWidget.value = atlasId;
}

function recordSwitchEvent(node, eventName, extra = {}) {
  if (!node || node.__zfeAtlasSwitchSuppressEvents) return;
  const sequenceWidget = metadataWidget(node, "switch_event_sequence");
  if (!sequenceWidget) return;
  let sequence = [];
  try {
    const parsed = JSON.parse(String(sequenceWidget.value || "[]"));
    if (Array.isArray(parsed)) sequence = parsed.filter((entry) => entry && typeof entry === "object");
  } catch (_) {}
  const key = selectedKey(widget(node, SELECT_WIDGET)?.value);
  const source = selectedAtlasSource(node);
  const slots = atlasInputs(node);
  const slot = slots.find(({ input }) => String(input?.name || "") === key);
  const sourceTitleValue = slot ? sourceTitle(node, slot.input, Number(key?.split("_")[1] || 0)) : "";
  const sourceType = source ? String(source.comfyClass || source.type || source.constructor?.type || "") : "";
  const atlasIds = {
    ZuanfilmTopColorMovieFilms: "top_color_movie_films",
    ZuanfilmNinetiesMovieFilms: "nineties_movie_films",
    ZuanfilmTopHorrorMovies: "top_horror_movies",
    ZuanfilmTopActionMovies: "top_action_movies",
    ZuanfilmSciFiMovies: "sci_fi_movies",
  };
  sequence.push({
    sequence: sequence.length + 1,
    event: eventName,
    selected_input: key,
    source_node_id: source?.id == null ? null : String(source.id),
    source_node_type: sourceType || null,
    atlas_id: atlasIds[sourceType] || (sourceType ? sourceType.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase() : null),
    source_label: sourceTitleValue || null,
    ...extra,
    timestamp_utc: new Date().toISOString(),
  });
  sequenceWidget.value = JSON.stringify(sequence.slice(-100));
  syncSwitchMetadata(node);
  node.setDirtyCanvas?.(true, true);
  node.graph?.setDirtyCanvas?.(true, true);
}

function optionValues(sourceWidget) {
  const values = sourceWidget?.options?.values || sourceWidget?.options?.options || [];
  return values
    .map((item) => item?.value ?? item)
    .filter((value) => value != null)
    .map((value) => String(value));
}

function lookSelectorWidget(source) {
  if (!source) return null;
  for (const name of LOOK_SELECTOR_WIDGET_NAMES) {
    const candidate = widget(source, name);
    if (candidate && optionValues(candidate).length) return candidate;
  }
  return null;
}

function graphDirty(node) {
  const graph = node?.graph || app.graph;
  graph?.setDirtyCanvas?.(true, true);
  app.canvas?.setDirty?.(true, true);
}

function ensureLookPicker(node) {
  if (node.__zuanfilmAtlasSwitchLookPicker) return node.__zuanfilmAtlasSwitchLookPicker;
  if (typeof node.addDOMWidget !== "function") return null;

  const root = document.createElement("div");
  root.style.cssText = "box-sizing:border-box;width:100%;padding:4px 7px 6px;display:grid;grid-template-columns:82px minmax(0,1fr);gap:7px;align-items:center;background:rgba(16,20,26,.34);";
  const label = document.createElement("label");
  label.textContent = "Selected Look";
  label.style.cssText = "font:11px sans-serif;color:#b6c2cf;";
  const select = document.createElement("select");
  select.style.cssText = "box-sizing:border-box;width:100%;min-width:0;height:26px;padding:3px 6px;border:1px solid #465365;border-radius:4px;background:#171d25;color:#e0e7ef;font:11px sans-serif;";
  select.addEventListener("mousedown", (event) => event.stopPropagation());
  select.addEventListener("pointerdown", (event) => event.stopPropagation());
  select.addEventListener("change", () => {
    const source = selectedAtlasSource(node);
    const selector = lookSelectorWidget(source);
    if (!source || !selector) return;
    const nextValue = String(select.value);
    if (!optionValues(selector).includes(nextValue)) return;
    if (String(selector.value ?? "") !== nextValue) {
      selector.value = nextValue;
      recordSwitchEvent(node, "look_selection_changed", { selected_look_label: nextValue });
      try { selector.callback?.(nextValue, app.canvas, source, app); } catch (error) {
        console.warn("[Zuanfilm.Emulsion][AtlasSwitch] Upstream Atlas selector callback failed.", error);
      }
      source.setDirtyCanvas?.(true, true);
      graphDirty(source);
    }
    refreshSelectedLookPicker(node, true);
    node.setDirtyCanvas?.(true, true);
    graphDirty(node);
  });
  root.append(label, select);
  const dom = node.addDOMWidget(LOOK_PICKER_WIDGET, "ZuanfilmEmulsion/AtlasSwitchLookPickerV1", root, {
    serialize: false,
    hideOnZoom: true,
    getValue: () => "",
    setValue: () => {},
    getMinHeight: () => 38,
    getMaxHeight: () => 52,
    getHeight: () => 38,
    margin: 0,
  });
  node.__zuanfilmAtlasSwitchLookPicker = { root, label, select, dom, lastState: null };
  return node.__zuanfilmAtlasSwitchLookPicker;
}

function refreshSelectedLookPicker(node, force = false) {
  const picker = ensureLookPicker(node);
  if (!picker) return;
  const source = selectedAtlasSource(node);
  const selector = lookSelectorWidget(source);
  const values = optionValues(selector);
  const selectedValue = String(selector?.value ?? "");
  const usable = !!(source && selector && values.length);

  picker.select.disabled = !usable;
  const sourceKey = usable ? String(source.id ?? source.comfyClass ?? source.type ?? "atlas") : "none";
  const options = usable ? values : [source ? "No look selector available" : "Select a connected Atlas"];
  const optionsKey = options.join("\u001f");
  if (picker.sourceKey !== sourceKey || picker.optionsKey !== optionsKey) {
    picker.select.options.length = 0;
    for (const value of options) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = value;
      picker.select.appendChild(option);
    }
    picker.sourceKey = sourceKey;
    picker.optionsKey = optionsKey;
  }
  // Do not steal focus or overwrite a choice while the user is interacting.
  if (usable && document.activeElement !== picker.select) {
    picker.select.value = values.includes(selectedValue) ? selectedValue : values[0];
  }
  picker.select.title = usable
    ? `Changes the ${String(selector.name || "look")} selector on ${String(source.title || source.comfyClass || "selected Atlas")}.`
    : "Select a connected Atlas exposing a standard film/look combo selector.";
  const state = usable ? `${sourceKey}:${selectedValue}` : "none";
  const changed = picker.lastState !== state;
  picker.lastState = state;
  return changed || force;
}

function updateSelectionWidget(node) {
  const current = ensureSelectionDropdown(node);
  if (!current) return;
  const currentKey = selectedKey(current.value);
  const connected = atlasInputs(node).filter(({ input }) => input.link != null);
  const choices = connected.map(({ input, index }) => {
    const n = Number(String(input.name).match(INPUT_RE)?.[1] || index + 1);
    const label = String(input.label || sourceTitle(node, input, n));
    return { key: `input_${n}`, value: `${label} (input_${n})` };
  });
  const values = choices.length ? choices.map((choice) => choice.value) : ["Connect an Atlas"];
  const previous = Array.isArray(current.options?.values) ? current.options.values : [];
  const valuesChanged = previous.length !== values.length || previous.some((value, index) => value !== values[index]);
  current.options = { ...(current.options || {}), values, serialize: true };

  let nextValue = choices.find((choice) => choice.key === currentKey)?.value;
  if (!nextValue) nextValue = values[0];
  if (valuesChanged || current.value !== nextValue) {
    current.value = nextValue;
    node.__zfeAtlasSwitchSuppressEvents = true;
    try { current.callback?.(nextValue, node, current); } catch (_) {}
    node.__zfeAtlasSwitchSuppressEvents = false;
  }
  const key = selectedKey(current.value);
  if (key) node.__zfeAtlasSwitchLastRecordedInput = key;
  syncSwitchMetadata(node);
}

function refresh(node) {
  if (!node || (node.comfyClass !== NODE_TYPE && node.type !== NODE_TYPE && node.constructor?.type !== NODE_TYPE)) return;
  normalizeSockets(node);
  const connectedSnapshot = atlasInputs(node)
    .filter(({ input }) => input.link != null)
    .map(({ input }) => String(input.name))
    .sort((a, b) => Number(a.split("_")[1]) - Number(b.split("_")[1]));
  const previousSnapshot = node.__zfeAtlasSwitchConnectedSnapshot;
  if (Array.isArray(previousSnapshot)) {
    const before = new Set(previousSnapshot);
    const after = new Set(connectedSnapshot);
    for (const key of connectedSnapshot) {
      if (!before.has(key)) recordSwitchEvent(node, "atlas_connected", { connected_input: key });
    }
    for (const key of previousSnapshot) {
      if (!after.has(key)) recordSwitchEvent(node, "atlas_disconnected", { disconnected_input: key });
    }
  } else if (connectedSnapshot.length) {
    recordSwitchEvent(node, "atlas_connections_observed", { connected_input_keys: connectedSnapshot });
  }
  node.__zfeAtlasSwitchConnectedSnapshot = connectedSnapshot;
  updateSelectionWidget(node);
  applyInvertedSelectorStyle(node, SELECT_WIDGET);
  installInvertedSelectorDrawGuard(node, SELECT_WIDGET);
  syncSwitchMetadata(node);
  ensureLookPicker(node);
  refreshSelectedLookPicker(node, false);
  installZuanfilmHoverTips(node);
  syncSwitchWidthToEmulsion(node);
  node.setDirtyCanvas?.(true, true);
}

app.registerExtension({
  name: "ZuanfilmEmulsion.AtlasSwitchV1",
  nodeCreated(node) {
    if (node?.comfyClass === NODE_TYPE || node?.type === NODE_TYPE || node?.constructor?.type === NODE_TYPE) {
      installZuanfilmHoverTips(node);
      requestAnimationFrame(() => refresh(node));
    }
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    // Refresh labels when a connected LCS_DESC-producing Atlas is renamed.
    const outputs = nodeData.output || nodeData.outputs || nodeData.output_types || [];
    const emitsLcsDesc = Array.isArray(outputs) && outputs.includes("LCS_DESC");
    const atlasLike = emitsLcsDesc || /Atlas/i.test(String(nodeData.name || ""));
    if (atlasLike && !nodeType.prototype.__zfeAtlasSwitchTitleHook) {
      const previousTitleChange = nodeType.prototype.onTitleChange;
      nodeType.prototype.onTitleChange = function () {
        const result = previousTitleChange?.apply(this, arguments);
        const source = this;
        requestAnimationFrame(() => {
          for (const candidate of app.graph?._nodes || []) {
            if (candidate.comfyClass !== NODE_TYPE && candidate.type !== NODE_TYPE && candidate.constructor?.type !== NODE_TYPE) continue;
            if (atlasInputs(candidate).some(({ input }) => sourceNodeForInput(candidate, input) === source)) refresh(candidate);
          }
        });
        return result;
      };
      nodeType.prototype.__zfeAtlasSwitchTitleHook = true;
    }

    if (nodeData.name === "ZuanfilmEmulsion") {
      const previousResize = nodeType.prototype.onResize;
      nodeType.prototype.onResize = function () {
        const result = previousResize?.apply(this, arguments);
        requestAnimationFrame(() => {
          for (const candidate of app.graph?._nodes || []) {
            if (candidate.comfyClass === NODE_TYPE || candidate.type === NODE_TYPE || candidate.constructor?.type === NODE_TYPE) {
              syncSwitchWidthToEmulsion(candidate);
            }
          }
        });
        return result;
      };
      return;
    }
    if (nodeData.name !== NODE_TYPE) return;
    const originalCreated = nodeType.prototype.onNodeCreated;
    const originalConfigure = nodeType.prototype.onConfigure;
    const originalConnections = nodeType.prototype.onConnectionsChange;

    nodeType.prototype.onNodeCreated = function () {
      const result = originalCreated?.apply(this, arguments);
      requestAnimationFrame(() => refresh(this));
      return result;
    };
    nodeType.prototype.onConfigure = function () {
      const result = originalConfigure?.apply(this, arguments);
      requestAnimationFrame(() => refresh(this));
      return result;
    };
    nodeType.prototype.onConnectionsChange = function () {
      const result = originalConnections?.apply(this, arguments);
      requestAnimationFrame(() => refresh(this));
      return result;
    };
  },
});

// Mirror direct changes made on an upstream Atlas' own selector without owning
// or duplicating its catalog. This only reads local graph/widget state.
setInterval(() => {
  try {
    for (const node of app.graph?._nodes || []) {
      if (node.comfyClass === NODE_TYPE || node.type === NODE_TYPE || node.constructor?.type === NODE_TYPE) {
        refreshSelectedLookPicker(node, false);
        syncSwitchWidthToEmulsion(node);
      }
    }
  } catch (_) {}
}, 700);
