"""Local ink measurement and continuity helpers.

The probes are raster based.  For each outline edge we take a few samples,
then measure:

* the medial-ball radius (half of the local ink thickness);
* the perpendicular chord through the stroke;
* the grey level just inside/on the outline;
* the clear gap on the outward side.

All distances are returned in font units.  The estimators are deliberately
conservative: chord and medial-ball measurements are combined by taking the
smaller value, so junctions and stroke ends cannot inflate a stroke weight.
"""

from __future__ import annotations

import numpy as np

from .raster import GlyphRaster


def sample_edges(contours, raster: GlyphRaster, em=2048.0,
                 samples_per_edge=5, min_edge=10.0, max_t_em=0.48):
    """Attach Sample objects (position, normal) to every outline edge."""
    all_samples = []
    for c in contours:
        for e in c.edges:
            L = e.length()
            e.samples = []
            if L < min_edge:
                continue
            t0 = min(0.3, max(0.04, 30.0 / L))
            n = int(np.clip(np.ceil(L / 300.0) + 2, 2, samples_per_edge))
            n = max(n, 2)
            ts = np.linspace(t0, 1.0 - t0, n)
            if L < 70.0:
                ts = np.array([0.5])
            for t in ts:
                p = e.point(t)
                tg = e.tangent(t)
                nrm = c.outward(tg)
                s = _Sample(t=t, pos=p, normal=nrm)
                s._edge = e
                e.samples.append(s)
                all_samples.append(s)
    return all_samples


class _Sample:
    __slots__ = ("t", "pos", "normal", "half_width", "ink", "gray",
                 "clearance", "raw_off", "off", "chord", "_edge")

    def __init__(self, t, pos, normal):
        self.t = t
        self.pos = pos
        self.normal = normal
        self.half_width = 0.0
        self.ink = 0.0
        self.gray = 0.5
        self.clearance = 1e9
        self.raw_off = 0.0
        self.off = 0.0
        self.chord = 0.0
        self._edge = None


def probe_half_widths(samples, raster: GlyphRaster, max_t_em=0.48, em=2048.0,
                      tol_px=1.2):
    """Vectorised medial-ball probe along the inward normal.

    We walk inward and stop where the distance-to-ink field stops tracking
    the walk distance.  The last such point approximates the tangent
    inscribed-disc radius.
    """
    if not samples:
        return
    pts = np.array([s.pos for s in samples], dtype=np.float64)
    nrm = np.array([s.normal for s in samples], dtype=np.float64)

    step = raster.scale
    tmax = max_t_em * em
    tgrid = np.arange(0.0, tmax + step, step)
    q = pts[:, None, :] - nrm[:, None, :] * tgrid[None, :, None]
    din = raster.sample(raster.din, q)          # S x T

    ok = din >= (tgrid[None, :] - tol_px * raster.scale)
    rev = ok[:, ::-1]
    last = rev.argmax(axis=1)
    has = rev.any(axis=1)
    idx = np.where(has, len(tgrid) - 1 - last, -1)

    n_s = len(samples)
    hw = np.zeros(n_s)
    valid = idx >= 0
    if valid.any():
        jj = np.clip(idx, 0, len(tgrid) - 2)
        rows = np.arange(n_s)
        f0 = din[rows, jj] - tgrid[jj]
        f1 = din[rows, jj + 1] - tgrid[jj + 1]
        den = f1 - f0
        good = np.abs(den) > 1e-9
        frac = np.where(good, f0 / np.where(good, den, 1.0), 0.0)
        t = tgrid[jj] + frac * (tgrid[jj + 1] - tgrid[jj])
        t = np.clip(t, tgrid[jj], tgrid[jj + 1])
        t[idx == len(tgrid) - 1] = tgrid[-1]
        hw = np.where(valid, np.maximum(t - tol_px * raster.scale, 0.0), 0.0)
    for s, h in zip(samples, hw, strict=True):
        s.half_width = float(max(h, 0.0))
        s.ink = float(min(2.0 * h, em))


def probe_chord(samples, raster: GlyphRaster, em=2048.0, max_t_em=0.36):
    """Ink thickness just across the outline, measured along the inward normal."""
    if not samples:
        return
    pts = np.array([s.pos for s in samples], dtype=np.float64)
    nrm = np.array([s.normal for s in samples], dtype=np.float64)
    step = max(raster.scale, 2.0)
    tmax = max_t_em * em
    tgrid = np.arange(step, tmax + step, step)
    q = pts[:, None, :] - nrm[:, None, :] * tgrid[None, :, None]
    din = raster.sample(raster.din, q)
    inside = din > 0.35 * raster.scale

    S, T = inside.shape
    start = inside.argmax(axis=1)
    has_start = inside.any(axis=1)
    ar = np.arange(T, dtype=np.int64)[None, :]
    after = (~inside) & (ar > start[:, None])
    has_exit = after.any(axis=1)
    j = after.argmax(axis=1)
    chord = np.where(has_exit, tgrid[j] - 0.5 * step, tmax)
    chord = np.where(has_start, chord, 0.0)
    for s, c in zip(samples, chord, strict=True):
        s.chord = float(max(c, 0.0))
        ink = min(s.chord, 2.0 * s.half_width)
        s.ink = float(min(ink, em))
        s.half_width = 0.5 * s.ink


def probe_gray(samples, raster: GlyphRaster, em=2048.0):
    """Sample the local-neighbourhood coverage at each boundary sample."""
    if not samples:
        return
    pts = np.array([s.pos for s in samples], dtype=np.float64)
    g = raster.sample(raster.gray, pts)
    for s, v in zip(samples, g, strict=True):
        s.gray = float(np.clip(v, 0.0, 1.0))


def probe_clearance(samples, raster: GlyphRaster, max_t_em=0.10, em=2048.0):
    """Distance across the empty gap on the outward side of a sample."""
    if not samples:
        return
    pts = np.array([s.pos for s in samples], dtype=np.float64)
    nrm = np.array([s.normal for s in samples], dtype=np.float64)
    step = max(raster.scale, 2.0)
    tmax = max_t_em * em
    tgrid = np.arange(step, tmax + step, step)
    q = pts[:, None, :] + nrm[:, None, :] * tgrid[None, :, None]
    dout = raster.sample(raster.dout, q)
    gap = 2.0 * np.max(dout, axis=1)
    for s, g in zip(samples, gap, strict=True):
        s.clearance = float(max(g, 2.0 * step))


def apply_continuity(contours, params, em=2048.0):
    """Unify offsets along collinear side segments carved by crossings.

    A long Ming stem is often split into several outline edges by the
    horizontals it meets.  Measuring each segment on its own makes the stem
    step in and out at junctions.  Segments that are collinear, share an
    outward direction and are separated by at most ``continuity_gap_em`` are
    chained and each endpoint is blended toward the chain median.
    """
    if params.continuity <= 0:
        return
    thr = float(np.sin(np.deg2rad(params.continuity_angle_deg)))
    items = []
    for c in contours:
        for e in c.edges:
            if e.ctrl is not None:
                continue
            p0, p1 = e.start.pos, e.end.pos
            d = p1 - p0
            L = float(np.hypot(*d))
            if L < 1e-6:
                continue
            t = d / L
            n = c.outward(t)
            if abs(t[0]) <= thr and abs(t[1]) >= 0.9:
                axis = "v"
                pos = 0.5 * (p0[0] + p1[0])
                lo, hi = sorted((p0[1], p1[1]))
                sign = 1 if n[0] > 0 else -1
            elif abs(t[1]) <= thr and abs(t[0]) >= 0.9:
                axis = "h"
                pos = 0.5 * (p0[1] + p1[1])
                lo, hi = sorted((p0[0], p1[0]))
                sign = 1 if n[1] > 0 else -1
            else:
                continue
            items.append([axis, sign, pos, lo, hi, L, e])

    groups = {}
    for it in items:
        groups.setdefault((it[0], it[1]), []).append(it)

    gap = params.continuity_gap_em * em
    for arr in groups.values():
        arr.sort(key=lambda z: z[2])
        pos_clusters = []
        for it in arr:
            if (pos_clusters
                    and abs(it[2] - pos_clusters[-1][-1][2])
                    <= params.continuity_pos_tol):
                pos_clusters[-1].append(it)
            else:
                pos_clusters.append([it])
        for pc in pos_clusters:
            pc.sort(key=lambda z: z[3])
            chains = [[pc[0]]]
            for it in pc[1:]:
                if it[3] - chains[-1][-1][4] <= gap:
                    chains[-1].append(it)
                else:
                    chains.append([it])
            for ch in chains:
                if len(ch) >= 2:
                    vals = np.array([max(it[6].off0, it[6].off1) for it in ch])
                    target = float(np.median(vals))
                    for it in ch:
                        e = it[6]
                        e.off0 += params.continuity * (target - e.off0)
                        e.off1 += params.continuity * (target - e.off1)
                elif ch[0][5] > 0.05 * em:
                    e = ch[0][6]
                    if abs(e.off0 - e.off1) > 2.0:
                        m = 0.5 * (e.off0 + e.off1)
                        w = 0.35 * params.continuity
                        e.off0 += w * (m - e.off0)
                        e.off1 += w * (m - e.off1)
