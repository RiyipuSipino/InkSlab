# Method

InkSlab is an outline-space, direction-aware **target-width emboldener**.  It
does not synthesize a new glyph, trace a raster image, or interpolate between
masters.  Each edge of the source outline is moved by an amount determined by
its measured ink width, orientation, local clearance, and local grey.  The
moved edges are then reconstructed and boolean-cleaned.

This document mirrors the implementation in `src/inkslab/`.  The mathematical
notation uses a 2048-unit em; the actual input upem is rescaled.

## 1. Outline representation

Static TrueType `glyf` outlines are converted to quadratic contours made of
nodes and edges.  Smooth nodes store their incoming/outgoing tangent and a
corner flag; edges expose samples, tangents, lengths, ink widths, clearance,
and grey values.

An edge \(e\) receives a **uniform** offset \(o_e\) on both sides.  Uniform
offsets keep straight bars straight.  At corners, the adjacent moved lines are
intersected; at smooth nodes the two endpoint offsets are averaged.  Edges are
offset by the line
\( \mathbf{x} \pm o_e \mathbf{n}_e \), where \(\mathbf{n}_e\) is the local
normal.

Before measurement, the source outline is converted to a pathops union with a
fixed winding, and the editable contour model is rebuilt from that union.  This
matters for production CJK fonts, which often store glyphs as overlapping
contours.  Offsetting each overlapped copy independently can offset one copy
outward and another inward, thinning one part of a bar while over-thickening
the other.  The union is the ink the reader actually sees, so that is what the
target law and terminal detectors operate on.  The original source glyph is
retained for the safe fallback in Section 7.

## 2. Measuring an edge

Sampling is performed on a supersampled raster at `ppem` pixels per em.  For
each sample, a normal chord is marched in both directions until the first
outside pixel.  The resulting interval gives the **ink width** \(w_e\); a
sample's chord midpoint is its medial-ball centre.  The edge width is the
median of positive chord widths.  Clearance is measured in the same normal
direction.  Grey is a **local-neighbourhood coverage**: at each boundary
sample we average the ink coverage over a disk of radius
`gray_radius_em`; an edge's grey value is the mean of those sample values.
Unlike a single boundary reading, a disk of radius 0.08 em can see several
nearby parallel strokes, so a stack of independently outlined bars is not
mistaken for an isolated thin bar.

Only widths below the target grow.  Ink is never removed: this is a monotone
emboldening operation.

## 3. Target-width law

Let \(T_v\) be the vertical target.  The horizontal and diagonal targets are
\(T_h = r_h T_v\) and \(T_d = r_d T_v\), with defaults
\(r_h = 0.95\) and \(r_d = 0.97\).  The orientation target is selected by the
edge tangent; shallow long rising strokes are treated as horizontal.

For an edge with measured width \(w_e\), target \(T_e\), and clear gap \(g_e\):

\[
o_e \leftarrow
\min\!\left(
\frac{1}{2}\max(0, T_e-w_e),\;
c_{\text{gain}} w_e,\;
c_{\max},\;
c_{\text{gap}} g_e
\right).
\]

Defaults are \(c_{\text{gain}} = 0.90\),
\(c_{\max} = 120\) reference units and \(c_{\text{gap}} = 0.32\).  The gap term
is the 40th percentile of the measured normal clearance, a conservative
choice that protects narrow spaces.  The second term bounds how much an edge
can grow relative to its own width, preventing hairline junctions from
exploding.

A per-glyph density factor compresses the target for glyphs with many long
horizontal edges:

\[
f_{\text{density}} =
\max\!\left(f_0,\; 1 - k_{\text{d}}\,
S(n;\, l, h)\right),
\qquad T_v \leftarrow f_{\text{density}} T_v,
\]

where \(n\) is the number of long horizontal edges, \(S\) is a smoothstep,
and the defaults are \(k_d=0.55\), \(l=35\), \(h=85\), \(f_0=0.45\).  Dense
characters such as 龘 therefore receive a smaller target than open characters,
which reduces filling of counters and keeps the perceived weight uniform.

The target law proper only increases edges; the median width of a flat
horizontal bar therefore moves toward \(T_h\), while its vertical target
remains \(T_v\).  This is the mechanism that compresses high-contrast Ming
into a lower-contrast SongHei result.

## 4. Grey control

A grey factor multiplies the offset.  For each edge, let \(G_e\) be the mean of
its local-neighbourhood coverages (Section 2); this replaces the former
per-edge 80th-percentile boundary reading.  A smoothstep with interval
\([l_g,h_g]\) maps \(G_e\) to a brake.  For vertical/diagonal edges:

\[
o_e \leftarrow o_e \,(1 - p_v S(G_e; l_g, h_g)),
\]

with \(p_v = 0.35\), \(l_g=0.48\), \(h_g=0.60\).  Horizontal edges use a
separate calibration \((p_h,l_h,h_h)=(0.45,0.27,0.39)\).  Shallow slanted
horizontals receive an extra multiplier `slanted_gray_scale=0.50`.  The
thresholds are lower than in the boundary-percentile version because a
neighbourhood-coverage value is numerically smaller; they are not the same
quantity.

The horizontal brake is applied in full only when the glyph contains a
parallel strict-horizontal neighbour within the neighbourhood range.  A lone
horizontal retains only `gray_h_isolated_scale` (default 0.0) of the brake.
This is a stack detector, not a character-name rule: an oblique 撇 above 生's
first 横 in 性 is not a parallel bar and no longer shadows that horizontal,
while stacked 言-bottom bars keep the full brake.  A horizontal pair must
overlap by at least a quarter of the shorter span and sit between 0.5 and 2.0
neighbourhood radii apart.

The radius is also an explicit parameter (`gray_radius_em=0.08`).  A largerradius makes the reading more regional and less edge-local; the default is
small enough to remain local but large enough to include the white gaps and
neighbouring strokes around a dense stack.

For thick structural stems, the grey brake is bypassed when
\(w_e > 1.3k\).  This matters at T-junctions where a thin horizontal band
crosses a heavy vertical: the corner samples read dark, but the stem itself
must still be allowed to reach the target.  Bypassing the brake restores the
thick-stem result while keeping the brake active on the nearby hairline.

The metric is a local ink-density proxy rather than a semantic stroke
classifier.  Its chief difference from the boundary-percentile version is that
separately outlined parallel bars can raise one another's neighbourhood
coverage even when every boundary sample on each bar reads a bright value.

## 5. Fine-terminal protection

Two independent passes preserve the fine ends that a Ming reader identifies
with 撇、捺、點、挑.  Both modify only offsets; neither changes the glyph
topology.

### 5.1 Acute terminal nodes

A node is an acute terminal if:

1. at least one incident edge is non-horizontal;
2. the direction dot away from the tip is at least `terminal_dot` (0 by
   default);
3. the node's local ink is below `terminal_ink_ratio * T_v`; and
4. if exactly one incident edge is horizontal, both incident edges must be
   longer than `terminal_short_edge_em`, the diagonal must have
   `terminal_cap_min_slant <= |t_y| <= 0.95`, and both local inks must be
   below the threshold.  This protects 袁/处-like 捺 tips without freezing the
   short vertical cap of an ordinary horizontal bar end.

The cluster has a second chance: sufficiently short non-horizontal detail
edges with low ink are frozen, and short caps adjacent to an acute node are
protected.  The cluster freezes the cap endpoint offsets and the two incident
tips; the stroke body still obeys the target law.

### 5.2 Flat terminal caps

Flat cuts are often missed by the acute detector: a flat cut
(like the end of a 捺 or 挑) can have one obtuse cap corner, so the away-tangent
dot test fails.  The flat-cap detector therefore keys on the **cap edge** itself.
It requires:

- a cap length at most `terminal_cap_em` (0.12 em);
- two continuation edges, each at least `terminal_cap_continuation_em`, with
  same general direction (`terminal_cap_dir_dot`);
- both continuations not flat (`|t_y| >= terminal_cap_min_slant`);
- local ink below `terminal_cap_ink_scale * terminal_ink_ratio * T_v`; and
- not a short flat cut of a slanted horizontal bar.  If both continuations
  classify as horizontal and the cap is no longer than 0.05 em but at least as
  long as the narrower continuation's source width, the detector treats it as
  the bar end (七/毛) rather than a 撇/捺/点/挑 tip.  Tapered fine tips and long
  flat 平捺 caps remain protected.

The cap edge may be horizontal or slanted, as long as the continuation test
passes.  For a horizontal cap, that test means the two sides are diagonal
rather than a U-shaped counter bottom.  The original acute pass missed the
second dot of 造 because both cap corners had negative away-tangent dots
(−0.05 and −0.19); the cap-edge detector sees the same feature regardless of
corner angle.

When a cap is accepted, both cap endpoints and both adjacent continuation
endpoints are frozen.  The two continuation bodies remain free to grow.

### 5.3 Horizontal bar consistency

Even when the source top and bottom bars of a 口/日/目/田-like enclosure are
similar, the target law and grey control can leave them at visibly different
final thicknesses.  After terminal protection, the engine groups strict
horizontal bars into vertical stacks connected through vertical side edges.
Nearly collinear vertical side segments separated by a tiny seam are first
stitched together: overlapping source contours can leave a geometric break
while the raster ink remains continuous (the 3.100 Bold/SemiBold 黑 upper
box right side is one example).
For stacks with at least `bar_consistency_min_bars` bars whose source widths
have a narrowest/widest ratio of at least `bar_consistency_source_ratio`, the
estimated final thickness of every bar in the stack is moved toward the stack
mean by adjusting both side offsets.  The estimated thickness is the source
gap plus the mean offset of the two side edges.  Smaller stacks and stacks with
too-different source bars are left alone.  This is a final-width pass, not a
claim that the source bars were equal.

## 6. Continuity and geometry

Crossing strokes split a straight stem into collinear pieces.  A continuity
pass identifies chains of collinear edges separated by a small gap (default
0.12 em) and low cross-position error (8-reference-unit tolerance, 6° angular
tolerance), and blends their offsets.  This avoids a bar looking thinner on one
side of a junction.

After the offsets are assigned, corners are reconstructed as line
intersections and smooth nodes are interpolated.  The resulting outline goes
through `pathops.simplify` with fixed winding and clockwise orientation.  A
final TrueType glyph is rebuilt from the cleaned path.

## 7. Counter safety

A path boolean operation can preserve a counter that then collapses when
coordinates are rounded to the integer `glyf` grid.  InkSlab therefore:

1. counts counters on the original glyph;
2. attempts the target law and rebuilds the rounded glyph;
3. if the rounded glyph has fewer counters than the source, scales all offsets
   by `retry_scale` (0.80) and retries, up to `max_retries` (8); and
4. if counters still disappear, returns the source glyph unchanged when
   `counter_fallback` is true.

The last fallback is counted separately in build statistics.  It is a safety net
for pathological, highly dense glyphs, not the normal path.  It deliberately
preserves a usable glyph instead of shipping an invalid counter.

## 8. Output and scope

The output inherits the source upem, hmtx advances and names unless a new
family/style is requested.  Hinting instructions are removed; the result is an
unhinted static master intended for design review and further engineering, not
a finished retail release.  Composite glyphs and CFF/CFF2 outlines are not
processed.  Variable fonts must first be instantiated to static masters.

The engine is deterministic given the source, parameters, and package version.
The only runtime performance control is the worker process count (`--jobs`).
Each worker runs NumPy/SciPy with one BLAS/OpenMP thread, so parallel builds
do not spend a gigabyte of committed memory per process on thread buffers.
If a worker process dies, the build halves the worker count, retries the
unfinished batches, and eventually falls back to serial execution instead of
waiting forever for the lost worker.
