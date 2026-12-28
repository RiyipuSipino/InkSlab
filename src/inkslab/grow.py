"""Target-width growth for the Song -> SongHei transformation.

The rest of this package measures local ink and moves outline edges.  This
module contains the *law* that decides how far each edge moves.  It is the
inverse of the usual Ming bolding law:

    Ming / BoldAuto:   e = s * max(0, w - k) / 2      (thick grows)
    SongHei:           e =      max(0, T - w) / 2      (thin grows)

with ``T`` depending on the stroke's orientation and on how dense the glyph
is.  Because the same amount is added to both sides of a stroke, a stroke of
width ``w`` becomes approximately ``w + 2e``: it is pushed toward ``T`` from
below, never thinned from above.

Three guards keep the result type-like rather than blobby:

* a relative cap ``e <= width_gain_cap * w`` so thin details (serifs, dots,
  tips) grow in proportion but cannot dominate the body;
* a clearance cap ``e <= clearance_ratio * gap`` so counters stay open;
* a per-glyph density factor and an optional ink-area budget so very dense
  characters receive a lighter target than simple ones.
"""

from __future__ import annotations

import numpy as np

from . import geometry

# A short flat cut on a slanted horizontal bar can resemble a fine terminal.
# If both continuations are horizontal and the cut is at least as long as the
# narrower side, it is the bar end, not a 撇/捺/点/挑 cap.  Longer flat caps
# (notably 平捺) remain terminals.
_BAR_CAP_MAX_EM = 0.05
_BAR_CAP_WIDTH_RATIO = 1.0


def smoothstep(lo, hi, x):
    if hi <= lo:
        return 1.0 if x >= hi else 0.0
    t = float(np.clip((x - lo) / (hi - lo), 0.0, 1.0))
    return t * t * (3.0 - 2.0 * t)


def count_horizontal_edges(contours, em, min_len_em, params=None):
    """Complexity proxy: long horizontal edges in this glyph.

    The count is deliberately geometric and name-free.  A normal character
    has roughly 10-30 long horizontal edges (each bar contributes its top and
    bottom side plus serifs); dense characters such as 龘 have 100+.
    """
    lim = min_len_em * em
    n = 0
    for c in contours:
        for e in c.edges:
            if e.length() < lim:
                continue
            if _is_horizontal_edge(e, params, em):
                n += 1
    return n


def _edge_width(edge):
    vals = [float(s.ink) for s in edge.samples if s.ink > 1.0]
    if not vals:
        return 0.0
    return float(np.median(vals))


def _edge_clearance(edge, q):
    vals = [float(s.clearance) for s in edge.samples if s.clearance < 1e8]
    if not vals:
        return 1e9
    return float(np.percentile(vals, q))


def _orientation_target(edge, tv, th, td, params=None, em=2048.0):
    t = edge.tangent(0.5)
    if _is_horizontal_edge(edge, params, em):
        return th
    if abs(float(t[0])) < 0.30:
        return tv
    return td


def _edge_gray_factor(edge, params, w, is_horizontal, is_slanted=False,
                      has_stack=True):
    """Local grey brake, with a separate calibration for horizontal sides.

    The vertical (and diagonal) brake uses ``gray_protect/gray_lo/gray_hi``;
    horizontal edges use ``gray_h_protect/gray_h_lo/gray_h_hi``.  The value
    is the mean, over the edge's samples, of the local-neighbourhood ink
    coverage (a fixed-radius disk average centred on the boundary).  It is
    sensitive to nearby parallel strokes even when the outline itself sits
    beside a white gap.

    The horizontal brake is for stacked parallel bars.  Without a parallel
    neighbour only ``gray_h_isolated_scale`` of it is retained; otherwise an
    oblique neighbour (for example the 撇 above 生's first 横) would read as a
    dense neighbourhood and thin a legitimate horizontal.  Slanted
    horizontals keep the full slanted brake.

    ``gray_max_ink`` keeps thick structural stems out of the brake: a
    110-unit vertical is not suppressed by the thin horizontal bands that
    cross it.
    """
    if is_horizontal:
        protect = params.gray_h_protect
        lo, hi = params.gray_h_lo, params.gray_h_hi
        max_ink = params.gray_h_max_ink
        if is_slanted:
            protect *= params.slanted_gray_scale
        elif not has_stack:
            protect *= params.gray_h_isolated_scale
    else:
        protect = params.gray_protect
        lo, hi = params.gray_lo, params.gray_hi
        max_ink = params.gray_max_ink
    if protect <= 0.0:
        return 1.0
    if max_ink > 0.0 and w > max_ink * params.k:
        return 1.0
    vals = [float(s.gray) for s in edge.samples]
    if not vals:
        return 1.0
    g = float(np.mean(vals))
    return max(0.0, 1.0 - protect * smoothstep(lo, hi, g))


def _is_horizontal_edge(edge, params=None, em=2048.0):
    """Horizontal, including a long shallow 提/斜横.

    The basic test is |t_y| < 0.30.  A rising 提 in this font has
    |t_y| = 0.30-0.32, so the unconditional test classified it as a
    diagonal; terminal protection then pinned its ends and it stayed thin.
    A long edge with |t_y| below ``slanted_horizontal_t_y`` is also treated
    as horizontal.  The length condition keeps short dots/捺/撇 tips
    non-horizontal, so their detail protection still works.
    """
    ty = abs(float(edge.tangent(0.5)[1]))
    if ty < 0.30:
        return True
    if (params is not None and ty < params.slanted_horizontal_t_y
            and edge.length() >= params.slanted_horizontal_min_em * em):
        return True
    return False


def _parallel_horizontal_stack(contours, params, em):
    """Return ids of strict horizontal edges that have a parallel neighbour.

    Only strict horizontals (|t_y| < 0.30) count, so an oblique 撇 cannot
    make a lone 横 look like a stack.  The two sides of the same bar are
    separated by its own thickness and are excluded by requiring at least
    half the local-coverage radius.  A pair must overlap horizontally by at
    least 25% of its shorter span.
    """
    items = []
    min_len = 0.05 * em
    for c in contours:
        for e in c.edges:
            if not e.samples or e.length() < min_len:
                continue
            if not _is_horizontal_edge(e, params, em):
                continue
            if abs(float(e.tangent(0.5)[1])) >= 0.30:
                continue
            a, b = e.start.pos, e.end.pos
            items.append((id(e), min(float(a[0]), float(b[0])),
                          max(float(a[0]), float(b[0])),
                          0.5 * (float(a[1]) + float(b[1]))))
    if len(items) < 2:
        return set()
    radius = float(params.gray_radius_em) * em
    lo, hi = 0.5 * radius, 2.0 * radius
    stacked = set()
    for i, (eid, x0, x1, y) in enumerate(items):
        for fid, u0, u1, v in items[i + 1:]:
            sep = abs(y - v)
            if sep < lo or sep > hi:
                continue
            overlap = min(x1, u1) - max(x0, u0)
            if overlap <= 0.25 * min(x1 - x0, u1 - u0):
                continue
            stacked.add(eid)
            stacked.add(fid)
    return stacked


def apply_acute_terminal_protection(contours, params, em=2048.0):
    """Keep non-horizontal thin terminals sharp and consistent.

    A 撇 tip, a 点起笔, a 捺起笔 or a 挑收笔 is a thin, convex terminal
    where the two incident edges are both non-horizontal and the outline
    turns back into the stroke.  The target-width law otherwise gives such
    an edge a partial offset, so some tips get rounded and some do not.

    The test is geometric and name-free:

    * at least one incident edge is non-horizontal.  If exactly one side is
      horizontal, both sides must be longer than ``terminal_short_edge_em``,
      the other side must not be near-vertical, and both local inks must be
      low.  This covers a 捺/平捺 tip with a long shallow top edge while
      rejecting the short vertical cap of a normal horizontal bar end;
    * the two tangents *away* from the node point into the stroke (positive
      dot).  At a smooth mid-side node they point in opposite directions
      (dot ~ -1), so the pass does not touch the body;
    * the local ink is below ``terminal_ink_ratio * target_v``, which keeps
      thick convex corners out.

    The offset at the terminal node is multiplied by
    ``1 - terminal_protect`` (default 0).  The other end of the edge keeps
    its offset, so the edge tapers linearly into the tip instead of ending
    abruptly.
    """
    protect = float(params.terminal_protect)
    if protect <= 0.0:
        return
    limit = params.terminal_ink_ratio * params.target_v
    protected = set()
    for c in contours:
        for n in c.nodes:
            a, b = n.incoming, n.outgoing
            if a is None or b is None:
                continue
            ta = a.tangent_end()
            tb = b.tangent_start()
            ha = _is_horizontal_edge(a, params, em)
            hb = _is_horizontal_edge(b, params, em)
            if ha and hb:
                continue
            one_horizontal = ha or hb
            if one_horizontal:
                # A 捺/平捺 tip often consists of one long shallow edge
                # (classified as horizontal) and one long diagonal edge.
                # Protect that fine wedge too.  Require both sides to be
                # long, the diagonal not near-vertical, and both local inks
                # low.  This rejects a normal horizontal-bar end, whose cap
                # side is short.
                non_horizontal = b if ha else a
                t_non = (non_horizontal.tangent_start()
                         if non_horizontal.start is n
                         else non_horizontal.tangent_end())
                ty = abs(float(t_non[1]))
                if ty < params.terminal_cap_min_slant or ty > 0.95:
                    continue
                if (a.length() < params.terminal_short_edge_em * em
                        or b.length() < params.terminal_short_edge_em * em):
                    continue
            # Tangents pointing away from the node.
            va = -ta
            vb = tb
            if float(np.dot(va, vb)) < params.terminal_dot:
                continue
            ia = a.samples[-1].ink if a.samples else 0.0
            ib = b.samples[0].ink if b.samples else 0.0
            if one_horizontal:
                if max(float(ia), float(ib)) > limit:
                    continue
            elif min(float(ia), float(ib)) > limit:
                continue
            protected.add(id(n))
            factor = max(0.0, 1.0 - protect)
            if a.end is n:
                a.off1 *= factor
            if a.start is n:
                a.off0 *= factor
            if b.end is n:
                b.off1 *= factor
            if b.start is n:
                b.off0 *= factor

    # Short cap edges at a protected tip must stay put at both ends.  If only
    # one end is pinned, the other is dragged sideways and the tip becomes a
    # flat cut (this is what made some 撇 tips look chopped and others sharp).
    short = params.terminal_short_em * em
    for c in contours:
        for e in c.edges:
            if _is_horizontal_edge(e, params, em) or e.length() > short:
                continue
            if id(e.start) not in protected and id(e.end) not in protected:
                continue
            e.off0 = 0.0
            e.off1 = 0.0
            # Pin the whole tip cluster, not just the cap: the long side
            # that meets the cap at the other end must taper to zero too,
            # otherwise the cap is pulled sideways into a flat cut.
            # Pin the non-horizontal sides only.  Pinning a horizontal side
            # here zeroed one end of an inner horizontal bar's lower edge;
            # the edge then sloped up towards the right (the 智/日 "下緣上抬").
            for n in (e.start, e.end):
                if (n.incoming is not None
                        and not _is_horizontal_edge(n.incoming, params, em)):
                    n.incoming.off1 = 0.0
                if (n.outgoing is not None
                        and not _is_horizontal_edge(n.outgoing, params, em)):
                    n.outgoing.off0 = 0.0


def _other_edge(node, edge):
    """The other outline edge at a degree-2 node."""
    return node.incoming if node.outgoing is edge else node.outgoing


def _tangent_away(edge, node):
    """Unit tangent leaving ``node`` along ``edge``."""
    if edge.end is node:
        return -edge.tangent_end()
    return edge.tangent_start()


def _end_ink(edge, node):
    if not edge.samples:
        return None
    if edge.end is node:
        return float(edge.samples[-1].ink)
    if edge.start is node:
        return float(edge.samples[0].ink)
    return None


def find_terminal_caps(contours, params, em=2048.0):
    """Find flat-cut fine terminals that the acute-corner test cannot see.

    A 撇/捺/点/挑 need not end in a sharp point: it is often cut by a short
    cap, and the two cap corners can both be obtuse.  The SlabAuto project
    keeps those fine ends by never growing short terminal edges.  SongHei's
    original protection only seeded from an acute node, so it fixed most
    tips but skipped a flat cap such as the second dot of 造.

    The detector is still name-free.  A terminal cap is an edge whose two
    continuation edges

    * are longer than ``terminal_cap_continuation_em``;
    * are both slanted (``|t_y| >= terminal_cap_min_slant``).  This allows
      the shallow sides of a 捺/挑 that SongHei normally classifies as
      "slanted horizontal", but rejects the genuinely flat top and bottom
      sides of an ordinary horizontal stroke, whose serif triangle must keep
      its normal growth;
    * point the same way, back into the stroke (away-tangent dot > 0.30),
      which rejects a short cross-bar between opposite sides of a counter;
    * are diagonal when the cap itself is horizontal, which rejects the
      horizontal bottom of a U-shaped counter with vertical sides;
    * do not both classify as horizontal when the short cap is at least as
      long as the narrower continuation side.  That case is the flat cut at
      the end of a slanted horizontal (e.g. 七/毛), not a fine terminal.

    The cap length is capped at ``terminal_cap_em``.  That is deliberately
    larger than a dot's short cap: the flat cut at the end of a 平捺 can be
    up to about 0.1 em long and is still a fine terminal.

    The local ink at the cap must be below the terminal threshold.  The
    returned tuples are ``(cap, node_a, node_b, continuation_a, continuation_b)``.
    """
    if not getattr(params, "terminal_cap_protect", False):
        return []
    cap_max = params.terminal_cap_em * em
    cont_min = params.terminal_cap_continuation_em * em
    ink_limit = (params.terminal_cap_ink_scale
                 * params.terminal_ink_ratio * params.target_v)
    diag_min = params.terminal_cap_diag_min
    caps = []
    for c in contours:
        for e in c.edges:
            if not e.samples or e.length() > cap_max or e.length() < 1e-6:
                continue
            a, b = e.start, e.end
            ca, cb = _other_edge(a, e), _other_edge(b, e)
            if ca is None or cb is None or ca is e or cb is e:
                continue
            if ca.length() < cont_min or cb.length() < cont_min:
                continue
            t_a, t_b = ca.tangent(0.5), cb.tangent(0.5)
            if (abs(float(t_a[1])) < params.terminal_cap_min_slant
                    or abs(float(t_b[1])) < params.terminal_cap_min_slant):
                continue
            if float(np.dot(_tangent_away(ca, a),
                            _tangent_away(cb, b))) < params.terminal_cap_dir_dot:
                continue
            if (_is_horizontal_edge(ca, params, em)
                    and _is_horizontal_edge(cb, params, em)
                    and e.length() <= _BAR_CAP_MAX_EM * em
                    and e.length() >= _BAR_CAP_WIDTH_RATIO
                    * min(_edge_width(ca), _edge_width(cb))):
                continue
            if _is_horizontal_edge(e, params, em):
                diagonal = True
                for cont in (ca, cb):
                    t = cont.tangent(0.5)
                    if (abs(float(t[0])) < diag_min
                            or abs(float(t[1])) < diag_min):
                        diagonal = False
                        break
                if not diagonal:
                    continue
            inks = [e.samples[0].ink, e.samples[-1].ink]
            for edge, node in ((ca, a), (cb, b)):
                v = _end_ink(edge, node)
                if v is not None:
                    inks.append(v)
            if min(inks) > ink_limit:
                continue
            caps.append((e, a, b, ca, cb))
    return caps


def apply_terminal_cap_protection(contours, params, em=2048.0):
    """Freeze every detected flat terminal cap and its two side ends.

    This is the direct port of SlabAuto's universal short-edge preservation
    into the SongHei pipeline.  Only the cap and the two side ends are
    pinned; the rest of the stroke keeps the SongHei target law and gray
    control.  Horizontal side ends are never pinned here, so the 智/日 inner
    horizontal regression remains fixed.
    """
    caps = find_terminal_caps(contours, params, em=em)
    for e, a, b, ca, cb in caps:
        e.off0 = 0.0
        e.off1 = 0.0
        for node, cont in ((a, ca), (b, cb)):
            if cont.end is node:
                cont.off1 = 0.0
            elif cont.start is node:
                cont.off0 = 0.0
    return caps


def _merge_collinear_verticals(verticals, em, gap_tol):
    """Join nearly collinear vertical edge segments across tiny seams.

    Overlapping source components can leave a small geometric break in one
    vertical side even when the raster ink is continuous.  Bar stacks are
    connected through those sides, so bridge only near-collinear segments
    separated by no more than ``gap_tol``.
    """
    merged = []
    x_tol = 0.01 * em
    for vx, vy0, vy1 in verticals:
        current = [float(vx), float(vy0), float(vy1)]
        changed = True
        while changed:
            changed = False
            for i, (ox, oy0, oy1) in enumerate(merged):
                if abs(current[0] - ox) > x_tol:
                    continue
                if current[2] + gap_tol < oy0 or oy1 + gap_tol < current[1]:
                    continue
                current[0] = 0.5 * (current[0] + ox)
                current[1] = min(current[1], oy0)
                current[2] = max(current[2], oy1)
                merged.pop(i)
                changed = True
                break
        merged.append(tuple(current))
    return merged


def _horizontal_bar_stacks(contours, params, em):
    """Group horizontal bars into vertical stacks with the same enclosure.

    A bar is a pair of opposite horizontal sides that bound a local ink band.
    Bars are connected through vertical edges that touch their ends, so a
    stack is a closed 口/日/目/田-like component rather than an arbitrary
    collection of parallel strokes.  Only stacks meeting the configured bar
    count and source-width ratio are returned.
    """
    items = []
    for c in contours:
        for e in c.edges:
            if not e.samples or e.length() < 0.05 * em:
                continue
            if not _is_horizontal_edge(e, params, em):
                continue
            if abs(float(e.tangent(0.5)[1])) >= 0.30:
                continue
            a, b = e.start.pos, e.end.pos
            nrm = float(np.mean([float(s.normal[1]) for s in e.samples]))
            items.append((e, min(float(a[0]), float(b[0])),
                          max(float(a[0]), float(b[0])),
                          0.5 * (float(a[1]) + float(b[1])), nrm))

    bars = []
    used = set()
    for i, (e, x0, x1, y, ny) in enumerate(items):
        if i in used:
            continue
        best = None
        for j, (_f, u0, u1, v, my) in enumerate(items):
            if j <= i or j in used or ny * my > -0.5:
                continue
            sep = abs(y - v)
            if sep < 0.01 * em or sep > 0.07 * em:
                continue
            overlap = min(x1, u1) - max(x0, u0)
            if overlap < 0.5 * min(x1 - x0, u1 - u0):
                continue
            if best is None or sep < best[0]:
                best = (sep, j)
        if best is None:
            continue
        j = best[1]
        f, u0, u1, v, my = items[j]
        used.add(i)
        used.add(j)
        y0, y1 = sorted((y, v))
        bars.append({"edges": (e, f), "x0": min(x0, u0),
                     "x1": max(x1, u1), "y0": y0, "y1": y1,
                     "width": y1 - y0})

    if len(bars) < params.bar_consistency_min_bars:
        return []

    verticals = []
    for c in contours:
        for e in c.edges:
            if not e.samples or e.length() < 0.05 * em:
                continue
            if abs(float(e.tangent(0.5)[1])) < 0.8:
                continue
            a, b = e.start.pos, e.end.pos
            y0, y1 = sorted((float(a[1]), float(b[1])))
            verticals.append((0.5 * (float(a[0]) + float(b[0])), y0, y1))

    parent = list(range(len(bars)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        pi, pj = find(i), find(j)
        if pi != pj:
            parent[pj] = pi

    tol = 0.03 * em
    verticals = _merge_collinear_verticals(verticals, em, tol)
    for vx, vy0, vy1 in verticals:
        touched = []
        for i, bar in enumerate(bars):
            if (abs(vx - bar["x0"]) > tol
                    and abs(vx - bar["x1"]) > tol):
                continue
            if min(vy1, bar["y1"]) + tol < max(vy0, bar["y0"]):
                continue
            touched.append(i)
        for i in touched:
            for j in touched:
                if i < j:
                    union(i, j)

    groups = {}
    for i in range(len(bars)):
        groups.setdefault(find(i), []).append(bars[i])
    out = []
    for group in groups.values():
        if len(group) < params.bar_consistency_min_bars:
            continue
        widths = [bar["width"] for bar in group]
        if min(widths) / max(widths) < params.bar_consistency_source_ratio:
            continue
        out.append(group)
    return out


def apply_bar_consistency(contours, params, em=2048.0):
    """Equalize final thickness within qualified horizontal-bar stacks.

    A SongHei wants the horizontal strokes of a 口/日/目/田-like enclosure to
    read at one weight.  Local grey coverage, however, is higher on the side
    facing a dense neighbour, so the top and bottom bars can acquire different
    final thicknesses.  This pass leaves source-width differences to the
    target law, then moves the final estimated thickness of every bar in a
    qualified stack toward the stack mean.  Stacks with fewer than
    ``bar_consistency_min_bars`` bars, or whose source widths are too unequal,
    are left alone.  The pass is transactional: if the trial offsets change
    the cleaned counter count, the offsets are restored.
    """
    if not params.bar_consistency_protect:
        return []
    limit = max(params.max_offset_em * em, 1.0)
    groups = _horizontal_bar_stacks(contours, params, em)
    if not groups:
        return []

    def holes():
        new_contours = geometry.offset_contours(contours, limit=limit)
        return geometry.path_hole_count(
            geometry.clean_path(geometry.contours_to_path(new_contours)))

    before_holes = holes()
    saved = [(edge, edge.off0, edge.off1)
             for group in groups for bar in group
             for edge in bar["edges"]]

    def mean_off(edge):
        return 0.5 * (float(edge.off0) + float(edge.off1))

    for group in groups:
        widths = [bar["width"] + mean_off(bar["edges"][0])
                  + mean_off(bar["edges"][1]) for bar in group]
        target = float(np.mean(widths))
        for bar, width in zip(group, widths, strict=True):
            delta = 0.5 * (target - width)
            for edge in bar["edges"]:
                edge.off0 = float(np.clip(edge.off0 + delta, 0.0, limit))
                edge.off1 = float(np.clip(edge.off1 + delta, 0.0, limit))

    if holes() != before_holes:
        for edge, off0, off1 in saved:
            edge.off0, edge.off1 = off0, off1
        return []
    return groups


def complexity_factor(contours, params, em):
    n = count_horizontal_edges(contours, em, params.density_min_len_em,
                               params)
    f = 1.0 - params.density_k * smoothstep(
        params.density_lo, params.density_hi, float(n))
    return max(params.density_floor, f), n


def compute_target_offsets(contours, params, em=2048.0):
    """Set per-edge offsets according to the SongHei target-width law.

    Every edge receives one uniform offset; the offset is measured from the
    edge's median ink, its own orientation target, the relative width cap,
    and a conservative percentile of its clearance.  Uniform edge offsets
    keep a bar straight; corner reconstruction is left to
    :func:`geometry.offset_contours`.
    """
    cf, _n = complexity_factor(contours, params, em)
    tv = params.target_v * cf
    th = tv * params.target_h_ratio
    td = tv * params.target_d_ratio
    stacked = _parallel_horizontal_stack(contours, params, em)

    for c in contours:
        for e in c.edges:
            if not e.samples:
                e.off0 = e.off1 = 0.0
                continue
            w = _edge_width(e)
            if w <= 0.0:
                e.off0 = e.off1 = 0.0
                continue
            target = _orientation_target(e, tv, th, td, params, em)
            off = 0.5 * max(0.0, target - w)
            off = min(off, params.width_gain_cap * w)
            off = min(off, params.max_offset)
            gap = _edge_clearance(e, params.clearance_q)
            if gap < 1e8:
                off = min(off, params.clearance_ratio * gap)
            t = e.tangent(0.5)
            is_horizontal = _is_horizontal_edge(e, params, em)
            is_slanted = (is_horizontal
                          and abs(float(t[1])) >= 0.30)
            has_stack = (True if not is_horizontal or is_slanted
                         else id(e) in stacked)
            off *= _edge_gray_factor(e, params, w, is_horizontal,
                                     is_slanted, has_stack=has_stack)
            if (not is_horizontal
                    and e.length() < params.terminal_short_edge_em * em
                    and w < params.terminal_ink_ratio * tv):
                off = 0.0
            off = max(0.0, float(off))
            for s in e.samples:
                s.off = off
            e.off0 = e.off1 = off

    # Keep smooth joins continuous.  Corner joins are rebuilt by the
    # intersection of the two moved edge lines in geometry.offset_contours.
    for c in contours:
        for n in c.nodes:
            if (not n.corner and n.incoming is not None
                    and n.outgoing is not None):
                v = 0.5 * (n.incoming.off1 + n.outgoing.off0)
                n.incoming.off1 = v
                n.outgoing.off0 = v

    _apply_area_budget(contours, params)


def _apply_area_budget(contours, params):
    """Optional per-glyph ink-area guard.

    The exact union area needs pathops; for an estimate we use the signed
    contour area of the input and the first-order gain ``sum(e * ds)``.
    Only the worst outliers are touched, and the scale is uniform so the
    relative stroke ordering is preserved.
    """
    cap = float(params.area_cap)
    if cap <= 1.0:
        return
    try:
        path = geometry.contours_to_path(contours)
        area0 = abs(float(path.area)) if path.bounds is not None else 0.0
    except Exception:
        return
    if area0 <= 1.0:
        return
    gain = sum(0.5 * (e.off0 + e.off1) * e.length()
               for c in contours for e in c.edges if e.samples)
    if gain <= 0.0:
        return
    ratio = 1.0 + gain / area0
    if ratio <= cap:
        return
    scale = max(0.15, min(1.0, (cap - 1.0) * area0 / gain))
    for c in contours:
        for e in c.edges:
            e.off0 *= scale
            e.off1 *= scale
            for s in e.samples:
                s.off *= scale
