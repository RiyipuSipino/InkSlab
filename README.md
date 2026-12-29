# InkSlab

**Direction-aware target-width emboldening for static TrueType Ming/Song
typefaces.**

InkSlab turns a Ming/Song master into a lower-contrast **SongHei** weight.
Unlike a uniform outline offset, it measures each contour edge, grows hairlines
much more than structural stems, brakes growth in grey/dense junctions, and
keeps fine terminals at their source shape.  The method is deterministic and
outline-based: there is no raster tracing and no learned model.

This repository is a clean, general-purpose refactor of an in-house SongHei
research prototype.  It does **not** include the proprietary source fonts or
generated masters from the earlier full-family case study.  The accompanying
manuscript is also not included in this code-only repository.  The open
validation uses Noto Serif SC, released under the SIL Open Font License 1.1.

[中文说明](README.zh-CN.md) · [Method](docs/METHOD.md) ·
[Parameters](docs/PARAMETERS.md) · [Open-source guide (中文)](docs/OPEN_SOURCE.md)

## What it does

- Union-normalizes overlapping source contours before measurement, then
  measures stroke width with medial/chord probes on a supersampled outline.
- Applies orientation-specific targets: vertical stems first, with horizontal
  and diagonal targets as fractions of the vertical target.
- Uses a relative gain cap, clearance guard, per-glyph density compensation,
  ink-area budget and collinear continuity pass.
- Applies a local-neighbourhood coverage grey brake with separate
  vertical/horizontal calibration and a thick-stem exemption.
- Preserves fine terminals with two geometric detectors: an acute-node cluster
  and a flat-cap cluster that catches obtuse cap corners.
- Equalizes the final thickness of connected four-or-more-bar stacks
  (口/日/目/田-like enclosures) while leaving small or source-dissimilar stacks
  alone.
- Re-validates counters on the rounded glyph, retries with smaller offsets and
  safely falls back to the source outline if a counter still cannot be kept.
- Scales reference-unit parameters automatically to the source `unitsPerEm`.
- Provides calibration, build, audit, terminal-audit, preview and config
  commands, plus a Python API.

## Scope and status

- Version 0.3.0 is a research/engineering release, not a retail font pipeline.
- The accompanying manuscript and its source/data files are intentionally not
  included in this repository.
- Input: static TrueType `glyf` outlines. CFF/CFF2 and variable fonts are
  rejected with a clear error. Variable fonts should be instanced first.
- Simple glyphs are processed. Composite glyphs are counted and left unchanged.
- Hinting is removed; advances are preserved and sidebearings are updated.
- Output masters still need human inspection, hinting, layout/feature work and
  licensing review before publication.

## Install

Python 3.10 or newer is required.  The package is not on PyPI yet; install from
a clone:

```bash
git clone https://github.com/RiyipuSipino/InkSlab.git
cd InkSlab
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Runtime dependencies are `fonttools`, `numpy`, `scipy`, `skia-pathops`
(imported as `pathops`) and `Pillow`; see `pyproject.toml`.

## Quick start

Use a static Ming/Song master that you are entitled to modify:

```bash
inkslab calibrate fonts/MyMing-Regular.ttf
inkslab build fonts/MyMing-Regular.ttf \
  -o build/MyMing-SongHei-Regular.ttf \
  --family "My Ming SongHei" --style Regular --weight 400 --jobs 2 \
  --report build/my-ming-regular.json
inkslab audit fonts/MyMing-Regular.ttf build/MyMing-SongHei-Regular.ttf
inkslab audit-terminals fonts/MyMing-Regular.ttf build/MyMing-SongHei-Regular.ttf
inkslab specimen fonts/MyMing-Regular.ttf build/MyMing-SongHei-Regular.ttf \
  --out-png build/my-ming-specimen.png
```

The default target mode is `auto`: it measures the source's vertical median on
the built-in sample and sets the target to that median (in the 2048-upem
reference space).  A `--target-scale 1.1` makes the result correspondingly
heavier; `--target-mode fixed --target-v 150` gives an explicit target.

Write a complete config and edit it, rather than passing many flags:

```bash
inkslab init-config inkslab.json
inkslab build fonts/MyMing-Regular.ttf -o build/MyMing-SongHei-Regular.ttf \
  --config inkslab.json --family "My Ming SongHei" --style Regular --weight 400
```

Naming is optional.  Without `--family`/`--style` the source name records are
preserved, which is useful for design experiments but not recommended for a
public family.  See [examples/](examples/) for a four-master family manifest.

## Parameters

The full reference is in [docs/PARAMETERS.md](docs/PARAMETERS.md).  Every value
can be set in JSON, by CLI flags, or by `--set key=value`:

```json
{
  "target": {
    "mode": "auto",
    "scale": 1.0,
    "h_ratio": 0.95,
    "d_ratio": 0.97
  },
  "params": {
    "gray_radius_em": 0.08,
    "gray_protect": 0.35,
    "gray_h_protect": 0.45,
    "gray_h_isolated_scale": 0.0,
    "clearance_ratio": 0.32,
    "terminal_cap_protect": true,
    "bar_consistency_protect": true,
    "max_retries": 8,
    "counter_fallback": true
  },
  "output": {
    "family": "My Ming SongHei",
    "style": "Regular",
    "weight": 400
  }
}
```

Length fields `target`, `k`, `max_offset` and `continuity_pos_tol` are in a
2048-upem reference design space and are rescaled automatically.  Fields ending
in `_em` are fractions of the source em.  Increase `gray_protect` /
`gray_h_protect` or lower the corresponding `*_hi` threshold to brake more
aggressively in grey/dense regions; `gray_radius_em` controls how wide the
local-coverage neighbourhood is.  The horizontal brake applies in full only
to parallel horizontal stacks; `gray_h_isolated_scale` (default `0.0`) is the
fraction retained for a lone horizontal.  Use `inkslab params` to print all
defaults.

## Validation

The two validation data points are:

1. **A proprietary four-weight family**, 60,955 glyphs per master at 2048 upem,
   built with the specialized production branch.  This is the full-scale
   case study; the font itself is not redistributed.
2. **Noto Serif SC v2.02** (SIL OFL 1.1), instanced at wght 400/500/700/900 and
   subset to U+4E00–U+5FFF plus the calibration/audit characters: 4,654 glyphs
   per weight at 1000 upem.  This is the open, reproducible validation.

The audits report horizontal/vertical stroke medians, contrast, ink-area ratio,
lost counters and advance mismatches.  See
[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md) for the measurement protocol
and the reproduction procedure; the exact Noto version, source-file hash and
build parameters are recorded there.

Open validation quick view (Noto Serif SC, 69-character audit):

| wght | H/V (source → output) | area ratio |
|---:|---:|---:|
| 400 | 0.486 → 0.838 | 1.260 |
| 500 | 0.398 → 0.787 | 1.272 |
| 700 | 0.293 → 0.607 | 1.266 |
| 900 | 0.254 → 0.547 | 1.210 |

All four builds processed 4,654 non-empty glyphs with zero build errors, zero
lost counters and zero advance mismatches.  Raw measurement reports are not
included in this code-only repository; they can be regenerated from the
protocol in [docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md).

## Repository layout

```
src/inkslab/      engine, configuration, CLI, audits and preview
tests/            pytest suite with a synthetic TrueType fixture
examples/         default config, family manifest and API example
docs/             method, parameter reference, reproducibility and governance
.github/          CI, issue templates and security settings
```

## Font licensing and responsible use

The MIT license covers **this software**, not any font.  You must have the right
to modify an input font; output licensing and naming obligations are determined
by the input font and by any additional rights in the modifications.  Do not
commit font binaries, generated masters or proprietary output to this
repository.  The repository's `.gitignore` excludes common font/output patterns;
the open-source guide explains the release checks.

No font is bundled for the tests.  The synthetic test fixture is generated by
`tests/conftest.py`; the open validation font must be downloaded separately.

## Citation

If you use the software, cite the repository using `CITATION.cff`.  The code
is MIT-licensed; the documentation is CC BY 4.0 (see `LICENSE-docs.md`).  Once
a Zenodo DOI is assigned, replace the placeholder in `CITATION.cff`.

## Maintainers

See [docs/OPEN_SOURCE.md](docs/OPEN_SOURCE.md) for the release checklist,
license review, GitHub/PyPI/Zenodo steps and placeholders that must be replaced
before making the repository public.
