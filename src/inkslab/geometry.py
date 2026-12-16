"""Outline model and the "move / scale existing curves" offsetter.

The font stores each glyph as a union of already-merged strokes.  A stroke is
therefore no longer a closed shape: its sides are cut where another stroke
joins.  Bolding is done by moving each outline *edge* along its own outward
normal and rebuilding the joins as intersections of the moved edges.  Because
every edge keeps its original tangent directions, curves stay curves and the
only new points are the ones needed to close the joins.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pathops
from fontTools.pens.basePen import BasePen

EPS = 1e-9


def _unit(v):
    n = float(np.hypot(v[0], v[1]))
    if n < 1e-12:
        return np.array([0.0, 0.0])
    return np.asarray(v, dtype=np.float64) / n


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


class _SegmentPen(BasePen):
    def __init__(self):
        super().__init__(None)
        self.contours = []
        self._cur = None
        self._start = None

    def _moveTo(self, pt):
        p = np.asarray(pt, float)
        self._cur = [_Seg("move", p, None, p.copy())]
        self._start = p

    def _lineTo(self, pt):
        self._cur.append(_Seg("line", np.asarray(self._cur[-1].p1, float),
                              None, np.asarray(pt, float)))

    def _qCurveToOne(self, ctrl, end):
        self._cur.append(_Seg("quad", np.asarray(self._cur[-1].p1, float),
                              np.asarray(ctrl, float), np.asarray(end, float)))

    def _curveToOne(self, c1, c2, end):
        raise NotImplementedError("cubic outlines are not supported")

    def _closePath(self):
        if self._cur:
            self.contours.append(self._cur)
        self._cur = None

    def _endPath(self):
        self._closePath()


@dataclass
class _Seg:
    kind: str
    p0: np.ndarray
    ctrl: np.ndarray | None
    p1: np.ndarray


class Node:
    __slots__ = ("pos", "incoming", "outgoing", "corner", "off_in", "off_out")

    def __init__(self, pos):
        self.pos = np.asarray(pos, dtype=np.float64)
        self.incoming = None
        self.outgoing = None
        self.corner = True
        self.off_in = 0.0
        self.off_out = 0.0

    def __repr__(self):
        return f"Node({self.pos[0]:.1f},{self.pos[1]:.1f})"


class Edge:
    __slots__ = ("start", "end", "ctrl", "samples", "off0", "off1",
                 "base_off0", "base_off1", "_contour", "_length")

    def __init__(self, start, ctrl, end):
        self.start = start
        self.end = end
        self.ctrl = None if ctrl is None else np.asarray(ctrl, dtype=np.float64)
        self.samples = []       # list of Sample
        self.off0 = 0.0
        self.off1 = 0.0
        self.base_off0 = 0.0
        self.base_off1 = 0.0
        self._contour = None
        self._length = None

    # -- geometry ---------------------------------------------------------
    def point(self, t):
        if self.ctrl is None:
            return self.start.pos + (self.end.pos - self.start.pos) * t
        mt = 1.0 - t
        return (mt * mt * self.start.pos + 2.0 * mt * t * self.ctrl
                + t * t * self.end.pos)

    def tangent(self, t):
        if self.ctrl is None:
            d = self.end.pos - self.start.pos
        else:
            d = 2.0 * ((1.0 - t) * (self.ctrl - self.start.pos)
                       + t * (self.end.pos - self.ctrl))
        return _unit(d)

    def tangent_start(self):
        if self.ctrl is None:
            return _unit(self.end.pos - self.start.pos)
        return _unit(self.ctrl - self.start.pos) if np.hypot(*(self.ctrl - self.start.pos)) > EPS \
            else _unit(self.end.pos - self.start.pos)

    def tangent_end(self):
        if self.ctrl is None:
            return _unit(self.end.pos - self.start.pos)
        return _unit(self.end.pos - self.ctrl) if np.hypot(*(self.end.pos - self.ctrl)) > EPS \
            else _unit(self.end.pos - self.start.pos)

    def chord_length(self):
        return float(np.hypot(*(self.end.pos - self.start.pos)))

    def length(self, steps=8):
        if self._length is not None:
            return self._length
        if self.ctrl is None:
            self._length = self.chord_length()
        else:
            ts = np.linspace(0.0, 1.0, steps + 1)
            pts = np.array([self.point(t) for t in ts])
            self._length = float(np.hypot(*(np.diff(pts, axis=0).T)).sum())
        return self._length


@dataclass
class Sample:
    t: float
    pos: np.ndarray
    normal: np.ndarray
    half_width: float = 0.0
    ink: float = 0.0
    gray: float = 0.0
    clearance: float = 0.0
    raw_off: float = 0.0
    off: float = 0.0


class Contour:
    def __init__(self, nodes, edges, area):
        self.nodes = nodes
        self.edges = edges
        self.area = area
        self.sign = 1.0 if area > 0 else -1.0
        # True when the contour is a counter (odd nesting depth).  The ink is
        # then on the *outside* of this contour, so "away from ink" points
        # into the counter, i.e. opposite to the away-from-interior normal.
        self.hole = False

    def outward(self, tangent):
        # normal pointing away from the contour's own interior
        away = self.sign * np.array([tangent[1], -tangent[0]], dtype=np.float64)
        return -away if self.hole else away

    def bbox(self):
        pts = [n.pos for n in self.nodes]
        a = np.array(pts)
        return a.min(axis=0), a.max(axis=0)


def _point_in_poly(poly, pt):
    x, y = pt
    x0, y0 = poly[:, 0], poly[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cond = (y0 > y) != (y1 > y)
    if not cond.any():
        return False
    xint = x0[cond] + (y - y0[cond]) * (x1[cond] - x0[cond]) / (y1[cond] - y0[cond])
    return bool(np.count_nonzero(x < xint) & 1)


def _flatten(contour, steps=6):
    pts = []
    for e in contour.edges:
        if e.ctrl is None:
            pts.append(e.end.pos)
        else:
            for k in range(1, steps + 1):
                pts.append(e.point(k / steps))
    return np.asarray(pts, dtype=np.float64)


def assign_holes(contours):
    """Mark odd-depth contours as counters (needed for the outward normal)."""
    if not contours:
        return
    polys = [_flatten(c) for c in contours]
    areas = np.array([abs(c.area) for c in contours])
    order = np.argsort(areas)[::-1]
    for i in order:
        pt = polys[i][0]
        depth = 0
        for j in order:
            if j == i:
                continue
            if areas[j] <= areas[i]:
                break
            if _point_in_poly(polys[j], pt):
                depth += 1
        contours[i].hole = (depth % 2) == 1


def _contours_from_pen(pen):
    out = []
    for raw in pen.contours:
        segs = raw[1:]
        if len(segs) < 2:
            continue
        nodes = [Node(segs[0].p0)]
        edges = []
        for s in segs:
            nxt = Node(s.p1)
            e = Edge(nodes[-1], s.ctrl, nxt)
            nodes[-1].outgoing = e
            nxt.incoming = e
            edges.append(e)
            nodes.append(nxt)
        if np.hypot(*(nodes[-1].pos - nodes[0].pos)) > 1e-6:
            # open contour (rare in practice): close it with a straight line
            e = Edge(nodes[-1], None, nodes[0])
            nodes[-1].outgoing = e
            nodes[0].incoming = e
            edges.append(e)
        else:
            nodes.pop()
            edges[-1].end = nodes[0]
            nodes[0].incoming = edges[-1]
        area = _contour_area(nodes, edges)
        out.append(Contour(nodes, edges, area))
    assign_holes(out)
    return out


def contours_from_glyph(glyph, glyphset=None):
    pen = _SegmentPen()
    glyph.draw(pen, glyphset)
    return _contours_from_pen(pen)


def contours_from_path(path):
    """Round-trip a pathops path to the editable contour model.

    Unlike a glyph round-trip this keeps the floating-point intersection
    coordinates produced by the boolean union/mask pass.  It is used to turn
    overlapping source contours into the true ink union before measurement.
    """
    pen = _SegmentPen()
    path.draw(pen)
    return _contours_from_pen(pen)


def _contour_area(nodes, edges):
    """Signed area of the control polygon (orientation only)."""
    pts = []
    for e in edges:
        pts.append(e.start.pos)
        if e.ctrl is not None:
            pts.append(e.ctrl)
    a = np.asarray(pts, dtype=np.float64)
    x, y = a[:, 0], a[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def detect_corners(contours, angle_deg=11.0):
    cos_thr = np.cos(np.deg2rad(angle_deg))
    for c in contours:
        for n in c.nodes:
            a = n.incoming
            b = n.outgoing
            if a is None or b is None:
                n.corner = True
                continue
            t_in = a.tangent_end()
            t_out = b.tangent_start()
            n.corner = float(np.dot(t_in, t_out)) < cos_thr


# ---------------------------------------------------------------------------
# Offsetting
# ---------------------------------------------------------------------------


def _line_intersection(p1, d1, p2, d2):
    """Intersect p1 + s*d1 and p2 + u*d2.  Returns (point, s, u) or None."""
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(cross) < 1e-7:
        return None
    diff = p2 - p1
    s = (diff[0] * d2[1] - diff[1] * d2[0]) / cross
    u = (diff[0] * d1[1] - diff[1] * d1[0]) / cross
    return p1 + s * d1, s, u


def offset_node(node: Node, limit):
    """New position of an on-curve node, offsetting its adjacent edges."""
    a = node.incoming
    b = node.outgoing
    if a is None or b is None:
        return node.pos.copy()
    t_in = a.tangent_end()
    t_out = b.tangent_start()
    n_in = _oriented_normal(a, t_in)
    n_out = _oriented_normal(b, t_out)
    o_in = node.off_in
    o_out = node.off_out

    if not node.corner:
        o = 0.5 * (o_in + o_out)
        n = _unit(n_in + n_out)
        if np.hypot(*n) < 0.5:
            n = n_in
        return node.pos + o * n

    # corner: intersect the two offset tangent lines
    p1 = node.pos + o_in * n_in
    p2 = node.pos + o_out * n_out
    hit = _line_intersection(p1, t_in, p2, t_out)
    if hit is None:
        return node.pos + 0.5 * (o_in * n_in + o_out * n_out)
    p, s, u = hit
    # s should be <= 0 (behind the incoming tangent) and u >= 0
    if s > 2.0 * max(limit, 1.0) or u < -2.0 * max(limit, 1.0):
        return node.pos + 0.5 * (o_in * n_in + o_out * n_out)
    if np.hypot(*(p - node.pos)) > 3.0 * max(o_in, o_out, 1.0) + 1.0:
        return node.pos + 0.5 * (o_in * n_in + o_out * n_out)
    return p


def _oriented_normal(edge, tangent):
    c = getattr(edge, "_contour", None)
    if c is None:
        return np.array([tangent[1], -tangent[0]])
    return c.outward(tangent)


def new_control(edge: Edge, a_new, b_new, d_a, d_b):
    """Place the quadratic control point so both end tangents are preserved."""
    A, B, C = edge.start.pos, edge.end.pos, edge.ctrl
    if edge.ctrl is None:
        return None
    if np.hypot(*(C - A)) < 1e-6:
        return C + 0.5 * (d_a + d_b)
    if np.hypot(*(C - B)) < 1e-6:
        return C + 0.5 * (d_a + d_b)
    tA = _unit(C - A)
    tB = _unit(C - B)
    hit = _line_intersection(a_new, tA, b_new, tB)
    if hit is None:
        return C + 0.5 * (d_a + d_b)
    p, s, u = hit
    la = np.hypot(*(C - A))
    lb = np.hypot(*(C - B))
    if not (0.25 * la <= s <= 4.0 * la) or not (0.25 * lb <= u <= 4.0 * lb):
        return C + 0.5 * (d_a + d_b)
    return p


def offset_contours(contours, limit=80.0):
    """Return new contours (nodes + controls) offset by the node offsets."""
    result = []
    for c in contours:
        for e in c.edges:
            e._contour = c
        for n in c.nodes:
            n.off_in = n.incoming.off1 if n.incoming is not None else 0.0
            n.off_out = n.outgoing.off0 if n.outgoing is not None else 0.0
        positions = [offset_node(n, limit) for n in c.nodes]
        # rebuild edges with shared endpoints
        new_edges = []
        new_nodes = [Node(p) for p in positions]
        for i, e in enumerate(c.edges):
            a = new_nodes[i]
            b = new_nodes[(i + 1) % len(new_nodes)]
            ctrl = new_control(e, a.pos, b.pos, a.pos - e.start.pos, b.pos - e.end.pos)
            ne = Edge(a, ctrl, b)
            a.outgoing = ne
            b.incoming = ne
            new_edges.append(ne)
        area = _contour_area(new_nodes, new_edges)
        result.append(Contour(new_nodes, new_edges, area))
    return result


def contours_to_path(contours, positions=None):
    path = pathops.Path()
    pen = path.getPen()
    for c in contours:
        pen.moveTo(tuple(c.nodes[0].pos))
        for e in c.edges:
            if e.ctrl is None:
                pen.lineTo(tuple(e.end.pos))
            else:
                pen.qCurveTo(tuple(e.ctrl), tuple(e.end.pos))
        pen.closePath()
    return path


def clean_path(path):
    return pathops.simplify(path, fix_winding=True, keep_starting_points=False,
                            clockwise=True)


def path_contour_areas(path):
    areas = []
    for segs in path.contours:
        pts = []
        for verb, args in segs:
            if verb in (pathops.PathVerb.MOVE, pathops.PathVerb.LINE):
                pts.append(args[0])
            elif verb == pathops.PathVerb.QUAD:
                pts.append(args[1])
        if len(pts) > 2 and pts[0] == pts[-1]:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        a = 0.0
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1], strict=True):
            a += x0 * y1 - x1 * y0
        areas.append(a / 2.0)
    return areas


def path_hole_count(path, min_area=300.0):
    return sum(1 for a in path_contour_areas(path) if a > min_area)


def path_from_glyph(glyph, glyphset=None):
    contours = contours_from_glyph(glyph, glyphset)
    return contours_to_path(contours), contours
