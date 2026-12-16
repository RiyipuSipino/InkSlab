# Notices and provenance

InkSlab is a general-purpose refactor of the earlier SongHei research
prototype. That prototype itself grew out of the author's `BoldAuto` and
`SlabAuto` experiments and from the MIT-licensed InkGrow engine. The code in
this repository is released under the MIT License; see `LICENSE`.

## Third-party software

The runtime dependencies are installed separately and remain under their own
licenses:

- [fontTools](https://github.com/fonttools/fonttools) — MIT
- [NumPy](https://numpy.org/) — BSD-3-Clause
- [SciPy](https://scipy.org/) — BSD-3-Clause
- [skia-pathops](https://github.com/fonttools/skia-pathops) — BSD-3-Clause
  (imported as `pathops`)
- [Pillow](https://python-pillow.org/) — HPND/PIL license

The test and build toolchain (pytest, ruff, matplotlib, Typst) is likewise not
bundled here.  The manuscript, its figure and typesetting pipeline, and its
compiled PDF are not included in this code-only repository.

## Fonts and experiments

No font binaries are distributed in this repository. Users must supply a
font they are entitled to modify. The license of an output master is
determined by the input font and by whatever additional copyright applies to
the modifications; the MIT license of this tool does not grant rights to
third-party typefaces.

The open validation uses instances of
[Noto Serif SC](https://fonts.google.com/noto/specimen/Noto+Serif+SC), released
under the SIL Open Font License 1.1. The font files are not committed. The
manuscript, specimen images and PDF are not included in this code-only
repository. The earlier full-family case study used a separate Ming test
family that remains proprietary to its owner and is not redistributed.

## Names

The names of upstream projects and typefaces are used only to describe
provenance and do not imply endorsement of InkSlab or of fonts generated with
it.
