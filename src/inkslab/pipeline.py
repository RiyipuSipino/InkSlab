"""Per-glyph target-width emboldening pipeline.

The pipeline is deliberately small and linear::

    contours -> raster -> measurements -> target law -> gray brake
             -> continuity -> acute terminal cluster -> flat-cap cluster
             -> outline offset -> pathops cleanup -> cubic/quadratic output

The result is still a TrueType ``glyf`` outline.  Advance widths, cmap and
layout tables are never touched.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables import ttProgram

from . import geometry
from .grow import (
    apply_acute_terminal_protection,
    apply_bar_consistency,
    apply_terminal_cap_protection,
    compute_target_offsets,
)
from .measure import (
    apply_continuity,
    probe_chord,
    probe_clearance,
    probe_gray,
    probe_half_widths,
    sample_edges,
)
from .raster import make_raster


@dataclass
class GlyphResult:
    name: str
    glyph: object
    changed: bool
    attempts: int
    max_offset: float = 0.0
    mean_offset: float = 0.0
    holes_before: int = 0
    holes_after: int = 0
    nodes: int = 0
    area_before: float = 0.0
    area_after: float = 0.0
    fallback: bool = False
    error: str = ""
    debug: dict = field(default_factory=dict)


def glyph_from_path(path):
    """Convert a pathops path back to a quadratic TrueType glyph."""
    pen = TTGlyphPen(None)
    path.draw(pen)
    g = pen.glyph()
    if g.numberOfContours > 0 and hasattr(g, "coordinates"):
        xs = [p[0] for p in g.coordinates]
        ys = [p[1] for p in g.coordinates]
        g.xMin, g.yMin, g.xMax, g.yMax = min(xs), min(ys), max(xs), max(ys)
    else:
        g.xMin = g.yMin = g.xMax = g.yMax = 0
    g.program = ttProgram.Program()
    g.program.fromBytecode(b"")
    return g


def _path_area(path):
    return abs(path.area)


def _glyph_hole_count(glyph):
    """Count counters on the rounded glyph that will actually be saved."""
    contours = geometry.contours_from_glyph(glyph)
    return geometry.path_hole_count(
        geometry.clean_path(geometry.contours_to_path(contours)))


def _debug_values(contours):
    return {
        "ink": [s.ink for c in contours for e in c.edges for s in e.samples],
        "off": [s.off for c in contours for e in c.edges for s in e.samples],
        "half_width": [s.half_width for c in contours
                       for e in c.edges for s in e.samples],
    }


def bolden_glyph(name, glyph, glyphset, params) -> GlyphResult:
    """Embolden one simple glyph according to ``params``.

    ``params`` must already be resolved for the input font's ``unitsPerEm``
    (see :func:`inkslab.font.scale_params_to_upem`).  Composites and empty
    glyphs are returned unchanged.
    """
    res = GlyphResult(name=name, glyph=glyph, changed=False, attempts=0)
    if glyph.numberOfContours <= 0:
        return res
    try:
        raw_contours = geometry.contours_from_glyph(glyph, glyphset)
        if not raw_contours:
            return res
        em = params.upem
        # Many production CJK fonts store glyphs as overlapping or
        # inconsistently wound contours.  Offset each edge of the *union*,
        # not each original piece independently, or a bar can be offset in
        # opposite directions by two overlapping copies of itself.
        source_clean = geometry.clean_path(
            geometry.contours_to_path(raw_contours))
        contours = geometry.contours_from_path(source_clean)
        if not contours:
            return res
        geometry.detect_corners(contours)
        res.holes_before = geometry.path_hole_count(source_clean)
        res.area_before = _path_area(source_clean)
        res.nodes = sum(len(c.nodes) for c in contours)
        raster = make_raster(contours, ppem=params.ppem, upem=em, ss=params.ss,
                             gray_radius_em=params.gray_radius_em)
        samples = sample_edges(contours, raster, em=em)
        probe_half_widths(samples, raster, em=em)
        probe_chord(samples, raster, em=em)
        probe_gray(samples, raster, em=em)
        probe_clearance(samples, raster, em=em)

        compute_target_offsets(contours, params, em=em)
        apply_continuity(contours, params, em=em)
        apply_acute_terminal_protection(contours, params, em=em)
        apply_terminal_cap_protection(contours, params, em=em)
        apply_bar_consistency(contours, params, em=em)

        for e in (edge for c in contours for edge in c.edges):
            e.base_off0 = e.off0
            e.base_off1 = e.off1

        cleaned = None
        final_glyph = None
        final_holes = None
        scale = 1.0
        attempt = 0
        while True:
            attempt += 1
            for e in (edge for c in contours for edge in c.edges):
                e.off0 = e.base_off0 * scale
                e.off1 = e.base_off1 * scale
            new_contours = geometry.offset_contours(
                contours, limit=max(params.max_offset_em * em, 1.0))
            path = geometry.contours_to_path(new_contours)
            if path.bounds is None:
                raise ValueError("empty path after offset")
            cleaned = geometry.clean_path(path)
            path_holes = geometry.path_hole_count(cleaned)
            candidate = None
            holes = path_holes
            # An outline that still has all its counters after pathops may
            # lose one when its coordinates are rounded to the integer glyf
            # grid.  Only the rounded glyph is what the user receives, so
            # check it whenever there is something to lose.
            if res.holes_before > 0 and path_holes >= res.holes_before:
                candidate = glyph_from_path(cleaned)
                holes = _glyph_hole_count(candidate)
            if holes >= res.holes_before:
                if candidate is None:
                    candidate = glyph_from_path(cleaned)
                final_glyph = candidate
                final_holes = holes
                break
            if attempt > params.max_retries:
                if candidate is None:
                    candidate = glyph_from_path(cleaned)
                    holes = (_glyph_hole_count(candidate)
                             if res.holes_before > 0 else path_holes)
                final_glyph = candidate
                final_holes = holes
                break
            scale *= params.retry_scale

        res.attempts = attempt
        res.holes_after = int(final_holes)
        res.area_after = _path_area(cleaned)
        if (res.holes_after < res.holes_before
                and params.counter_fallback):
            # Pathological, very dense glyph: do not ship a master with a
            # lost counter.  Keeping this one glyph at its source outline is
            # preferable to destroying a counter; the fallback is counted
            # separately in the build statistics.
            res.fallback = True
            res.glyph = glyph
            res.changed = False
            res.holes_after = res.holes_before
            res.area_after = res.area_before
            return res
        offsets = [s.off for c in contours for e in c.edges for s in e.samples]
        if offsets:
            res.max_offset = float(max(offsets))
            res.mean_offset = float(np.mean(offsets))
        res.glyph = final_glyph
        res.changed = res.glyph.numberOfContours > 0
        res.debug = _debug_values(contours)
        return res
    except Exception as exc:  # pragma: no cover - defensive
        if os.environ.get("INKSLAB_DEBUG"):
            raise
        res.error = f"{type(exc).__name__}: {exc}"
        return res
