# Parameter reference

InkSlab's configuration is a JSON document with three sections:

```json
{
  "target": { },
  "params": { },
  "output": { }
}
```

`target` decides how heavy the result is, `params` controls the measurement
and growth law, and `output` controls font naming.  The CLI can also override
any of these values.

## Units and target resolution

Edges are measured in the source font's design units.  To make one recipe
usable with both 1000- and 2048-upem fonts, **four length fields are expressed
in a reference design space of 2048 units per em**:

- `target.value` (fixed target)
- `params.target_v` (not written to the JSON; supplied by the target block)
- `params.k`
- `params.max_offset`
- `params.continuity_pos_tol`

They are linearly rescaled to the input `unitsPerEm` before measurement.  All
fields ending in `_em` are fractions of the em and need no rescaling.

The target can be resolved in two ways:

```json
{"mode": "auto", "scale": 1.0}
```

The builder measures the source's vertical median on a character sample and
sets

```
target_v_reference = vertical_median_native * (2048 / source_upem) * scale
```

This is the default and is recommended when the source weights differ.  A
scale of 1.0 makes the main stems the target.  A scale of 1.1 makes the result
correspondingly heavier.

```json
{"mode": "fixed", "value": 142.0}
```

The fixed value is a vertical target in the 2048 reference design space.  Use
`inkslab calibrate` to find sensible values.  The `value` field is ignored in
auto mode.

The horizontal and diagonal targets are fractions of the vertical target:
`target_h_ratio` (default 0.95) and `target_d_ratio` (default 0.97).

## `params` fields

### Target law and guards

| Field | Default | Meaning |
|---|---:|---|
| `width_gain_cap` | 0.90 | Each edge may grow by at most this fraction of its own median width. |
| `max_offset` | 120 | Hard per-side cap in reference design units. |
| `clearance_q` | 40 | Percentile of the measured clear-gap samples. |
| `clearance_ratio` | 0.32 | Fraction of the clear gap that growth may consume. |
| `density_k` | 0.55 | Strength of the per-glyph density compensation. |
| `density_lo` | 35 | Lower end of the long-horizontal-edge count window. |
| `density_hi` | 85 | Upper end of that window. |
| `density_floor` | 0.45 | Lower bound of the density scale. |
| `density_min_len_em` | 0.05 | Minimum edge length counted as a long horizontal. |
| `area_cap` | 1.0 | Optional ink-area increase cap; values ≤1 disable it. |
| `max_offset_em` | 0.10 | Hard geometric safety limit, separately from the target law. |

### Grey control

| Field | Default | Meaning |
|---|---:|---|
| `gray_radius_em` | 0.08 | Radius of the disk in which boundary ink coverage is averaged. |
| `gray_protect` | 0.35 | Maximum grey braking on vertical/diagonal edges. |
| `gray_lo`, `gray_hi` | 0.48, 0.60 | Smoothstep interval for that brake. |
| `gray_max_ink` | 1.3 | Ink above this multiple of `k` bypasses the vertical brake. |
| `gray_h_protect` | 0.45 | Maximum grey braking on horizontal edges. |
| `gray_h_lo`, `gray_h_hi` | 0.27, 0.39 | Smoothstep interval for horizontal edges. |
| `gray_h_max_ink` | 1.3 | Thick-stem exemption for the horizontal brake. |
| `gray_h_isolated_scale` | 0.0 | Fraction of the horizontal brake retained when no parallel horizontal neighbour is present. |
| `k` | 65 | Reference ink threshold for the thick-stem exemptions (reference units). |
| `slanted_gray_scale` | 0.50 | Extra multiplier for shallow diagonal ("slanted horizontal") edges. |
| `slanted_horizontal_t_y` | 0.50 | Maximum `|t_y|` for an edge to be treated as a slanted horizontal. |
| `slanted_horizontal_min_em` | 0.08 | Minimum length for that classification. |

Higher `gray_protect` / `gray_h_protect` or a lower `hi` threshold increases the
amount of grey braking.  To make the metric less local, increase
`gray_radius_em`; this also changes the numerical scale, so the `lo`/`hi`
thresholds should be re-calibrated together with the radius.  The edge value
is the mean of the per-sample local coverage; no per-edge percentile is used.

The horizontal brake is intended for stacked parallel bars.  The engine builds
a small geometric stack set from other strict horizontals within the
neighbourhood range (0.5–2.0 radii, at least 25% horizontal overlap).  When a
horizontal edge has no such neighbour, only `gray_h_isolated_scale` of the
brake remains.  This prevents an oblique neighbour (for example the 撇 above
生's first 横 in 性) from reading as a dense stack and thinning a legitimate
horizontal; the stacked 言-bottom bars still receive the full brake.  Setting
`gray_h_isolated_scale` to `1.0` disables the distinction.

### Fine-terminal protection

| Field | Default | Meaning |
|---|---:|---|
| `terminal_protect` | 1.0 | Strength of the acute-node cluster (1 = completely freeze). |
| `terminal_ink_ratio` | 0.55 | Terminal ink threshold as a fraction of the vertical target. |
| `terminal_dot` | 0.0 | Minimum away-tangent dot for an acute terminal. |
| `terminal_short_em` | 0.06 | Maximum short-cap length linked to an acute tip. |
| `terminal_short_edge_em` | 0.12 | Maximum length of a short non-horizontal detail edge; also the minimum side length for a one-horizontal 捺 wedge. |
| `terminal_cap_protect` | true | Enable the independent flat-cap detector. |
| `terminal_cap_em` | 0.12 | Maximum cap length; covers short dot caps and longer flat cuts. |
| `terminal_cap_continuation_em` | 0.15 | Minimum length of each continuation edge. |
| `terminal_cap_dir_dot` | 0.30 | Minimum same-direction dot of the two continuations. |
| `terminal_cap_ink_scale` | 0.85 | Multiplier on `terminal_ink_ratio` for cap detection. |
| `terminal_cap_min_slant` | 0.10 | Both continuations must have at least this `|t_y|`. |
| `terminal_cap_diag_min` | 0.25 | Minimum x/y component for a horizontal cap's two diagonal sides. |

A fine 捺/平捺 tip may have one incident edge classified as horizontal and one
long diagonal edge.  When exactly one side is horizontal, both sides must be
longer than `terminal_short_edge_em`, the diagonal must have
`terminal_cap_min_slant <= |t_y| <= 0.95`, and both local inks must be below
the terminal threshold.  This protects long 袁/处 捺 tips without freezing the
short vertical cap of a normal horizontal bar end.

The cap detector deliberately excludes flat horizontal bar sides and U-shaped
counter bottoms.  It also rejects a short cap whose two continuations both
classify as horizontal and whose length reaches the narrower side's source
width: that is the flat cut of a slanted horizontal bar, not a fine tip.  A
tapered tip or a long flat 平捺 cap is still accepted.

Disabling both `terminal_protect` and
`terminal_cap_protect` gives a pure target-law build, which is useful for
ablations but not recommended for final output.

### Horizontal bar consistency

| Field | Default | Meaning |
|---|---:|---|
| `bar_consistency_protect` | true | Enable the final-thickness equalization pass. |
| `bar_consistency_min_bars` | 4 | Minimum connected horizontal bars in a qualifying stack. |
| `bar_consistency_source_ratio` | 0.80 | Minimum narrowest/widest source-width ratio for a stack. |

The pass operates after the terminal protection.  It finds strict horizontal
bars connected through vertical side edges, keeps stacks with enough similar
source bars, and moves their estimated final thicknesses toward the stack
mean.  Two- and three-bar compositions and stacks whose source bars differ by
more than the ratio are left unchanged.

### Continuity, raster and retries

| Field | Default | Meaning |
|---|---:|---|
| `continuity` | 0.65 | Blending strength for collinear stem segments cut by crossings. |
| `continuity_gap_em` | 0.12 | Maximum gap along an interrupted collinear chain. |
| `continuity_pos_tol` | 8 | Cross-position tolerance (reference units) for grouping chains. |
| `continuity_angle_deg` | 6 | Angular tolerance for recognition of a straight stem. |
| `ppem` | 384 | Raster resolution used by the ink probes. |
| `ss` | 1 | Raster supersampling factor. |
| `max_retries` | 8 | Retries with a reduced offset when a counter is lost. |
| `retry_scale` | 0.80 | Offset multiplier per retry. |
| `counter_fallback` | true | Keep the source glyph when all retries still lose a counter. |

The retry loop checks counters on the *rounded output glyph*, not only on the
floating-point path: a counter can survive path boolean operations and then
disappear when coordinates are rounded to the integer TrueType grid.

## `target` fields

| Field | Default | Meaning |
|---|---:|---|
| `mode` | `"auto"` | Use the source vertical median or a fixed value. |
| `scale` | 1.0 | Multiplier on the calibrated median in auto mode. |
| `value` | null | Fixed vertical target (reference units) in fixed mode. |
| `h_ratio` | 0.95 | Horizontal target / vertical target. |
| `d_ratio` | 0.97 | Diagonal target / vertical target. |
| `sample_chars` | null | Text for automatic calibration; null uses the built-in sample. |

## `output` fields

| Field | Default | Meaning |
|---|---:|---|
| `family` | null | New family name; null keeps the source family. |
| `style` | null | New subfamily name; null keeps the source style. |
| `weight` | null | New OS/2 weight class; null keeps the source class. |
| `version` | null | New version string; null keeps the source version. |

Supply a new family name for every public family.  Writing a new style also
infers a standard weight when `weight` is omitted (Regular=400, Medium=500,
SemiBold=600, Bold=700, Black=900).  The tool updates the name table, OS/2
weight and bold flags.

## CLI precedence

Configuration is loaded from `--config` (if any), then command-line overrides
are applied in this order:

1. `--target-mode`, `--target-scale`, `--target-v` and target ratios;
2. `--set KEY=VALUE` for any field in `params`;
3. `--family`, `--style`, `--weight` and `--version`.

For example:

```powershell
inkslab build fonts/MyMing-Regular.ttf -o build/MyMing-SongHei.ttf `
  --config examples/inkslab.json `
  --target-v 160 --set gray_h_protect=0.50 `
  --family "My Ming SongHei" --style Regular --weight 400
```

Use `inkslab params` to inspect all defaults and `inkslab init-config` to
generate a complete editable JSON file.
