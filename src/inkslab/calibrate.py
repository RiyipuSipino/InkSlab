"""Calibration helpers for choosing a target width from a Ming source."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from fontTools.ttLib import TTFont

from .analysis import _stroke_sample
from .font import check_supported_font
from .params import REFERENCE_UPEM
from .samples import CALIBRATION_TEXT

DEFAULT_SAMPLE_TEXT = CALIBRATION_TEXT


@dataclass
class Calibration:
    source: str
    source_upem: float
    ppem: int
    glyphs_used: int
    vertical_median: float
    horizontal_median: float
    diagonal_median: float
    target_v_reference: float
    target_scale: float

    def as_dict(self) -> dict:
        return asdict(self)


def _font_medians(font: TTFont, chars: str, ppem: int):
    cmap = font.getBestCmap()
    glyf = font["glyf"]
    glyphset = font.getGlyphSet()
    h_all, v_all, d_all = [], [], []
    used = 0
    for ch in dict.fromkeys(chars):
        gn = cmap.get(ord(ch))
        if gn is None:
            continue
        glyph = glyf[gn]
        if glyph.numberOfContours <= 0:
            continue
        h, v, d, _ = _stroke_sample(
            glyph, glyphset, ppem=ppem, em=float(font["head"].unitsPerEm))
        if v:
            v_all.append(float(np.median(v)))
            used += 1
        if h:
            h_all.append(float(np.median(h)))
        if d:
            d_all.append(float(np.median(d)))
    return h_all, v_all, d_all, used


def calibrate_font(font_path: str, chars: str | None = None,
                   ppem: int = 512, target_scale: float = 1.0) -> Calibration:
    """Measure per-glyph median stroke widths of a source Ming font.

    The vertical median is the default target because it is the stable
    "main stem" statistic used throughout InkSlab.  Results are reported in
    *native* font units and the target is also normalized to the reference
    2048-unit design space.
    """
    font = TTFont(font_path, lazy=True)
    check_supported_font(font)
    upem = float(font["head"].unitsPerEm)
    chars = chars or DEFAULT_SAMPLE_TEXT
    h_all, v_all, d_all, used = _font_medians(font, chars, ppem)
    if not v_all:
        raise ValueError(
            "no vertical stroke samples were found in the calibration text; "
            "provide --sample-chars that is present in the font")
    v_med = float(np.median(v_all))
    h_med = float(np.median(h_all)) if h_all else 0.0
    d_med = float(np.median(d_all)) if d_all else 0.0
    target_reference = v_med * (REFERENCE_UPEM / upem) * target_scale
    font.close()
    return Calibration(
        source=font_path,
        source_upem=upem,
        ppem=ppem,
        glyphs_used=used,
        vertical_median=v_med,
        horizontal_median=h_med,
        diagonal_median=d_med,
        target_v_reference=target_reference,
        target_scale=target_scale,
    )


def suggest_target_reference(font_path: str, chars: str | None = None,
                             ppem: int = 512,
                             target_scale: float = 1.0) -> float:
    """Return only the reference-space target for a source font."""
    return calibrate_font(font_path, chars=chars, ppem=ppem,
                          target_scale=target_scale).target_v_reference
