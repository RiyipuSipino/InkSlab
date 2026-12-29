# Reproducibility

This document records how the open validation measurements were produced.
The accompanying manuscript and its source/data files are not included in this
code-only repository.  InkSlab is deterministic; results still depend on the
exact source font, Python/fontTools versions, and the measurement settings
below.

## Environment

The reported runs used:

- Windows, Intel Core i7-11800H (8 cores / 16 threads)
- Python 3.13.13
- fontTools 4.62.1, NumPy 2.4.3, SciPy 1.17.1, skia-pathops 0.9.2
  (module `pathops`), Pillow 12.1.1
- InkSlab 0.2.0
- build settings: 384 ppem, supersampling 1, 2 worker processes

The build itself is deterministic for a fixed input and package version.  The
report timings are indicative, not part of the method.

The reported numbers below come from InkSlab 0.2.0.  InkSlab 0.3.0 adds the
glyph and build fixes listed in `CHANGELOG.md` (slanted flat caps,
horizontal-bar consistency, 捺 wedge protection, vertical seam stitching and
worker scheduling), so re-running the benchmark with 0.3.0 may change glyph
shapes relative to the 0.2.0 reports even though the procedure and defaults
are unchanged.

## Source fonts

### Noto Serif SC (open validation)

The source was the variable font installed as
`C:\Windows\Fonts\NotoSerifSC-VF.ttf`:

- family: Noto Serif SC
- version: 2.02 (name ID 5: `Version 2.02;241114204558;non-release`)
- unitsPerEm: 1000, glyphs: 31,058, variable `wght`
- SHA-256: `a4aed9985a5916fbf6690456f8732a9fccd517938e353165d4142b4f11a39280`
- license: SIL Open Font License 1.1

The font file is not redistributed.  Download a Noto Serif SC variable font and
use the same weight instances.  A different release of the font may produce
different target measurements and figures.

Instantiate the four static weights:

```python
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

for w in (400, 500, 700, 900):
    font = TTFont("C:/Windows/Fonts/NotoSerifSC-VF.ttf", lazy=True)
    static = instantiateVariableFont(
        font, {"wght": w}, inplace=False, updateFontNames=True)
    static.save(f"NotoSerifSC-{w}.ttf")
```

Subset each static instance to `U+4E00–U+5FFF` plus the calibration and audit
characters.  The open benchmark has 4,654 glyphs per weight:

```python
from fontTools import subset
from fontTools.ttLib import TTFont
from inkslab.samples import AUDIT_TEXT, CALIBRATION_TEXT

chars = "".join(dict.fromkeys(CALIBRATION_TEXT + AUDIT_TEXT))
for w in (400, 500, 700, 900):
    font = TTFont(f"NotoSerifSC-{w}.ttf")
    options = subset.Options()
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    options.name_legacy = True
    options.name_languages = ["*"]
    options.notdef_outline = True
    options.recalc_bounds = True
    options.drop_tables = []
    subsetter = subset.Subsetter(options=options)
    subsetter.populate(unicodes=list(range(0x4E00, 0x6000)))
    subsetter.populate(text=chars)
    subsetter.subset(font)
    font.save(f"NotoSerifSC-{w}-subset.ttf")
```

The open benchmark was produced with the default target mode (automatic
vertical-median target) and all default parameters.  Version 0.2.0
union-normalizes overlapping source contours before sampling; both the
calibration and audit therefore measure the source's true ink union.  The
69-character audit uses `inkslab.samples.AUDIT_TEXT` at 512 ppem.  The
24-character terminal audit uses
`造永智日口地也人心必求少小木本米火九飛風東國酬愛` and detects caps at 384 ppem.

Final target values obtained by auto calibration:

| wght | calibration glyphs | native vertical median | `target_v` (2048 reference) | fallback glyphs |
|---:|---:|---:|---:|---:|
| 400 | 43 | 60.59 | 124.09 | 0 |
| 500 | 43 | 71.875 | 147.20 | 2 |
| 700 | 43 | 108.333 | 221.87 | 1 |
| 900 | 43 | 120.957 | 247.72 | 2 |

### Family A (proprietary case study)

Family A is a private four-master Ming family at 2048 upem, 60,955 glyphs per
master (60,947 non-empty).  Its font files, generated masters and full-family
measurements are not included in this code-only repository.  The production
run uses the same local-neighbourhood coverage metric and
parallel-stack gate as public v0.2.0, with the production calibration
`gray_protect=0.40` / `gray_h_protect=0.50`; the public package uses
0.35 / 0.45.  The 69-character audit sample in that run had no overlapping
source contours; the public v0.2.0 adds a source-union normalization step and
a final horizontal-bar consistency pass for general fonts, while the
specialized production branch used for Family A kept its already-merged
outlines and did not apply the bar-consistency pass.  This distinction
prevents claiming a fully reproducible full-family build from public files
alone.

## Building and auditing the open benchmark

With the static subsets and the installed package:

```bash
for pair in "400 Regular" "500 Medium" "700 Bold" "900 Black"; do
  set -- $pair
  w=$1
  style=$2
  inkslab build "NotoSerifSC-${w}-subset.ttf" \
    -o "NotoSerifSC-${w}-InkSlab.ttf" \
    --family "Noto Serif SC InkSlab" --style "$style" --weight "${w}" \
    --jobs 2 --report "build-${w}.json"
  inkslab audit "NotoSerifSC-${w}-subset.ttf" "NotoSerifSC-${w}-InkSlab.ttf" \
    --report "audit-${w}.json"
done
```

The names/styles can be chosen arbitrarily; the measurements do not depend on
the name table.

Ablations for wght 400:

```bash
# No grey brake (terminal protection remains on)
inkslab build NotoSerifSC-400-subset.ttf -o ab-no-grey.ttf \
  --family "Noto Serif SC InkSlab NoGrey" --style Regular --weight 400 \
  --jobs 2 --set gray_protect=0 --set gray_h_protect=0

# Target law only (no grey, no terminal protection)
inkslab build NotoSerifSC-400-subset.ttf -o ab-target-only.ttf \
  --family "Noto Serif SC InkSlab TargetOnly" --style Regular --weight 400 \
  --jobs 2 --set gray_protect=0 --set gray_h_protect=0 \
  --set terminal_protect=0 --set terminal_cap_protect=false
```

Both ablation rows retain the default final horizontal-bar consistency pass;
they toggle only the grey control and the terminal passes.  Audit commands are
the same as above with the corresponding source/output pair.  The final
reports used for the validation table are not included in this code-only
repository; running the commands writes equivalent reports to the working
directory.

## Measurement notes

The audits report per-character rows (source/output H and V medians, area
ratios, hole counts, advance values).  Areas are computed after pathops
cleaning, both source and output; audit ppem is 512, while build measurement
ppem is 384.  Family A is proprietary and is not redistributed.
