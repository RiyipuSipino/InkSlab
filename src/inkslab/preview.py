"""Preview sheets and before/after metrics."""

from __future__ import annotations

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import geometry
from .raster import flatten_contour, rasterize_polys

DEFAULT_UPEM = 2048.0


def _fallback_font(size):
    """Find a small UI font without assuming one operating system."""
    candidates = (
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\msyh.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except Exception:
        return ImageFont.load_default()


def glyph_contours(glyph):
    return geometry.contours_from_glyph(glyph)


def _polys(contours, dx=0.0, dy=0.0):
    out = []
    for c in contours:
        p = flatten_contour(c)
        if dx or dy:
            p = p + np.array([dx, dy], dtype=np.float64)
        out.append(p)
    return out


def render_contours(contours, box, ppem, ss=3, em=DEFAULT_UPEM):
    # Use the nonzero-winding scanline renderer: CJK sources may contain
    # overlapping contours, which the fast nested-contour preview would
    # otherwise draw with visible gaps.
    return rasterize_polys(_polys(contours), box, ppem, em, ss=ss)


def render_glyph(glyph, ppem, box=None, ss=3, pad=40.0,
                 em=DEFAULT_UPEM):
    contours = glyph_contours(glyph)
    if box is None:
        if not contours:
            return np.zeros((ppem, ppem), np.float32), (0, 0, em, em)
        allp = np.concatenate(_polys(contours))
        xmin, ymin = allp.min(0)
        xmax, ymax = allp.max(0)
        box = (xmin - pad, ymin - pad, xmax + pad, ymax + pad)
    return render_contours(contours, box, ppem, ss=ss, em=em), box


def render_text(font, text, ppem=96, ss=3, box=None, line_gap_em=1.25):
    """Render a single line of text (or several, separated by \\n)."""
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    glyf = font["glyf"]
    upem = font["head"].unitsPerEm

    lines = text.split("\n")
    advances = []
    for line in lines:
        x = 0.0
        for ch in line:
            gn = cmap.get(ord(ch))
            if gn is None:
                gn = ".notdef"
            x += hmtx[gn][0]
        advances.append(x)
    width_units = max(advances + [upem * 0.6])
    line_h = upem * line_gap_em
    if box is None:
        box = (-upem * 0.08, -(len(lines) - 1) * line_h - upem * 0.45,
               width_units + upem * 0.08, upem * 1.05)

    polys = []
    for li, line in enumerate(lines):
        x = 0.0
        dy = -li * line_h
        for ch in line:
            gn = cmap.get(ord(ch))
            if gn is None:
                gn = ".notdef"
            glyph = glyf[gn]
            if glyph.numberOfContours > 0:
                for c in glyph_contours(glyph):
                    p = flatten_contour(c)
                    polys.append(p + np.array([x, dy], dtype=np.float64))
            x += hmtx[gn][0]
    alpha = rasterize_polys(polys, box, ppem, upem, ss=ss)
    return alpha, box


def _to_img(alpha):
    """Coverage -> display image (paper white, ink black)."""
    return Image.fromarray((np.clip(1.0 - alpha, 0, 1) * 255).astype(np.uint8))


def diff_image(a, b):
    """White paper, original in light grey, bold-only ink in red."""
    h, w = a.shape
    rgb = np.ones((h, w, 3), np.float32)
    rgb[..., 0] -= a * 0.72
    rgb[..., 1] -= a * 0.72
    rgb[..., 2] -= a * 0.72
    add = np.clip(b - a, 0, 1)
    rgb[..., 1] -= add * 0.85
    rgb[..., 2] -= add * 0.85
    return Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8))


def compare_glyph(font_a, font_b, ch, ppem=256, ss=3):
    cmap = font_a.getBestCmap()
    gn = cmap.get(ord(ch))
    ga = font_a["glyf"][gn]
    gb = font_b["glyf"][gn]
    ca = glyph_contours(ga)
    cb = glyph_contours(gb)
    pa = np.concatenate(_polys(ca))
    pb = np.concatenate(_polys(cb))
    allp = np.concatenate([pa, pb])
    xmin, ymin = allp.min(0)
    xmax, ymax = allp.max(0)
    upem = float(font_a["head"].unitsPerEm)
    pad = 0.03 * upem
    box = (xmin - pad, ymin - pad, xmax + pad, ymax + pad)
    a = render_contours(ca, box, ppem, ss, em=upem)
    b = render_contours(cb, box, ppem, ss,
                        em=float(font_b["head"].unitsPerEm))
    return a, b, box


def _label(img, text, xy, size=18, fill=(40, 40, 40)):
    d = ImageDraw.Draw(img)
    d.text(xy, text, font=_fallback_font(size), fill=fill)


def contact_sheet(font_a, font_b, chars, out_path, ppem=200, cols=8,
                  label_prefix=""):
    """Render a before/after sheet.

    Each cell contains the source glyph above the output glyph, so both
    outlines are visible at the same scale.  The row order is stated at the
    top of the sheet; the old implementation rendered only the source half.
    """
    cells = []
    for ch in chars:
        a, b, box = compare_glyph(font_a, font_b, ch, ppem=ppem, ss=3)
        ia = _to_img(a).convert("RGB")
        ib = _to_img(b).convert("RGB")
        w = max(ia.width, ib.width)
        h = max(ia.height, ib.height)
        cell = Image.new("RGB", (w, 2 * h + 30), (255, 255, 255))
        cell.paste(ia, ((w - ia.width) // 2, 0))
        cell.paste(ib, ((w - ib.width) // 2, h))
        d = ImageDraw.Draw(cell)
        d.rectangle([0, 0, w - 1, h - 1], outline=(220, 220, 220))
        d.rectangle([0, h, w - 1, 2 * h - 1], outline=(220, 220, 220))
        _label(cell, ch, (6, 2 * h + 4), size=18)
        cells.append(cell)
    cw = max(c.width for c in cells)
    chh = max(c.height for c in cells)
    rows = (len(cells) + cols - 1) // cols
    legend = label_prefix or "top: source   |   bottom: InkSlab"
    sheet = Image.new(
        "RGB",
        (cols * (cw + 8) + 8, 28 + rows * (chh + 8) + 8),
        (255, 255, 255),
    )
    _label(sheet, legend, (8, 4), size=16, fill=(80, 80, 80))
    for i, cell in enumerate(cells):
        r, c = divmod(i, cols)
        sheet.paste(cell, (8 + c * (cw + 8), 28 + r * (chh + 8)))
    sheet.save(out_path)
    return out_path


def diff_sheet(font_a, font_b, chars, out_path, ppem=200, cols=8):
    cells = []
    for ch in chars:
        a, b, box = compare_glyph(font_a, font_b, ch, ppem=ppem, ss=3)
        h, w = a.shape
        cell = Image.new("RGB", (w, h + 26), (255, 255, 255))
        cell.paste(diff_image(a, b), (0, 0))
        _label(cell, ch, (6, h + 2), size=18)
        cells.append(cell)
    cw = max(c.width for c in cells)
    chh = max(c.height for c in cells)
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cw + 8) + 8, rows * (chh + 8) + 8),
                      (255, 255, 255))
    for i, cell in enumerate(cells):
        r, c = divmod(i, cols)
        sheet.paste(cell, (8 + c * (cw + 8), 8 + r * (chh + 8)))
    sheet.save(out_path)
    return out_path


def text_compare(font_a, font_b, text, out_path, sizes=(18, 28, 48)):
    """Stacked paragraphs: original (grey) and bold (black) at several sizes."""
    panels = []
    for ppem in sizes:
        a, box = render_text(font_a, text, ppem=ppem, ss=3)
        b, _ = render_text(font_b, text, ppem=ppem, ss=3, box=box)
        h, w = a.shape
        header = 26
        panel = Image.new("RGB", (w + 20, h * 2 + header + 20), (255, 255, 255))
        panel.paste(_to_img(a).convert("RGB"), (10, header))
        panel.paste(_to_img(b).convert("RGB"), (10, header + h + 6))
        _label(panel, f"{ppem} px  original / bold", (10, 3), size=18)
        panels.append(panel)
    width = max(p.width for p in panels)
    height = sum(p.height for p in panels) + 10 * len(panels)
    sheet = Image.new("RGB", (width, height), (255, 255, 255))
    y = 0
    for p in panels:
        sheet.paste(p, (0, y))
        y += p.height + 10
    sheet.save(out_path)
    return out_path


def glyph_metrics(font_a, font_b, chars, ppem=256):
    out = []
    for ch in chars:
        a, b, box = compare_glyph(font_a, font_b, ch, ppem=ppem, ss=1)
        ca = glyph_contours(font_a["glyf"][font_a.getBestCmap()[ord(ch)]])
        cb = glyph_contours(font_b["glyf"][font_b.getBestCmap()[ord(ch)]])
        holes_a = geometry.path_hole_count(geometry.clean_path(geometry.contours_to_path(ca)))
        holes_b = geometry.path_hole_count(geometry.clean_path(geometry.contours_to_path(cb)))
        out.append({
            "char": ch,
            "ink_before": float(a.mean()),
            "ink_after": float(b.mean()),
            "ink_ratio": float(b.mean() / max(a.mean(), 1e-9)),
            "holes_before": holes_a,
            "holes_after": holes_b,
            "nodes_before": sum(len(c.nodes) for c in ca),
            "nodes_after": sum(len(c.nodes) for c in cb),
            "area_before": float(sum(abs(c.area) for c in ca)),
            "area_after": float(sum(abs(c.area) for c in cb)),
        })
    return out
