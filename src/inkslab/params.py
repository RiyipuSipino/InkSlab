"""Validated parameter object for the InkSlab target-width emboldener.

The engine uses the same measurement and geometry as the original SongHei
prototype.  Parameters whose names end in ``_em`` are fractions of the em.
The four remaining length fields (``target_v``, ``k``, ``max_offset`` and
``continuity_pos_tol``) are expressed in a **reference design space of 2048
units per em** and are rescaled automatically to the input font's
``unitsPerEm`` in :func:`inkslab.font.scale_params_to_upem`.

This convention keeps the original, validated defaults meaningful for both
1000-upem and 2048-upem fonts without changing the target law.
"""

from __future__ import annotations

from dataclasses import dataclass

REFERENCE_UPEM = 2048.0


@dataclass
class EngineParams:
    """Parameters consumed by the contour growth pipeline.

    The target-width law is::

        e = min( max(0, T - w) / 2,
                 width_gain_cap * w,
                 clearance_ratio * outlier-resistant clearance,
                 max_offset )
        e *= gray_factor

    where ``T`` is chosen per edge direction from ``target_v`` and the two
    ratios.  Only strokes with local width ``w < T`` grow.
    """

    # -- target-width law -------------------------------------------------
    #: Vertical target in reference design units (2048 upem).  The family
    #: builder normally replaces this with the source font's own vertical
    #: median (see :mod:`inkslab.calibrate`).
    target_v: float = 142.0
    #: Horizontal and diagonal targets as fractions of ``target_v``.
    target_h_ratio: float = 0.95
    target_d_ratio: float = 0.97
    #: Each edge may grow by at most this fraction of its own median width.
    width_gain_cap: float = 0.90
    #: Hard per-side cap in reference design units.
    max_offset: float = 120.0

    # -- counter and density guards --------------------------------------
    #: Use this percentile of the clearance samples along an edge.
    clearance_q: float = 40.0
    #: Grow by at most this share of the measured counter gap.
    clearance_ratio: float = 0.32
    #: Optical size compensation: target scaling for dense glyphs.
    density_k: float = 0.55
    density_lo: float = 35.0
    density_hi: float = 85.0
    density_floor: float = 0.45
    density_min_len_em: float = 0.05
    #: Optional first-order ink-area ratio cap.  Values <= 1 disable it.
    area_cap: float = 1.0

    # -- grey control -----------------------------------------------------
    #: Radius of the local-neighborhood coverage used as the grey metric.
    #: The value at a boundary sample is the disk average of ink coverage;
    #: an edge's value is the mean of those samples.
    gray_radius_em: float = 0.08
    gray_protect: float = 0.35
    gray_lo: float = 0.48
    gray_hi: float = 0.60
    #: Ink above this multiple of ``k`` bypasses the grey brake.
    gray_max_ink: float = 1.3
    gray_h_protect: float = 0.45
    gray_h_lo: float = 0.27
    gray_h_hi: float = 0.39
    gray_h_max_ink: float = 1.3
    #: Fraction of the horizontal local-coverage brake retained when no
    #: parallel horizontal neighbour is present.  The full brake is for
    #: stacked bars; this avoids an oblique neighbour (e.g. the 撇 above 生's
    #: first 横) thinning a legitimate horizontal.
    gray_h_isolated_scale: float = 0.0
    #: Reference ink threshold in reference design units (2048 upem).
    k: float = 65.0
    #: Slanted-horizontal grey brake scale.
    slanted_gray_scale: float = 0.50

    # -- slanted horizontals ---------------------------------------------
    slanted_horizontal_t_y: float = 0.50
    slanted_horizontal_min_em: float = 0.08

    # -- fine terminal protection ----------------------------------------
    #: Acute-node cluster strength in [0, 1].
    terminal_protect: float = 1.0
    terminal_ink_ratio: float = 0.55
    terminal_dot: float = 0.0
    terminal_short_em: float = 0.06
    terminal_short_edge_em: float = 0.12
    #: Independent flat-cap cluster.
    terminal_cap_protect: bool = True
    terminal_cap_em: float = 0.12
    terminal_cap_continuation_em: float = 0.15
    terminal_cap_dir_dot: float = 0.30
    terminal_cap_ink_scale: float = 0.85
    #: Both cap continuations must have |t_y| at least this value.
    terminal_cap_min_slant: float = 0.10
    #: A horizontal cap needs diagonal continuations at least this steep.
    terminal_cap_diag_min: float = 0.25

    # -- horizontal bar consistency --------------------------------------
    #: Equalize final thickness within vertical stacks of horizontal bars.
    bar_consistency_protect: bool = True
    #: Minimum number of connected horizontal bars in a stack.
    bar_consistency_min_bars: int = 4
    #: Minimum source width ratio (narrowest/widest) for a stack to qualify.
    bar_consistency_source_ratio: float = 0.80

    # -- continuity along interrupted stems ------------------------------
    continuity: float = 0.65
    continuity_gap_em: float = 0.12
    #: Position tolerance in reference design units.
    continuity_pos_tol: float = 8.0
    continuity_angle_deg: float = 6.0

    # -- measurement and outline safety ----------------------------------
    #: Maximum raster size used by the medial-ball probes.
    ppem: int = 384
    ss: int = 1
    #: If an existing counter would close, retry with a smaller offset.
    max_retries: int = 8
    retry_scale: float = 0.80
    #: If counters still disappear after all retries, keep the original
    #: glyph instead of emitting an invalid master.  Disable to allow
    #: partial results for diagnostic experiments.
    counter_fallback: bool = True
    #: Safety cap from geometry.offset_contours, in em.
    max_offset_em: float = 0.10
    #: Runtime value; overwritten by the builder from the input font.
    upem: float = REFERENCE_UPEM

    def validate(self) -> None:
        """Raise ``ValueError`` for obviously invalid values."""
        if self.target_v <= 0:
            raise ValueError("target_v must be > 0")
        if not (0 < self.target_h_ratio <= 1.5):
            raise ValueError("target_h_ratio must be in (0, 1.5]")
        if not (0 < self.target_d_ratio <= 1.5):
            raise ValueError("target_d_ratio must be in (0, 1.5]")
        if self.width_gain_cap < 0:
            raise ValueError("width_gain_cap must be >= 0")
        if not (0 < self.gray_radius_em <= 0.25):
            raise ValueError("gray_radius_em must be in (0, 0.25]")
        if not (0 <= self.gray_h_isolated_scale <= 1):
            raise ValueError("gray_h_isolated_scale must be in [0, 1]")
        if not (0 < self.bar_consistency_source_ratio <= 1):
            raise ValueError("bar_consistency_source_ratio must be in (0, 1]")
        if self.bar_consistency_min_bars < 2:
            raise ValueError("bar_consistency_min_bars must be >= 2")
        if not (0 <= self.clearance_q <= 100):
            raise ValueError("clearance_q must be in [0, 100]")
        if self.density_hi <= self.density_lo:
            raise ValueError("density_hi must be greater than density_lo")
        if self.density_floor <= 0 or self.density_floor > 1:
            raise ValueError("density_floor must be in (0, 1]")
        if self.max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        if not (0 < self.retry_scale <= 1):
            raise ValueError("retry_scale must be in (0, 1]")
