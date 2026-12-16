"""Built-in character samples used by calibration, audits and demos.

Both samples are public-domain classical Chinese text.  Characters missing
from a particular font are ignored by the tools; they do not need to cover
every East Asian repertoire.
"""

from __future__ import annotations

#: Short, structurally varied sample for estimating a source's main-stem
#: weight.  It contains many vertical, horizontal and diagonal strokes.
CALIBRATION_TEXT = (
    "永東國酬愛智日一十口田目月用同圖書畫人大小心江水之也"
    "永和九年歲在癸丑暮春之初會于會稽山陰之蘭亭"
)

#: Larger sample for change audits.  It mixes ordinary characters with very
#: dense characters so counter loss and ink-area change are easier to see.
AUDIT_TEXT = (
    "永東國酬愛智日一十口田目月用同圖書畫"
    "永和九年歲在癸丑暮春之初會于會稽山陰之蘭亭"
    "修禊事也群賢畢至少長咸集此地有崇山峻嶺茂林修竹"
    "龘齉齾爩麤龗灪厵纞虋靐鱻"
)

#: Default cells for a visual contact sheet.
SPECIMEN_CHARS = "永東國酬愛智日一十口田目月用同圖書畫"


def present_chars(font, text: str) -> str:
    """Return a de-duplicated string restricted to the font's cmap."""
    cmap = font.getBestCmap()
    return "".join(ch for ch in dict.fromkeys(text) if ord(ch) in cmap)
