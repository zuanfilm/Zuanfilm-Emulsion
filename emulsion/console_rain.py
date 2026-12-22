# SPDX-FileCopyrightText: 2026 Zuanfilm
# SPDX-License-Identifier: LicenseRef-APACHE-2.0NC-1.0
# No license is granted to Anthropic, PBC or its Affiliates.
# Redistributions, derivatives and sublicenses must retain full, unmodified Section 2 of LICENSE.

"""Matrix-inspired console presentation for LCS calibration diagnostics.

The renderer emits static glyph panels and phosphor-styled diagnostic records.
It never rewrites terminal cursor lines, installs or replaces global logging
handlers, changes the first/original diagnostic text, or touches image-processing
data. During calibration only, an exact-message filter may fold consecutive
duplicate Dynamic-VRAM INFO records into one Katakana summary. It is active by
default; set ``LCS_DIGITAL_RAIN=0`` before launching ComfyUI to opt out.
"""
from __future__ import annotations

import hashlib
import logging
import os
import random
import re
import weakref
from contextlib import contextmanager
from functools import wraps

_GLYPHS = (
    "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄ"
    "ﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ"
    "0123456789"
)

# ANSI 256-color green phosphor palette, from dim trails to a bright leading glyph.
_DARK = 22
_TRAIL = 28
_MID = 34
_BRIGHT = 46
_PHOSPHOR = 157
_RESET = "\033[0m"
_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_DYNAMIC_VRAM_RE = re.compile(
    r"^Model (?P<model>.+?) prepared for dynamic VRAM loading\.", re.IGNORECASE
)
_INSTALLED_LOGGERS: weakref.WeakSet[logging.Logger] = weakref.WeakSet()
_CONSOLE_BRAND_TITLE = "[ZuanFilm eMuLSioN]"


def _enabled() -> bool:
    """Return False only when the user explicitly opts out."""
    value = os.environ.get("LCS_DIGITAL_RAIN", "1").strip().lower()
    return value not in {"0", "false", "no", "off", "disable", "disabled"}


def _color(code: int, *, bold: bool = False) -> str:
    prefix = "1;" if bold else ""
    return f"\033[{prefix}38;5;{code}m"


def _rain_title(stage: str, *, color: bool) -> str:
    safe_stage = " ".join(str(stage).replace("\n", " ").replace("\r", " ").split())
    safe_stage = safe_stage[:72] or "CALIBRATION"
    title = f"{_CONSOLE_BRAND_TITLE} {safe_stage}"
    return f"{_color(_BRIGHT, bold=True)}{title}{_RESET}" if color else title


def digital_rain_panel(
    stage: str,
    *,
    seed: str = "",
    width: int = 58,
    rows: int = 6,
    color: bool = True,
) -> str:
    """Build a deterministic, colored vertical-glyph panel for one stage."""
    width = max(24, min(72, int(width)))
    rows = max(3, min(8, int(rows)))
    safe_stage = " ".join(str(stage).replace("\n", " ").replace("\r", " ").split())
    safe_stage = safe_stage[:72] or "CALIBRATION"

    digest = hashlib.blake2s(
        f"{safe_stage}\0{seed}".encode("utf-8"), digest_size=8
    ).digest()
    rng = random.Random(int.from_bytes(digest, "big"))

    cells: list[list[tuple[str, int, bool]]] = [
        [(" ", _DARK, False) for _ in range(width)] for _ in range(rows)
    ]
    for column in range(width):
        head = rng.randrange(0, max(1, rows - 2))
        tail_length = rng.randint(2, rows - head)
        for row in range(rows):
            distance = row - head
            if distance == 0:
                glyph, shade, bold = rng.choice(_GLYPHS), _PHOSPHOR, True
            elif 0 < distance < tail_length:
                glyph = rng.choice(_GLYPHS)
                if distance == 1:
                    shade, bold = _BRIGHT, False
                elif distance == 2:
                    shade, bold = _MID, False
                else:
                    shade, bold = _TRAIL, False
            elif rng.random() < 0.38:
                glyph, shade, bold = rng.choice(_GLYPHS), _DARK, False
            else:
                continue
            cells[row][column] = (glyph, shade, bold)

    lines = [_rain_title(safe_stage, color=color)]
    for row in cells:
        if not color:
            lines.append("".join(glyph for glyph, _shade, _bold in row))
            continue
        pieces: list[str] = []
        active_style: tuple[int, bool] | None = None
        for glyph, shade, bold in row:
            style = (shade, bold)
            if style != active_style:
                pieces.append(_color(shade, bold=bold))
                active_style = style
            pieces.append(glyph)
        pieces.append(_RESET)
        lines.append("".join(pieces))
    return "\n".join(lines)


def digital_rain_record(
    message: str,
    *,
    seed: str = "",
    color: bool = True,
    style: str = "phosphor",
) -> str:
    """Render a diagnostic line in one of the ZuanFilm eMuLSioN console treatments.

    ``phosphor`` is the brighter calibration-record treatment. ``diffuse`` is
    intentionally quieter: a few dim, scattered half-width glyphs precede the
    message and the message itself uses only dark-to-mid green shades. In both
    styles, the complete original message remains intact after the decorative
    marker and ANSI escape sequences are removed.
    """
    message = str(message)
    if not color:
        return message
    if style not in {"phosphor", "diffuse"}:
        raise ValueError(f"Unsupported Digital Rain record style: {style!r}.")

    digest = hashlib.blake2s(
        f"{message}\0{seed}\0{style}".encode("utf-8", errors="replace"), digest_size=8
    ).digest()
    rng = random.Random(int.from_bytes(digest, "big"))

    if style == "diffuse":
        # Muted shades echo the scattered, low-intensity glyphs in the user's
        # reference sample. The brightest shade stays well below the banner's
        # phosphor leader so bridge telemetry remains visually secondary.
        diffuse_palette = (_DARK, _TRAIL, _DARK, _MID, _TRAIL, _DARK, 40)
        marker_palette = (_DARK, _TRAIL, _MID)
        pieces: list[str] = []
        for index in range(4):
            shade = marker_palette[(digest[index] + index) % len(marker_palette)]
            pieces.extend((_color(shade), rng.choice(_GLYPHS), _RESET))
            # Uneven gaps make the glyphs feel like scattered, diffuse particles
            # instead of a compact badge stuck to the diagnostic.
            pieces.append(" " * rng.randint(1, 3))
        tokens = re.split(r"(\s+)", message)
        for token_index, token in enumerate(tokens):
            if not token:
                continue
            if token.isspace():
                pieces.extend((_color(_DARK), token, _RESET))
                continue
            if token.startswith("[Zuanfilm.Emulsion]") or token == "OUTPUT_NORMALIZED":
                shade = _MID
            elif token.startswith(("operation=", "layout=", "normalized_shape=")):
                shade = 40
            elif token.startswith(("raw_shape=", "samples=", "frames_per_sample=")):
                shade = _TRAIL
            else:
                shade = diffuse_palette[(digest[token_index % len(digest)] + token_index) % len(diffuse_palette)]
            pieces.extend((_color(shade), token, _RESET))
        return "".join(pieces)

    palette = (_DARK, _TRAIL, _MID, _MID, _BRIGHT, _BRIGHT, _MID, _TRAIL)
    lead_index = rng.randrange(len(message)) if message else 0

    # A phosphor-bright half-width Katakana marker gives each diagnostic line
    # a rain-stream identity without replacing any diagnostic characters.
    pieces = [_color(_PHOSPHOR, bold=True), rng.choice(_GLYPHS[:42]), _RESET, " "]
    active_color: int | None = None
    for index, char in enumerate(message):
        if index == lead_index:
            shade, bold = _PHOSPHOR, True
        elif char.isspace():
            shade, bold = _DARK, False
        elif char in "[]():,=/._-":
            shade, bold = _BRIGHT, False
        else:
            shade, bold = palette[(index + (digest[0] % len(palette))) % len(palette)], False
        if shade != active_color or bold:
            pieces.append(_color(shade, bold=bold))
            active_color = shade
        pieces.append(char)
    pieces.append(_RESET)
    return "".join(pieces)


class _CalibrationRainFilter(logging.Filter):
    """Style only structured INFO records emitted by LCS calibration modules."""

    _MODULES = {"calibration", "sharpness"}

    def filter(self, record: logging.LogRecord) -> bool:
        if not _enabled() or "NO_COLOR" in os.environ:
            return True
        if record.levelno != logging.INFO:
            return True

        message = record.getMessage()
        if "\033[" in message:
            return True

        # Decoder success telemetry is deliberately softer than calibration
        # records. Keep failures and all other bridge events in ordinary form
        # so errors remain visually prominent and maximally readable.
        if record.module == "vae_bridge":
            bridge_prefix = "[Zuanfilm.Emulsion][bridge][decode] "
            if not message.startswith(bridge_prefix):
                return True
            if not message.startswith((
                bridge_prefix + "OUTPUT_NORMALIZED",
                bridge_prefix + "INPUT_ADAPTED",
            )):
                return True
            record.msg = digital_rain_record(
                message, seed="bridge-decode", color=True, style="diffuse"
            )
            record.args = ()
            return True

        if record.module not in self._MODULES:
            return True
        if not message.startswith(("[Zuanfilm.Emulsion][calibration]", "[Zuanfilm.Emulsion][sharpness]")):
            return True

        record.msg = digital_rain_record(message, seed=record.module, color=True)
        record.args = ()
        return True


def _install_calibration_rain_filter(logger: logging.Logger) -> None:
    """Attach a local filter once; never modify root or ComfyUI loggers."""
    if logger not in _INSTALLED_LOGGERS:
        logger.addFilter(_CalibrationRainFilter())
        _INSTALLED_LOGGERS.add(logger)


def emit_calibration_rain(
    logger: logging.Logger,
    stage: str,
    *,
    seed: str = "",
) -> bool:
    """Log one rain panel and style subsequent LCS calibration INFO records."""
    if not _enabled():
        return False
    _install_calibration_rain_filter(logger)
    logger.info("%s", digital_rain_panel(stage, seed=seed, color="NO_COLOR" not in os.environ))
    return True


class _RepeatedDynamicVramFilter(logging.Filter):
    """Collapse consecutive duplicate ComfyUI dynamic-VRAM preparation records.

    The first record is emitted unchanged. Further identical records are held
    back and represented by one branded glyph line when the repetition run
    ends. The filter is attached only temporarily to existing console stream
    handlers while LCS calibration is executing.
    """

    def __init__(self, handler: logging.Handler) -> None:
        super().__init__()
        self._handler = handler
        self._last_message: str | None = None
        self._repeat_count = 0

    def _flush(self) -> None:
        if self._last_message is None or self._repeat_count <= 0:
            self._last_message = None
            self._repeat_count = 0
            return

        original_message = self._last_message
        repeat_count = self._repeat_count
        self._last_message = None
        self._repeat_count = 0

        match = _DYNAMIC_VRAM_RE.match(original_message)
        model = match.group("model") if match else "model"
        seed = f"{original_message}\0{repeat_count}"
        digest = hashlib.blake2s(seed.encode("utf-8", errors="replace"), digest_size=8).digest()
        rng = random.Random(int.from_bytes(digest, "big"))
        glyph_stream = "".join(rng.choice(_GLYPHS) for _ in range(36))
        summary = (
            f"{_CONSOLE_BRAND_TITLE} {glyph_stream} "
            f"×{repeat_count} duplicate {model} preparation lines collapsed."
        )
        summary = digital_rain_record(
            summary, seed=seed, color="NO_COLOR" not in os.environ
        )
        record = logging.LogRecord(
            name="Zuanfilm.Emulsion",
            level=logging.INFO,
            pathname=__file__,
            lineno=0,
            msg=summary,
            args=(),
            exc_info=None,
        )
        # The marker makes the summary pass through this same handler filter
        # without being interpreted as another dynamic-VRAM preparation log.
        record._lcs_digital_rain_summary = True
        self._handler.handle(record)

    def flush(self) -> None:
        """Emit a pending run summary before the filter is removed."""
        self._flush()

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "_lcs_digital_rain_summary", False):
            return True

        if record.levelno != logging.INFO:
            self._flush()
            return True

        message = record.getMessage()
        match = _DYNAMIC_VRAM_RE.match(message)
        if match:
            if self._last_message == message:
                self._repeat_count += 1
                return False

            # A different model-preparation line starts a new run. Flush the
            # previous run before allowing the new first occurrence through.
            self._flush()
            self._last_message = message
            self._repeat_count = 0
            return True

        # Any intervening message terminates the consecutive duplicate run.
        self._flush()
        return True


def _active_console_handlers() -> tuple[logging.Handler, ...]:
    """Find current console stream handlers without modifying logger topology."""
    loggers: list[logging.Logger] = [logging.getLogger()]
    for candidate in logging.Logger.manager.loggerDict.values():
        if isinstance(candidate, logging.Logger):
            loggers.append(candidate)

    handlers: list[logging.Handler] = []
    seen: set[int] = set()
    for logger in loggers:
        for handler in logger.handlers:
            if not isinstance(handler, logging.StreamHandler):
                continue
            # FileHandler subclasses StreamHandler; preserve file logs verbatim.
            if isinstance(handler, logging.FileHandler):
                continue
            identity = id(handler)
            if identity not in seen:
                seen.add(identity)
                handlers.append(handler)
    return tuple(handlers)


@contextmanager
def calibration_console_dedup_scope(handlers=None):
    """Temporarily collapse repeated Dynamic-VRAM preparation lines in console output.

    Only exact consecutive records beginning with ComfyUI's
    ``Model <name> prepared for dynamic VRAM loading.`` form are affected.
    File handlers, warnings/errors with different text, non-matching output and
    all console messages outside the calibration scope remain untouched.
    """
    if not _enabled():
        yield
        return

    active_handlers = tuple(handlers) if handlers is not None else _active_console_handlers()
    filters: list[tuple[logging.Handler, _RepeatedDynamicVramFilter]] = []
    for handler in active_handlers:
        if isinstance(handler, logging.FileHandler):
            continue
        if not isinstance(handler, logging.StreamHandler):
            continue
        repeat_filter = _RepeatedDynamicVramFilter(handler)
        handler.addFilter(repeat_filter)
        filters.append((handler, repeat_filter))

    try:
        yield
    finally:
        # Flush while the filter is still installed, then detach it.
        for handler, repeat_filter in filters:
            repeat_filter.flush()
            handler.removeFilter(repeat_filter)


def deduplicate_dynamic_vram_during_calibration(function):
    """Decorator that scopes duplicate preparation-line collapse to calibration."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        with calibration_console_dedup_scope():
            return function(*args, **kwargs)
    return wrapped
