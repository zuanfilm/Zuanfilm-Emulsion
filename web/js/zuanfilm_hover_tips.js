// SPDX-FileCopyrightText: 2026 Zuanfilm
// SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
// No license is granted to Anthropic, PBC or its Affiliates.
// Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

const TOOLTIP_DELAY_MS = 280;
const TOOLTIP_MAX_WIDTH = 380;

function localeFor(owner) {
  const candidates = [
    owner?.locale,
    owner?.language,
    owner?.options?.locale,
    owner?.node?.properties?.locale,
    owner?.node?.properties?.language,
    owner?.properties?.locale,
    owner?.properties?.language,
    typeof navigator !== "undefined" ? navigator.language : null,
  ];
  const value = candidates.find((item) => typeof item === "string" && item.trim());
  return String(value || "en").trim().replace(/_/g, "-").toLowerCase();
}

function localizedValue(value, owner) {
  const locale = localeFor(owner);
  if (typeof value === "function") {
    try { value = value(owner, locale); } catch (_) { return ""; }
  }
  if (value && typeof value === "object" && !Array.isArray(value)) {
    const language = locale.split("-")[0];
    const keys = [locale, language, "default", "en"];
    const key = keys.find((candidate) => typeof value[candidate] === "string" && value[candidate].trim());
    if (key) value = value[key];
    else value = Object.values(value).find((candidate) => typeof candidate === "string" && candidate.trim());
  }
  if (value == null) return "";
  return String(value).trim();
}

function textValue(value, owner) {
  return localizedValue(value, owner);
}

function tooltipForWidget(widget) {
  return textValue(
    widget?.tooltip ?? widget?.options?.tooltip ?? widget?.config?.tooltip ?? widget?.options?.description,
    widget,
  );
}

function tooltipForInput(input) {
  return textValue(
    input?.tooltip ?? input?.options?.tooltip ?? input?.config?.tooltip ?? input?.options?.description,
    input,
  );
}

function tooltipElement() {
  if (typeof document === "undefined" || !document.body) return null;
  let element = document.getElementById("zfe-hover-tooltip-v1");
  if (element) return element;
  element = document.createElement("div");
  element.id = "zfe-hover-tooltip-v1";
  element.setAttribute("role", "tooltip");
  element.setAttribute("aria-hidden", "true");
  element.style.position = "fixed";
  element.style.zIndex = "2147483000";
  element.style.display = "none";
  element.style.boxSizing = "border-box";
  element.style.maxWidth = `${TOOLTIP_MAX_WIDTH}px`;
  element.style.minWidth = "180px";
  element.style.padding = "10px 12px";
  element.style.border = "1px solid rgba(205,218,232,0.25)";
  element.style.borderRadius = "5px";
  element.style.background = "rgba(12,16,22,0.97)";
  element.style.color = "#EAF0F7";
  element.style.font = "12px/1.48 Inter, Segoe UI, sans-serif";
  element.style.whiteSpace = "pre-wrap";
  element.style.overflowWrap = "anywhere";
  element.style.boxShadow = "0 8px 26px rgba(0,0,0,0.42)";
  element.style.pointerEvents = "none";
  element.style.userSelect = "none";
  document.body.appendChild(element);
  return element;
}

function hideTooltip(node) {
  if (node?._zfeHoverTipTimer) {
    clearTimeout(node._zfeHoverTipTimer);
    node._zfeHoverTipTimer = null;
  }
  const element = node?._zfeHoverTipElement;
  if (element) {
    element.style.display = "none";
    element.setAttribute("aria-hidden", "true");
  }
  node._zfeHoverTipKey = null;
}

function showTooltip(node, content, title, event) {
  if (!content || !event || !Number.isFinite(Number(event.clientX)) || !Number.isFinite(Number(event.clientY))) {
    hideTooltip(node);
    return;
  }
  const key = `${title || ""}\u001f${content}`;
  const element = node._zfeHoverTipElement || tooltipElement();
  if (!element) return;
  node._zfeHoverTipElement = element;
  if (node._zfeHoverTipKey !== key) {
    element.replaceChildren();
    if (title) {
      const heading = document.createElement("div");
      heading.textContent = title;
      heading.style.fontWeight = "700";
      heading.style.letterSpacing = "0.025em";
      heading.style.color = "#FFFFFF";
      heading.style.marginBottom = "4px";
      element.appendChild(heading);
    }
    const body = document.createElement("div");
    body.textContent = content;
    element.appendChild(body);
    node._zfeHoverTipKey = key;
  }
  const pad = 14;
  let left = Number(event.clientX) + pad;
  let top = Number(event.clientY) + pad;
  const width = element.offsetWidth || TOOLTIP_MAX_WIDTH;
  const height = element.offsetHeight || 120;
  const viewportWidth = Number(window.innerWidth) || 1280;
  const viewportHeight = Number(window.innerHeight) || 800;
  if (left + width > viewportWidth - 8) left = Math.max(8, Number(event.clientX) - width - pad);
  if (top + height > viewportHeight - 8) top = Math.max(8, viewportHeight - height - 8);
  element.style.left = `${Math.round(left)}px`;
  element.style.top = `${Math.round(top)}px`;
  element.style.display = "block";
  element.setAttribute("aria-hidden", "false");
}

function rowHeight(widget, node) {
  const values = [widget?.last_height, widget?.height, widget?.options?.height];
  for (const value of values) {
    const number = Number(value);
    if (Number.isFinite(number) && number > 0) return number;
  }
  try {
    const size = widget?.computeSize?.(Number(node?.size?.[0]) || 480);
    const height = Number(Array.isArray(size) ? size[1] : 0);
    if (Number.isFinite(height) && height > 0) return height;
  } catch (_) {}
  return 24;
}

function pointHitsRow(node, pos, widget) {
  if (!Array.isArray(pos) || pos.length < 2) return false;
  const rawY = Number(pos[1]);
  const rowY = Number(widget?.last_y ?? widget?._last_y ?? widget?.y);
  if (!Number.isFinite(rawY) || !Number.isFinite(rowY)) return false;
  const height = rowHeight(widget, node);
  const nodeY = Number(node?.pos?.[1]) || 0;
  // LiteGraph variants expose either node-local or graph-space widget row Y.
  return [rawY, rawY + nodeY].some((y) => y >= rowY - 3 && y <= rowY + height + 3);
}

function hoveredDescription(node, pos) {
  const widgets = Array.isArray(node?.widgets) ? node.widgets : [];
  // Reverse order gives the visually topmost widget priority when rows overlap.
  for (let index = widgets.length - 1; index >= 0; index -= 1) {
    const widget = widgets[index];
    const description = tooltipForWidget(widget);
    if (description && pointHitsRow(node, pos, widget)) {
      const title = String(widget?.label || widget?.localized_name || widget?.name || "Control");
      return { title, description };
    }
  }

  // Socket tips are useful for Atlas wiring and remain independent of widget tips.
  const inputs = Array.isArray(node?.inputs) ? node.inputs : [];
  for (const input of inputs) {
    const description = tooltipForInput(input);
    const inputPos = input?.pos;
    if (!description || !Array.isArray(pos) || !Array.isArray(inputPos)) continue;
    const nodeX = Number(node?.pos?.[0]) || 0;
    const nodeY = Number(node?.pos?.[1]) || 0;
    const candidates = [
      [Number(inputPos[0]), Number(inputPos[1])],
      [Number(inputPos[0]) - nodeX, Number(inputPos[1]) - nodeY],
    ];
    if (candidates.some(([x, y]) =>
      Number.isFinite(x) && Number.isFinite(y) &&
      Math.abs(Number(pos[0]) - x) <= 28 && Math.abs(Number(pos[1]) - y) <= 24
    )) {
      return { title: String(input?.label || input?.name || "Input"), description };
    }
  }
  return null;
}

function installDomTooltip(widget) {
  const element = widget?.element;
  if (!element || typeof element.addEventListener !== "function") return;
  const description = tooltipForWidget(widget);
  if (description && !element.getAttribute?.("data-zfe-tooltip")) {
    element.setAttribute("data-zfe-tooltip", description);
  }
  // Native title remains as an accessibility and non-canvas fallback.
  if (description && !element.getAttribute?.("title")) element.setAttribute("title", description);
}

/** Restore rich hover descriptions on canvas widgets and node sockets. */
export function installZuanfilmHoverTips(node) {
  if (!node || node.__zfeHoverTipsInstalled) return false;
  node.__zfeHoverTipsInstalled = true;
  for (const widget of node.widgets || []) {
    const description = tooltipForWidget(widget);
    if (description) {
      // Preserve metadata across frontend versions that read either property.
      if (typeof widget.tooltip !== "string" || !widget.tooltip.trim()) widget.tooltip = description;
      if (widget.options && typeof widget.options === "object" && !widget.options.tooltip) {
        widget.options.tooltip = description;
      }
    }
    installDomTooltip(widget);
  }
  for (const input of node.inputs || []) {
    const description = tooltipForInput(input);
    if (description && (typeof input.tooltip !== "string" || !input.tooltip.trim())) input.tooltip = description;
  }

  const previousMove = node.onMouseMove;
  node.onMouseMove = function (event, pos, canvas) {
    const result = previousMove?.apply(this, arguments);
    const found = hoveredDescription(this, pos);
    if (!found) {
      hideTooltip(this);
      return result;
    }
    if (this._zfeHoverTipKey === `${found.title || ""}\u001f${found.description}`) {
      showTooltip(this, found.description, found.title, event);
      return result;
    }
    if (this._zfeHoverTipTimer) clearTimeout(this._zfeHoverTipTimer);
    this._zfeHoverTipTimer = setTimeout(() => {
      this._zfeHoverTipTimer = null;
      showTooltip(this, found.description, found.title, this._zfeHoverTipLastEvent || event);
    }, TOOLTIP_DELAY_MS);
    this._zfeHoverTipLastEvent = event;
    return result;
  };

  const previousLeave = node.onMouseLeave;
  node.onMouseLeave = function () {
    hideTooltip(this);
    return previousLeave?.apply(this, arguments);
  };
  const previousOut = node.onMouseOut;
  node.onMouseOut = function () {
    hideTooltip(this);
    return previousOut?.apply(this, arguments);
  };
  const previousRemoved = node.onRemoved;
  node.onRemoved = function () {
    hideTooltip(this);
    return previousRemoved?.apply(this, arguments);
  };
  return true;
}
