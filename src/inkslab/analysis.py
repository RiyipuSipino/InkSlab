"""Measurement and audit helpers for a generated InkSlab master.

The same medial-ball / chord estimator used by the grower is used here, so
the reported horizontal and vertical weights describe the font the way the
algorithm saw it.  Areas and counters are measured on the cleaned union
path (pathops), not by summing overlapping contours.
"""

from __future__ import annotations

import json
from collections.abc import Iterable

import numpy as np
from fontTools.ttLib import TTFont

from . import geometry
from .measure import probe_chord, probe_half_widths, sample_edges
from .raster import make_raster


def _stroke_sample(glyph, glyphset, ppem=512, em=2048.0):
    contours = geometry.contours_from_glyph(glyph, glyphset)
    if not contours:
        return [], [], [], None
    path = geometry.clean_path(geometry.contours_to_path(contours))
    contours = geometry.contours_from_path(path)
    if not contours:
        return [], [], [], None
    geometry.detect_corners(contours)
    raster = make_raster(contours, ppem=ppem, upem=em, ss=1)
    samples = sample_edges(contours, raster, em=em)
    probe_half_widths(samples, raster, em=em)
    probe_chord(samples, raster, em=em)
    hh, vv, dd = [], [], []
    for c in contours:
        for e in c.edges:
            for s in e.samples:
                if s.ink <= 0:
                    continue
                nx, ny = abs(float(s.normal[0])), abs(float(s.normal[1]))
                if ny > 0.75:
                    hh.append(float(s.ink))
                elif nx > 0.75:
                    vv.append(float(s.ink))
                else:
                    dd.append(float(s.ink))
    area = abs(float(path.area)) if path.bounds is not None else 0.0
    holes = geometry.path_hole_count(path)
    return hh, vv, dd, (area, holes)


def glyph_metrics(src, out, char, ppem=512):
    cmap_s = src.getBestCmap()
    cmap_o = out.getBestCmap()
    gs_s = src.getGlyphSet()
    gs_o = out.getGlyphSet()
    ns, no = cmap_s.get(ord(char)), cmap_o.get(ord(char))
    if ns is None or no is None:
        return None
    hs, vs, ds, (area_s, holes_s) = _stroke_sample(
        src["glyf"][ns], gs_s, ppem=ppem, em=src["head"].unitsPerEm)
    ho, vo, do, (area_o, holes_o) = _stroke_sample(
        out["glyf"][no], gs_o, ppem=ppem, em=out["head"].unitsPerEm)

    def med(v):
        return float(np.median(v)) if v else 0.0

    gs_glyph = out["glyf"][no]
    adv_s = src["hmtx"][ns][0]
    adv_o = out["hmtx"][no][0]
    return {
        "char": char,
        "h_src": round(med(hs), 1),
        "v_src": round(med(vs), 1),
        "d_src": round(med(ds), 1),
        "h_out": round(med(ho), 1),
        "v_out": round(med(vo), 1),
        "d_out": round(med(do), 1),
        "area_src": round(area_s, 1),
        "area_out": round(area_o, 1),
        "area_ratio": round(area_o / area_s, 3) if area_s else None,
        "holes_src": holes_s,
        "holes_out": holes_o,
        "advance_src": adv_s,
        "advance_out": adv_o,
        "bbox_out": [gs_glyph.xMin, gs_glyph.yMin,
                     gs_glyph.xMax, gs_glyph.yMax],
    }


def audit_font(src_path, out_path, chars: Iterable[str], ppem=512,
               out_json=None):
    src = TTFont(src_path, lazy=True)
    out = TTFont(out_path, lazy=True)
    rows = []
    for ch in "".join(dict.fromkeys(chars)):
        m = glyph_metrics(src, out, ch, ppem=ppem)
        if m is not None:
            rows.append(m)
    hs = [r["h_out"] for r in rows if r["h_out"]]
    vs = [r["v_out"] for r in rows if r["v_out"]]
    h0 = [r["h_src"] for r in rows if r["h_src"]]
    v0 = [r["v_src"] for r in rows if r["v_src"]]
    ratios = [r["area_ratio"] for r in rows if r["area_ratio"]]
    lost = [r for r in rows if r["holes_out"] < r["holes_src"]]
    adv = [r for r in rows if r["advance_out"] != r["advance_src"]]
    report = {
        "src": src_path,
        "out": out_path,
        "ppem": ppem,
        "src_upem": src["head"].unitsPerEm,
        "out_upem": out["head"].unitsPerEm,
        "glyphs": len(rows),
        "h_src_median": round(float(np.median(h0)), 1) if h0 else None,
        "v_src_median": round(float(np.median(v0)), 1) if v0 else None,
        "h_out_median": round(float(np.median(hs)), 1) if hs else None,
        "v_out_median": round(float(np.median(vs)), 1) if vs else None,
        "contrast_out": round(float(np.median(hs) / np.median(vs)), 3)
        if hs and vs else None,
        "h_gain": round(float(np.median(hs) - np.median(h0)), 1)
        if hs and h0 else None,
        "v_gain": round(float(np.median(vs) - np.median(v0)), 1)
        if vs and v0 else None,
        "area_ratio_median": round(float(np.median(ratios)), 3)
        if ratios else None,
        "area_ratio_max": round(float(np.max(ratios)), 3) if ratios else None,
        "lost_counters": [r["char"] for r in lost],
        "advance_mismatch": [r["char"] for r in adv],
        "rows": rows,
    }
    src.close()
    out.close()
    if out_json:
        with open(out_json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
    return report
