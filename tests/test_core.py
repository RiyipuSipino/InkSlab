"""Unit tests for the geometry, measurement and growth law."""

from __future__ import annotations

import numpy as np
from fontTools.pens.ttGlyphPen import TTGlyphPen

from inkslab import geometry
from inkslab.grow import (
    _edge_gray_factor,
    _horizontal_bar_stacks,
    _is_horizontal_edge,
    _parallel_horizontal_stack,
    apply_acute_terminal_protection,
    apply_bar_consistency,
    apply_terminal_cap_protection,
    complexity_factor,
    compute_target_offsets,
    count_horizontal_edges,
    find_terminal_caps,
)
from inkslab.measure import (
    probe_chord,
    probe_clearance,
    probe_gray,
    probe_half_widths,
    sample_edges,
)
from inkslab.params import EngineParams
from inkslab.raster import make_raster


def _rect(pen, x0, y0, x1, y1):
    pen.moveTo((x0, y0))
    pen.lineTo((x0, y1))
    pen.lineTo((x1, y1))
    pen.lineTo((x1, y0))
    pen.closePath()


def _bars(boxes):
    pen = TTGlyphPen(None)
    for box in boxes:
        _rect(pen, *box)
    return pen.glyph()


def _poly(points):
    pen = TTGlyphPen(None)
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()
    return pen.glyph()


def _prepare_glyph(glyph, params):
    contours = geometry.contours_from_glyph(glyph)
    geometry.detect_corners(contours)
    em = 2048.0
    raster = make_raster(contours, params.ppem, em, 1,
                         gray_radius_em=params.gray_radius_em)
    samples = sample_edges(contours, raster, em=em)
    probe_half_widths(samples, raster, em=em)
    probe_chord(samples, raster, em=em)
    probe_gray(samples, raster, em=em)
    probe_clearance(samples, raster, em=em)
    compute_target_offsets(contours, params, em=em)
    return contours


def _prepare(boxes, params):
    return _prepare_glyph(_bars(boxes), params)


def _h_offsets(contours):
    out = []
    for c in contours:
        for e in c.edges:
            if abs(float(e.tangent(0.5)[1])) < 0.3:
                out.append((e.start.pos[1], e.off0))
    return out


def test_thin_grows_more():
    params = EngineParams(
        target_v=142.0,
        target_h_ratio=132.0 / 142.0,
        density_k=0.0,
        clearance_ratio=0.32,
        clearance_q=40.0,
        width_gain_cap=0.90,
        max_offset=120.0,
        ppem=512,
    )
    contours = _prepare([(100, 300, 900, 350), (100, 700, 900, 810)],
                        params)
    offsets = _h_offsets(contours)
    thin = [o for y, o in offsets if y < 500]
    thick = [o for y, o in offsets if y > 500]
    assert thin and thick
    assert min(thin) > max(thick)
    assert min(thin) > 20.0


class _FakeSample:
    def __init__(self, gray):
        self.gray = gray


class _FakeEdge:
    def __init__(self, values):
        self.samples = [_FakeSample(v) for v in values]


def _horizontal_gray(boxes):
    glyph = _bars(boxes)
    contours = geometry.contours_from_glyph(glyph)
    geometry.detect_corners(contours)
    raster = make_raster(contours, ppem=384, upem=2048.0, ss=1,
                         gray_radius_em=0.08)
    samples = sample_edges(contours, raster, em=2048.0)
    probe_gray(samples, raster, em=2048.0)
    values = []
    for contour in contours:
        for edge in contour.edges:
            if (edge.samples and abs(float(edge.tangent(0.5)[1])) < 0.30
                    and edge.length() > 500.0):
                values.append(float(np.mean([s.gray for s in edge.samples])))
    return values


def test_neighborhood_coverage_detects_stacked_bars():
    single = _horizontal_gray([(100, 300, 900, 350)])
    stacked = _horizontal_gray([
        (100, 300, 900, 350),
        (100, 400, 900, 450),
        (100, 500, 900, 550),
    ])
    assert max(single) < 0.20
    assert max(stacked) > 0.30
    assert np.mean(stacked) > np.mean(single) + 0.10


def test_isolated_horizontal_is_not_a_stack():
    params = EngineParams(ppem=384, gray_radius_em=0.08,
                          gray_h_isolated_scale=0.25)
    single = _prepare([(100, 300, 900, 350)], params)
    stacked = _prepare([
        (100, 300, 900, 350),
        (100, 400, 900, 450),
        (100, 500, 900, 550),
    ], params)
    single_h = {id(e) for c in single for e in c.edges
                if e.samples and _is_horizontal_edge(e, params, 2048.0)}
    stacked_h = {id(e) for c in stacked for e in c.edges
                 if e.samples and _is_horizontal_edge(e, params, 2048.0)}
    assert single_h
    assert _parallel_horizontal_stack(single, params, 2048.0).isdisjoint(single_h)
    assert _parallel_horizontal_stack(stacked, params, 2048.0) & stacked_h


def test_slanted_horizontal_bar_end_is_not_a_fine_terminal():
    params = EngineParams(target_v=142.0, ppem=384,
                          terminal_cap_protect=True)
    bar = _prepare_glyph(
        _poly([(100, 300), (900, 420), (900, 470), (100, 350)]), params)
    assert find_terminal_caps(bar, params, 2048.0) == []


def _bar_stack_boxes(widths):
    boxes = []
    y = 100
    for width in widths:
        boxes.append((100, y, 800, y + width))
        y += width + 140
    boxes.append((100, 100, 160, y - 140))
    boxes.append((740, 100, 800, y - 140))
    return boxes


def _bar_stack_widths(contours, params):
    groups = _horizontal_bar_stacks(contours, params, 2048.0)
    assert len(groups) == 1
    out = []
    for bar in groups[0]:
        out.append(bar["width"]
                   + 0.5 * (bar["edges"][0].off0 + bar["edges"][0].off1)
                   + 0.5 * (bar["edges"][1].off0 + bar["edges"][1].off1))
    return out


def test_bar_consistency_equalizes_four_bar_stack():
    params = EngineParams(target_v=142.0, ppem=384)
    contours = _prepare(_bar_stack_boxes([60, 60, 60, 60]), params)
    before = _bar_stack_widths(contours, params)
    assert max(before) - min(before) > 0.5
    apply_bar_consistency(contours, params, 2048.0)
    after = _bar_stack_widths(contours, params)
    assert max(after) - min(after) < 0.01


def test_bar_consistency_preserves_stack_counters():
    params = EngineParams(target_v=142.0, ppem=384)
    contours = _prepare(_bar_stack_boxes([60, 60, 60, 60]), params)
    before = geometry.path_hole_count(
        geometry.clean_path(geometry.contours_to_path(contours)))
    apply_bar_consistency(contours, params, 2048.0)
    after = geometry.path_hole_count(
        geometry.clean_path(geometry.contours_to_path(contours)))
    assert after == before


def test_bar_consistency_requires_four_bars_and_similar_sources():
    params = EngineParams(target_v=142.0, ppem=384)
    three = _prepare(_bar_stack_boxes([60, 60, 60]), params)
    assert _horizontal_bar_stacks(three, params, 2048.0) == []
    mixed = _prepare(_bar_stack_boxes([60, 60, 60, 40]), params)
    assert _horizontal_bar_stacks(mixed, params, 2048.0) == []


def test_split_vertical_side_keeps_bar_stack_connected():
    """A small seam in an overlapping side must not split a 5-bar stack."""
    params = EngineParams(target_v=142.0, ppem=384)
    boxes = [
        (100, 700, 800, 760),
        (100, 400, 450, 460),
        (500, 400, 800, 460),
        (100, 100, 450, 160),
        (500, 100, 800, 160),
        (100, 100, 160, 760),
        (740, 100, 800, 500),
        (740, 525, 800, 760),
    ]
    contours = _prepare(boxes, params)
    groups = _horizontal_bar_stacks(contours, params, 2048.0)
    assert [len(group) for group in groups] == [5]


def test_gray_brake():
    params = EngineParams(
        k=65.0,
        gray_h_protect=0.45,
        gray_h_lo=0.27,
        gray_h_hi=0.39,
        gray_h_max_ink=1.3,
        gray_protect=0.35,
        gray_lo=0.48,
        gray_hi=0.60,
        gray_max_ink=1.3,
    )
    straight = _FakeEdge([0.22, 0.24, 0.23, 0.23])
    dense = _FakeEdge([0.31, 0.35, 0.33, 0.34])
    assert _edge_gray_factor(straight, params, 50.0, True) > 0.999
    assert _edge_gray_factor(dense, params, 50.0, True) < 0.85
    assert _edge_gray_factor(dense, params, 120.0, False) == 1.0
    normal = _edge_gray_factor(dense, params, 50.0, True, False)
    slanted = _edge_gray_factor(dense, params, 50.0, True, True)
    assert slanted > normal
    isolated = _edge_gray_factor(dense, params, 50.0, True, False,
                                 has_stack=False)
    assert isolated > normal


class _N:
    def __init__(self, x, y):
        self.pos = np.array([float(x), float(y)])
        self.incoming = None
        self.outgoing = None


class _ES:
    def __init__(self, ink):
        self.ink = ink
        self.gray = 0.4


class _E:
    def __init__(self, a, b, ink=20.0):
        self.start = a
        self.end = b
        self.samples = [_ES(ink), _ES(ink)]
        self.off0 = 40.0
        self.off1 = 40.0
        d = b.pos - a.pos
        n = float(np.hypot(*d)) or 1.0
        self._t = d / n

    def tangent(self, t=0.5):
        return self._t

    def tangent_start(self):
        return self._t

    def tangent_end(self):
        return self._t

    def length(self):
        return float(np.hypot(*(self.end.pos - self.start.pos)))


class _C:
    def __init__(self, nodes, edges):
        self.nodes = nodes
        self.edges = edges


def _terminal_params(**overrides):
    values = dict(
        target_v=100.0,
        terminal_protect=1.0,
        terminal_ink_ratio=0.55,
        terminal_dot=0.0,
        terminal_short_em=0.06,
        terminal_short_edge_em=0.12,
        terminal_cap_protect=True,
        terminal_cap_em=0.12,
        terminal_cap_continuation_em=0.15,
        terminal_cap_dir_dot=0.30,
        terminal_cap_ink_scale=0.85,
        terminal_cap_min_slant=0.10,
        terminal_cap_diag_min=0.25,
    )
    values.update(overrides)
    return EngineParams(**values)


def test_acute_terminal_keeps_horizontal():
    """Pinning an acute tip must not zero a horizontal side."""
    a = _N(0, 0)
    b = _N(20, 40)
    c = _N(200, 40)
    cap = _E(a, b)
    horiz = _E(b, c)
    diag = _E(_N(-100, 200), a)
    a.incoming, a.outgoing = diag, cap
    b.incoming, b.outgoing = cap, horiz
    c.incoming = horiz
    apply_acute_terminal_protection([_C([a, b, c], [cap, horiz, diag])],
                                    _terminal_params())
    assert cap.off0 == 0.0 and cap.off1 == 0.0
    assert diag.off1 == 0.0
    assert horiz.off0 == 40.0 and horiz.off1 == 40.0


def test_one_horizontal_side_na_tip_is_protected():
    """A 捺 tip may have one shallow side classified as horizontal."""
    tip = _N(0, 0)
    left = _N(-700, 0)
    below = _N(-350, -700)
    shallow = _E(left, tip, ink=20.0)
    diagonal = _E(tip, below, ink=20.0)
    tip.incoming, tip.outgoing = shallow, diagonal
    left.outgoing = shallow
    below.incoming = diagonal
    apply_acute_terminal_protection(
        [_C([left, tip, below], [shallow, diagonal])], _terminal_params())
    assert shallow.off1 == 0.0 and diagonal.off0 == 0.0
    assert shallow.off0 == 40.0 and diagonal.off1 == 40.0


def test_normal_horizontal_bar_end_is_not_na_tip():
    """A horizontal bar end with a long vertical cap remains unprotected."""
    tip = _N(0, 0)
    left = _N(-700, 0)
    below = _N(0, -700)
    shallow = _E(left, tip, ink=20.0)
    vertical = _E(tip, below, ink=20.0)
    tip.incoming, tip.outgoing = shallow, vertical
    left.outgoing = shallow
    below.incoming = vertical
    apply_acute_terminal_protection(
        [_C([left, tip, below], [shallow, vertical])], _terminal_params())
    assert shallow.off1 == 40.0 and vertical.off0 == 40.0


def test_flat_cap_cluster():
    """A flat cap with obtuse corners must still be detected."""
    a = _N(0, 0)
    b = _N(40, 50)
    cap = _E(a, b, ink=20.0)
    ca = _E(_N(300, 400), a, ink=20.0)
    cb = _E(b, _N(340, 450), ink=20.0)
    a.incoming, a.outgoing = ca, cap
    b.incoming, b.outgoing = cap, cb
    contour = _C([a, b], [cap, ca, cb])
    params = _terminal_params()
    found = find_terminal_caps([contour], params, em=2048.0)
    assert found == [(cap, a, b, ca, cb)]
    apply_terminal_cap_protection([contour], params, em=2048.0)
    assert cap.off0 == 0.0 and cap.off1 == 0.0
    assert ca.off1 == 0.0 and cb.off0 == 0.0
    assert ca.off0 == 40.0 and cb.off1 == 40.0


def test_u_shaped_counter_is_not_a_terminal():
    a = _N(0, 0)
    b = _N(60, 0)
    cap = _E(a, b, ink=20.0)
    ca = _E(_N(0, 500), a, ink=20.0)
    cb = _E(b, _N(60, 500), ink=20.0)
    a.incoming, a.outgoing = ca, cap
    b.incoming, b.outgoing = cap, cb
    contour = _C([a, b], [cap, ca, cb])
    assert find_terminal_caps([contour], _terminal_params(),
                              em=2048.0) == []


def test_slanted_cap_cluster():
    a = _N(0, 0)
    b = _N(40, 50)
    cap = _E(a, b, ink=20.0)
    ca = _E(_N(500, 150), a, ink=80.0)
    cb = _E(b, _N(540, 200), ink=80.0)
    a.incoming, a.outgoing = ca, cap
    b.incoming, b.outgoing = cap, cb
    contour = _C([a, b], [cap, ca, cb])
    # Both continuations are classified as slanted horizontals but still
    # have meaningful |t_y| and must be detected as cap sides.
    params = _terminal_params()
    assert _is_horizontal_edge(ca, params, 2048.0)
    assert _is_horizontal_edge(cb, params, 2048.0)
    assert find_terminal_caps([contour], params, em=2048.0) == [
        (cap, a, b, ca, cb)]


def test_overlapping_source_contours_are_unioned():
    """Production CJK fonts may store a bar as overlapping contours."""
    glyph = _bars([(100, 100, 300, 900), (200, 100, 400, 900)])
    raw = geometry.contours_from_glyph(glyph)
    assert len(raw) == 2
    path = geometry.clean_path(geometry.contours_to_path(raw))
    unioned = geometry.contours_from_path(path)
    assert len(unioned) == 1
    xs = [n.pos[0] for n in unioned[0].nodes]
    ys = [n.pos[1] for n in unioned[0].nodes]
    assert (min(xs), max(xs), min(ys), max(ys)) == (100.0, 400.0,
                                                     100.0, 900.0)


def test_flat_continuations_are_not_a_terminal():
    a = _N(0, 0)
    b = _N(0, 100)
    cap = _E(a, b, ink=20.0)
    ca = _E(_N(-500, 0), a, ink=20.0)
    cb = _E(b, _N(-500, 100), ink=20.0)
    a.incoming, a.outgoing = ca, cap
    b.incoming, b.outgoing = cap, cb
    contour = _C([a, b], [cap, ca, cb])
    assert find_terminal_caps([contour], _terminal_params(),
                              em=2048.0) == []


def test_horizontal_classification():
    params = EngineParams(slanted_horizontal_t_y=0.50,
                          slanted_horizontal_min_em=0.10)
    long_rise = _E(_N(0, 0), _N(900, 300))
    short_dot = _E(_N(0, 0), _N(100, 33))
    steep = _E(_N(0, 0), _N(300, 900))
    assert _is_horizontal_edge(long_rise, params, 2048.0)
    assert not _is_horizontal_edge(short_dot, params, 2048.0)
    assert not _is_horizontal_edge(steep, params, 2048.0)


def test_complexity():
    params = EngineParams(density_k=0.55, density_lo=35.0,
                          density_hi=85.0, density_floor=0.45,
                          ppem=512)
    contours = _prepare([(100, 100 + i * 150, 900, 150 + i * 150)
                         for i in range(4)], params)
    n = count_horizontal_edges(contours, 2048.0, 0.05)
    assert n == 8
    f, _ = complexity_factor(contours, params, 2048.0)
    assert f == 1.0
