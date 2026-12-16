"""Rasterisation and local ink fields used by the auto-bold pipeline.

Everything inside the pipeline is expressed in font units.  A glyph is
rendered into a square-ish coverage buffer at ``ppem`` pixels per em; the
buffer also carries the distance-to-ink fields used to measure local ink
amount ("墨量") and local grey density.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

# ---------------------------------------------------------------------------
# Coverage rasteriser (nonzero winding, area-ish sampling by supersampling)
# ---------------------------------------------------------------------------


def flatten_quad(p0, c, p1, tol=0.3):
    """Adaptively subdivide a quadratic bezier; returns points *excluding* p0."""
    p0 = np.asarray(p0, dtype=np.float64)
    c = np.asarray(c, dtype=np.float64)
    p1 = np.asarray(p1, dtype=np.float64)
    d = np.abs(p0 - 2.0 * c + p1).max()
    # max deviation of the chord is |p0 - 2c + p1| / 8; split n times
    n = int(np.ceil(np.sqrt(max(d, 1e-9) / (8.0 * tol))))
    n = max(2, min(n, 48))
    t = np.linspace(0.0, 1.0, n + 1)[1:, None]
    mt = 1.0 - t
    pts = mt * mt * p0 + 2.0 * mt * t * c + t * t * p1
    return pts


def flatten_contour(contour, tol=0.3):
    """Return an (N, 2) float array for a closed contour."""
    pts = [np.asarray(contour.nodes[0].pos, dtype=np.float64)]
    for seg in contour.edges:
        if seg.ctrl is None:
            pts.append(np.asarray(seg.end.pos, dtype=np.float64))
        else:
            pts.extend(flatten_quad(seg.start.pos, seg.ctrl, seg.end.pos, tol=tol))
    return np.asarray(pts, dtype=np.float64)


def _point_in_poly(poly, pt):
    x, y = pt
    x0, y0 = poly[:, 0], poly[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cond = (y0 > y) != (y1 > y)
    if not cond.any():
        return False
    xint = x0[cond] + (y - y0[cond]) * (x1[cond] - x0[cond]) / (y1[cond] - y0[cond])
    return bool(np.count_nonzero(x < xint) & 1)


def rasterize_polys_fast(polys, bbox, ppem, upem=2048.0, ss=2):
    """PIL based rasteriser for *nested* contours (even-odd by depth).

    The original outlines have already been merged, so contours are either
    disjoint or properly nested.  Drawing them from the largest to the
    smallest, filled/erased alternately, reproduces the nonzero fill without
    the cost of a per-row Python scanline loop.
    """
    from PIL import Image, ImageDraw

    xmin, ymin, xmax, ymax = bbox
    scale = ppem / float(upem)
    W = max(1, int(np.ceil((xmax - xmin) * scale)))
    H = max(1, int(np.ceil((ymax - ymin) * scale)))
    area_of = {}
    for i, poly in enumerate(polys):
        if len(poly) < 3:
            continue
        x, y = poly[:, 0], poly[:, 1]
        area_of[i] = abs(0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)))
    if not area_of:
        return np.zeros((H, W), dtype=np.float32)
    order = sorted(area_of, key=lambda i: -area_of[i])
    depths = []
    for idx in order:
        pt = polys[idx][0]
        depth = 0
        for jdx in order:
            if jdx == idx:
                continue
            if area_of[jdx] <= area_of[idx]:
                break
            if _point_in_poly(polys[jdx], pt):
                depth += 1
        depths.append(depth)

    img = Image.new('L', (W * ss, H * ss), 0)
    draw = ImageDraw.Draw(img)
    for idx, depth in zip(order, depths, strict=True):
        poly = polys[idx]
        pts = [((x - xmin) * scale * ss, (ymax - y) * scale * ss) for x, y in poly]
        draw.polygon(pts, fill=255 if depth % 2 == 0 else 0)
    if ss > 1:
        img = img.resize((W, H), Image.BOX)
    return np.asarray(img, dtype=np.float32) / 255.0


def rasterize_polys(polys, bbox, ppem, upem=2048.0, ss=2):
    """Scanline-fill closed polygons with nonzero winding.

    ``bbox`` is (xmin, ymin, xmax, ymax) in font units.  Returns a float32
    coverage array with row 0 at the *top* (y = ymax).
    """
    xmin, ymin, xmax, ymax = bbox
    scale = ppem / float(upem)
    W = max(1, int(np.ceil((xmax - xmin) * scale)))
    H = max(1, int(np.ceil((ymax - ymin) * scale)))
    SW, SH = W * ss, H * ss
    cov = np.zeros((SH, SW), dtype=np.float32)

    # all edges, in supersampled device coordinates (y up)
    e0 = []
    e1 = []
    for poly in polys:
        if len(poly) < 3:
            continue
        x = (poly[:, 0] - xmin) * scale * ss
        y = (poly[:, 1] - ymin) * scale * ss
        e0.append(np.stack([x, y], axis=1))
        e1.append(np.stack([np.roll(x, -1), np.roll(y, -1)], axis=1))
    if not e0:
        return np.asarray(np.zeros((H, W), dtype=np.float32))

    a = np.concatenate(e0).astype(np.float64)
    b = np.concatenate(e1).astype(np.float64)
    x0, y0 = a[:, 0], a[:, 1]
    x1, y1 = b[:, 0], b[:, 1]
    dy = y1 - y0
    keep = dy != 0.0
    if not keep.any():
        return np.zeros((H, W), dtype=np.float32)
    x0, y0, x1, y1, dy = x0[keep], y0[keep], x1[keep], y1[keep], dy[keep]
    dirs = np.where(dy > 0, 1, -1).astype(np.int32)
    ylo = np.minimum(y0, y1)
    yhi = np.maximum(y0, y1)

    yc = np.arange(SH, dtype=np.float64) + 0.5
    x_at = x0[None, :] + (yc[:, None] - y0[None, :]) * ((x1 - x0) / dy)[None, :]

    delta = np.zeros((SH, SW + 1), dtype=np.float32)
    for j in range(SH):
        active = (ylo <= yc[j]) & (yc[j] < yhi)
        if not active.any():
            continue
        xs = x_at[j, active]
        ds = dirs[active]
        idx = np.ceil(xs - 0.5).astype(np.int64)
        np.clip(idx, 0, SW, out=idx)
        delta[j] = np.bincount(idx, weights=ds, minlength=SW + 1)
    winding = np.cumsum(delta[:, :SW], axis=1)
    cov = (winding != 0).astype(np.float32)
    cov = cov.reshape(H, ss, W, ss).mean(axis=(1, 3))
    # rows were built bottom-up; the sampling helpers expect row 0 = ymax
    return np.ascontiguousarray(cov[::-1]).astype(np.float32)


# ---------------------------------------------------------------------------
# Ink fields
# ---------------------------------------------------------------------------


@dataclass
class GlyphRaster:
    """Coverage plus distance fields for one glyph.

    Coordinates are font units.  ``din`` is the distance from a point inside
    the ink to the nearest outline (the radius of the largest inscribed disc
    that is centred near it); ``dout`` is the distance from a point outside
    the ink to the nearest outline.
    """

    alpha: np.ndarray            # H x W, row 0 = ymax
    mask: np.ndarray
    din: np.ndarray              # font units, >= 0 inside
    dout: np.ndarray             # font units, >= 0 outside
    gray: np.ndarray             # local-neighborhood coverage, 0..1
    bbox: tuple
    ppem: int
    upem: float
    scale: float                 # font units per pixel
    pad: int                     # padding added around bbox, in px
    _shape: tuple = field(default_factory=tuple)

    # -- sampling helpers --------------------------------------------------
    def _to_frac(self, pts):
        pts = np.asarray(pts, dtype=np.float64)
        xmin, ymin, xmax, ymax = self.bbox
        fx = (pts[..., 0] - xmin) / self.scale + self.pad
        fy = (ymax - pts[..., 1]) / self.scale + self.pad
        return fx, fy

    def sample(self, arr, pts, outside=0.0):
        """Bilinear sample of ``arr`` at font-unit points."""
        fx, fy = self._to_frac(pts)
        coords = np.stack([fy, fx], axis=0)
        return ndimage.map_coordinates(arr, coords, order=1, mode='nearest',
                                       prefilter=False)

    def in_ink(self, pts):
        return self.sample(self.mask.astype(np.float32), pts) >= 0.5


def _edt(mask):
    """Euclidean distance transform (OpenCV when available)."""
    try:
        import cv2
        return cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    except Exception:  # pragma: no cover
        return ndimage.distance_transform_edt(mask).astype(np.float32)


def make_raster(contours, ppem=512, upem=2048.0, margin_em=0.06, ss=1,
                gray_ppem=128, gray_radius_em=0.08):
    polys = [flatten_contour(c) for c in contours]
    allpts = np.concatenate(polys, axis=0)
    xmin, ymin = allpts.min(axis=0)
    xmax, ymax = allpts.max(axis=0)
    margin = margin_em * upem
    bbox = (xmin - margin, ymin - margin, xmax + margin, ymax + margin)
    alpha = rasterize_polys_fast(polys, bbox, ppem, upem=upem, ss=max(ss, 2))

    scale = upem / ppem
    mask = alpha >= 0.5
    din_px = _edt(mask)
    dout_px = _edt(~mask)
    din = np.maximum(din_px - 0.5, 0.0) * scale
    dout = np.maximum(dout_px - 0.5, 0.0) * scale

    # Local-neighbourhood coverage: a low-resolution coverage averaged over
    # a fixed-radius disk.  Unlike a single boundary sample this sees several
    # nearby strokes (for example the stacked bars of a 言 bottom).
    factor = max(1, int(round(ppem / gray_ppem)))
    H, W = alpha.shape
    Hg, Wg = H // factor, W // factor
    small = alpha[:Hg * factor, :Wg * factor].reshape(Hg, factor, Wg, factor).mean(axis=(1, 3))
    radius_px = max(1.0, float(gray_radius_em) * gray_ppem)
    ri = int(np.ceil(radius_px))
    gy, gx = np.ogrid[-ri:ri + 1, -ri:ri + 1]
    kernel = ((gx * gx + gy * gy) <= radius_px * radius_px).astype(np.float32)
    kernel /= kernel.sum()
    gray = ndimage.convolve(small.astype(np.float32), kernel, mode='constant')
    gray_full = ndimage.zoom(gray, factor, order=1, grid_mode=True, mode='nearest')
    gray_full = gray_full[:H, :W]
    if gray_full.shape != (H, W):
        tmp = np.zeros((H, W), dtype=np.float32)
        hh = min(H, gray_full.shape[0])
        ww = min(W, gray_full.shape[1])
        tmp[:hh, :ww] = gray_full[:hh, :ww]
        gray_full = tmp

    return GlyphRaster(
        alpha=alpha, mask=mask, din=din, dout=dout, gray=gray_full.astype(np.float32),
        bbox=bbox, ppem=ppem, upem=upem, scale=scale, pad=0,
    )
