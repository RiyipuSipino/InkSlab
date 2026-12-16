"""Shared synthetic font fixtures for the InkSlab test suite."""

from __future__ import annotations

from pathlib import Path

import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen


def _rect(pen: TTGlyphPen, x0, y0, x1, y1, ccw=False):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if not ccw:
        pts = [(x0, y0), (x0, y1), (x1, y1), (x1, y0)]
    pen.moveTo(pts[0])
    for p in pts[1:]:
        pen.lineTo(p)
    pen.closePath()


def _glyph(rects):
    pen = TTGlyphPen(None)
    for x0, y0, x1, y1, ccw in rects:
        _rect(pen, x0, y0, x1, y1, ccw=ccw)
    return pen.glyph()


def make_synthetic_font(path: str, upem: int = 1000) -> str:
    """Write a tiny TrueType font with known bars and counters.

    The same geometry is used for 1000- and 2048-upem fixtures so tests can
    assert that the reference-space scaler is exact rather than tuned to one
    font format.
    """
    s = upem / 1000.0
    def sc(*values):
        return tuple(int(round(v * s)) for v in values)

    glyphs = {
        ".notdef": TTGlyphPen(None).glyph(),
        "uni4E00": _glyph([(*sc(200, 450, 800, 510), False)]),
        "uni4E8C": _glyph([(*sc(200, 700, 800, 760), False),
                           (*sc(200, 250, 800, 310), False)]),
        "uni4E09": _glyph([(*sc(200, 800, 800, 860), False),
                           (*sc(200, 500, 800, 560), False),
                           (*sc(200, 200, 800, 260), False)]),
        "uni5341": _glyph([(*sc(460, 200, 580, 800), False),
                           (*sc(200, 430, 800, 490), False)]),
        "uni53E3": _glyph([(*sc(300, 300, 700, 700), False),
                           (*sc(380, 380, 620, 620), True)]),
        "uni7530": _glyph([(*sc(300, 300, 700, 700), False),
                           (*sc(380, 380, 620, 620), True)]),
    }
    chars = "一二三十口田"
    char_to_glyph = {
        "一": "uni4E00", "二": "uni4E8C", "三": "uni4E09",
        "十": "uni5341", "口": "uni53E3", "田": "uni7530",
    }
    glyph_order = list(glyphs)
    cmap = {ord(ch): char_to_glyph[ch] for ch in chars}

    fb = FontBuilder(upem, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap(cmap)
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({gn: (upem, 0) for gn in glyph_order})
    fb.setupHorizontalHeader(ascent=int(round(upem * 0.88)),
                             descent=-int(round(upem * 0.12)))
    fb.setupNameTable({
        "familyName": "Synthetic Ming",
        "styleName": "Regular",
        "uniqueFontIdentifier": f"SyntheticMing-Regular;{upem}",
        "fullName": "Synthetic Ming Regular",
        "psName": "SyntheticMing-Regular",
        "version": "Version 1.000",
    })
    fb.setupOS2(
        sTypoAscender=int(round(upem * 0.88)),
        sTypoDescender=-int(round(upem * 0.12)),
        usWinAscent=int(round(upem * 0.88)),
        usWinDescent=int(round(upem * 0.12)),
        usWeightClass=400,
        sxHeight=int(round(upem * 0.5)),
        sCapHeight=int(round(upem * 0.7)),
    )
    fb.setupPost()
    fb.setupMaxp()
    fb.save(path)
    return path


@pytest.fixture(scope="session")
def synthetic_1000(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("fonts") / "synthetic-1000.ttf"
    make_synthetic_font(str(path), 1000)
    return path


@pytest.fixture(scope="session")
def synthetic_2048(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("fonts") / "synthetic-2048.ttf"
    make_synthetic_font(str(path), 2048)
    return path
