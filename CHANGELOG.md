# Changelog

All notable changes are documented here.  This project follows semantic
versioning.

## [0.3.0] — 2026-12-30

- Fixed a flat-cap false positive on the left ends of slanted horizontal
  strokes (e.g. 七, 毛): a short bar cut whose two continuations are horizontal
  and at least as long as the narrower side is no longer frozen as a fine
  terminal.  Tapered 撇/捺/点/挑 caps and long flat 平捺 caps remain protected.
- Added a final-thickness consistency pass for connected horizontal-bar
  stacks of four or more bars (口/日/目/田-like enclosures), with a source-width
  similarity requirement.  It keeps top/bottom bars from acquiring visibly
  different final weights through local grey coverage while leaving small or
  source-dissimilar stacks untouched.  Controlled by `bar_consistency_protect`,
  `bar_consistency_min_bars` and `bar_consistency_source_ratio`.
- Added one-horizontal-side fine-wedge protection for 捺/平捺 tips whose
  shallow top edge is classified as horizontal (e.g. 袁, 处).  Both sides must
  be long, the diagonal not near-vertical, and both local inks low; a normal
  horizontal-bar end with a short vertical cap stays unprotected.
- Stitch nearly collinear vertical side segments across tiny seams before
  building horizontal-bar stacks, so overlapping source contours do not turn
  a 5-bar 黑 stack into separate 3+2 groups (e.g. 3.100 Bold/SemiBold).
- Parallel builds now default each worker to one BLAS/OpenMP thread and halve
  the worker count when a worker process dies, retrying its unfinished batches
  and falling back to serial execution if crashes continue.  This prevents
  high `--jobs` values from exhausting the Windows page file through
  per-worker OpenBLAS thread buffers, and replaces the old pool wait that
  could hang a build after a native worker crash.
- Extended the standard test suite from 20 to 31 tests, including worker-crash
  retry, concurrency back-off and single-thread BLAS checks.

## [0.2.0] — 2026-12-15

- Replaced the per-edge 80th-percentile (`g80`) grey control with a
  **local-neighbourhood coverage** metric: each boundary sample averages ink
  coverage over a disk of radius `gray_radius_em`; an edge uses the mean of
  its sample values.
- Added `gray_radius_em` (default `0.08` em); removed the old `gray_q` and
  `gray_sample_em` fields.
- Re-calibrated the horizontal/vertical grey thresholds for the new scale
  (`gray_h_lo/hi = 0.27/0.39`, `gray_lo/hi = 0.48/0.60`).
- Restricted the horizontal local-coverage brake to actual parallel-bar
  stacks.  A lone horizontal retains `gray_h_isolated_scale` of the brake
  (default `0.0`, i.e. no horizontal neighbourhood brake), so an oblique
  neighbour (e.g. the 撇 above 生's first 横 in 性) no longer thins it.
  Stacked 言-bottom bars keep the full brake.
- Added stack-detection and isolated-bar tests; the standard test suite now
  has 20 tests.

## [0.1.0] — 2026-12-15

Initial public release.

- Generic outline-space target-width engine extracted from the SongHei
  research prototype.
- Automatic target calibration from a source-family vertical median, with
  optional fixed targets.
- Source contours are union-normalized before measurement, so overlapping
  production outlines are treated as their true ink union.
- Orientation-specific vertical/horizontal/diagonal targets and a relative
  width-gain cap.
- Local grey brake, clearance guard, density compensation, ink-area budget and
  collinear continuity pass.
- Acute-terminal and flat-cap terminal protection.
- Rounded-glyph counter validation, retry scaling and safe source fallback.
- Upem-independent parameter space (2048 reference units), support for
  arbitrary static TrueType upem.
- CLI: `build`, `calibrate`, `audit`, `audit-terminals`, `specimen`,
  `init-config`, `params`.
- JSON configuration, complete parameter reference and method documentation.
- Synthetic-font test suite and an open Noto Serif SC validation case.
- Initial Chinese manuscript with English abstract under `paper/`.
- MIT code license, CC BY 4.0 manuscript notice and contributor/security/
  conduct documents.

### Known limitations

- Static TrueType `glyf` outlines only; CFF/CFF2 and variable fonts are
  rejected rather than silently processed.
- Input composite glyphs are skipped and left unchanged; they are not
  decomposed or expanded.
- Hinting instructions are removed.
- The advanced-tip detector is geometric, not semantic; extremely light
  sources can still have neighbouring growth fill a narrow cleft around a
  terminal.
