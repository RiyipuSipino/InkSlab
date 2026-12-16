"""Name-table and weight-class handling for generated masters."""

from __future__ import annotations

import re
from dataclasses import dataclass

from fontTools.ttLib.tables import ttProgram

STYLE_WEIGHTS = {
    "Thin": 100,
    "ExtraLight": 200,
    "Light": 300,
    "Regular": 400,
    "Medium": 500,
    "SemiBold": 600,
    "Bold": 700,
    "ExtraBold": 800,
    "Black": 900,
}


@dataclass
class Naming:
    """Optional output naming.

    If neither ``family`` nor ``style`` is provided, the source name table is
    preserved.  Providing one of them rewrites the family/subfamily records
    consistently.  A new family name should normally be supplied for any
    generated master, so it does not masquerade as the source family.
    """

    family: str | None = None
    style: str | None = None
    weight: int | None = None
    version: str | None = None

    def has_name_override(self) -> bool:
        return self.family is not None or self.style is not None

    def effective_weight(self, current: int) -> int:
        if self.weight is not None:
            return int(self.weight)
        if self.style in STYLE_WEIGHTS:
            return STYLE_WEIGHTS[self.style]
        return int(current)


def _source_version(font) -> str:
    for rec in font["name"].names:
        if rec.nameID == 5:
            try:
                m = re.search(r"Version\s+([0-9.]+)", rec.toUnicode())
            except Exception:
                continue
            if m:
                return m.group(1)
    try:
        return f"{font['head'].fontRevision:.3f}"
    except Exception:
        return "1.000"


def set_naming(font, naming: Naming) -> None:
    """Update the name table and OS/2 weight fields.

    The routine intentionally writes one family/style pair to all name
    records rather than leaving stale translations from the source family.
    """
    name = font["name"]
    source_family = name.getDebugName(1) or "Untitled"
    source_style = name.getDebugName(2) or "Regular"
    old_weight = int(font["OS/2"].usWeightClass)
    weight = naming.effective_weight(old_weight)
    version = naming.version or _source_version(font)

    family = naming.family or source_family
    style = naming.style or source_style

    if naming.has_name_override():
        for rec in list(name.names):
            nid = rec.nameID
            if nid == 1:
                value = family
            elif nid == 2:
                value = style
            elif nid == 3:
                value = f"{family} {style}:Version {version}"
            elif nid == 4:
                value = f"{family} {style}"
            elif nid == 5:
                value = f"Version {version}"
            elif nid == 6:
                value = f"{family.replace(' ', '')}-{style.replace(' ', '')}"
            elif nid == 16:
                value = family
            elif nid == 17:
                value = style
            else:
                continue
            name.setName(value, nid, rec.platformID, rec.platEncID, rec.langID)

        # Make sure the Windows English records exist, including typographic
        # family/subfamily IDs used by modern shaping engines.
        for nid, value in ((1, family), (2, style),
                           (4, f"{family} {style}"),
                           (16, family), (17, style),
                           (6, f"{family.replace(' ', '')}-{style.replace(' ', '')}")):
            name.setName(value, nid, 3, 1, 0x409)
        name.setName(f"{family} {style}:Version {version}",
                     3, 3, 1, 0x409)
        name.setName(f"Version {version}", 5, 3, 1, 0x409)

    os2 = font["OS/2"]
    os2.usWeightClass = weight
    bold = weight >= 700
    if bold:
        os2.fsSelection = (os2.fsSelection & ~0x40) | 0x20
        font["head"].macStyle |= 0x1
    else:
        os2.fsSelection = (os2.fsSelection & ~0x20) | 0x40
        font["head"].macStyle &= ~0x1
    if hasattr(os2, "panose") and os2.panose is not None:
        os2.panose.bWeight = max(1, min(10, int(round(weight / 100.0))))
    try:
        font["head"].fontRevision = float(version)
    except ValueError:
        pass


def strip_hinting(font) -> None:
    """Remove bytecode that still points at the original outlines."""
    for tag in ("fpgm", "prep", "cvt "):
        if tag in font:
            del font[tag]
    for glyph in font["glyf"].glyphs.values():
        try:
            if getattr(glyph, "program", None) is None:
                glyph.program = ttProgram.Program()
                glyph.program.fromBytecode(b"")
        except Exception:
            pass


def update_sidebearings(font, names) -> None:
    hmtx = font["hmtx"]
    glyf = font["glyf"]
    for n in names:
        try:
            advance, _ = hmtx[n]
            hmtx[n] = (advance, glyf[n].xMin)
        except Exception:
            pass
