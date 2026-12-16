"""Fine-terminal preservation audit.

For every flat terminal cap detected in the source glyph, the tool renders
the source and the generated master in a small half-disk on the outward
side of the cap and reports how much ink was added.  A value of zero means
the cap tip was left at its source shape.

This metric is diagnostic rather than a proof of equality: nearby strokes
can still grow into the measurement half-disk in very tight designs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from fontTools.ttLib import TTFont

from . import geometry, preview
from .grow import find_terminal_caps
from .measure import probe_chord, probe_clearance, probe_half_widths, sample_edges
from .raster import make_raster


@dataclass
class CapRow:
    char: str
    cap: int
    center: list[float]
    radius: float
    added_ratio: float


@dataclass
class TerminalAudit:
    source: str
    out: str
    ppem: int
    cap_count: int
    max_added_ratio: float
    mean_added_ratio: float
    rows: list[CapRow] = field(default_factory=list)

    def as_dict(self) -> dict:
        data = asdict(self)
        return data


def _source_caps(font, ch, params, ppem):
    """Return (midpoint, radius, outward normal) for every cap in a glyph."""
    cmap = font.getBestCmap()
    if ord(ch) not in cmap:
        return []
    glyph = font["glyf"][cmap[ord(ch)]]
    if glyph.numberOfContours <= 0:
        return []
    contours = geometry.contours_from_glyph(glyph)
    source_clean = geometry.clean_path(geometry.contours_to_path(contours))
    contours = geometry.contours_from_path(source_clean)
    geometry.detect_corners(contours)
    em = float(font["head"].unitsPerEm)
    raster = make_raster(contours, ppem=ppem, upem=em, ss=1)
    samples = sample_edges(contours, raster, em=em)
    probe_half_widths(samples, raster, em=em)
    probe_chord(samples, raster, em=em)
    probe_clearance(samples, raster, em=em)
    result = []
    for cap, a, b, _ca, _cb in find_terminal_caps(contours, params, em=em):
        mid = 0.5 * (a.pos + b.pos)
        radius = 0.25 * cap.length()
        normal = (cap.samples[0].normal if cap.samples
                  else np.zeros(2))
        result.append((mid, float(radius), normal))
    return result


def _added_ink_ratio(src_glyph, out_glyph, box, radius, outward, ppem,
                     em_src, em_out):
    src_cs = geometry.contours_from_glyph(src_glyph)
    out_cs = geometry.contours_from_glyph(out_glyph)
    a = preview.render_contours(src_cs, box, ppem, ss=3, em=em_src)
    b = preview.render_contours(out_cs, box, ppem, ss=3, em=em_out)
    xmin, _ymin, _xmax, ymax = box
    scale = ppem / em_src
    cx = (0.5 * (box[0] + box[2]) - xmin) * scale
    cy = (ymax - 0.5 * (box[1] + box[3])) * scale
    yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
    rr = radius * scale
    disk = ((xx - cx) ** 2 + (yy - cy) ** 2) <= rr * rr
    outward_px = np.array([float(outward[0]), -float(outward[1])])
    side = (xx - cx) * outward_px[0] + (yy - cy) * outward_px[1]
    half = disk & (side >= 0.0)
    added = np.clip(b - a, 0.0, 1.0)
    return float(added[half].mean()) if half.any() else 0.0


def audit_terminals(source_path: str, out_path: str, params, chars: str,
                    ppem: int = 384, render_ppem: int = 1200) -> TerminalAudit:
    """Measure terminal-cap preservation for a source/output pair.

    ``params`` must already be scaled to the source font's units (the same
    object used by a build).  ``chars`` should be the text used for the
    comparison; characters missing from either cmap are skipped.
    """
    src = TTFont(source_path, lazy=True)
    out = TTFont(out_path, lazy=True)
    if "glyf" not in src or "glyf" not in out:
        raise ValueError("terminal audit requires static glyf TrueType fonts")
    src_cmap = src.getBestCmap()
    out_cmap = out.getBestCmap()
    em_src = float(src["head"].unitsPerEm)
    em_out = float(out["head"].unitsPerEm)
    if abs(em_src - em_out) > 1e-9:
        raise ValueError("source and output fonts must use the same unitsPerEm")
    rows = []
    for ch in dict.fromkeys(chars):
        if ord(ch) not in src_cmap or ord(ch) not in out_cmap:
            continue
        source_glyph = src["glyf"][src_cmap[ord(ch)]]
        output_glyph = out["glyf"][out_cmap[ord(ch)]]
        for i, (mid, radius, normal) in enumerate(
                _source_caps(src, ch, params, ppem)):
            box = (float(mid[0] - radius), float(mid[1] - radius),
                   float(mid[0] + radius), float(mid[1] + radius))
            ratio = _added_ink_ratio(
                source_glyph, output_glyph, box, radius, normal,
                render_ppem, em_src, em_out)
            rows.append(CapRow(
                char=ch,
                cap=i,
                center=[round(float(mid[0]), 1), round(float(mid[1]), 1)],
                radius=round(radius, 1),
                added_ratio=round(ratio, 6),
            ))
    rows.sort(key=lambda r: r.added_ratio, reverse=True)
    result = TerminalAudit(
        source=source_path,
        out=out_path,
        ppem=ppem,
        cap_count=len(rows),
        max_added_ratio=rows[0].added_ratio if rows else 0.0,
        mean_added_ratio=(float(np.mean([r.added_ratio for r in rows]))
                          if rows else 0.0),
        rows=rows,
    )
    src.close()
    out.close()
    return result
