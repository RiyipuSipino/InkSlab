"""High-level build orchestration: resolve target, call the font assembler."""

from __future__ import annotations

from dataclasses import dataclass, replace

from .calibrate import Calibration, calibrate_font
from .config import AppConfig
from .font import FontStats, build_font
from .params import EngineParams


@dataclass
class BuildResult:
    source: str
    output: str
    target_v_reference: float
    target_mode: str
    calibration: Calibration | None
    stats: FontStats

    def as_dict(self) -> dict:
        data = {
            "source": self.source,
            "output": self.output,
            "target_v_reference": round(self.target_v_reference, 3),
            "target_mode": self.target_mode,
            "stats": self.stats.as_dict(),
        }
        if self.calibration is not None:
            data["calibration"] = self.calibration.as_dict()
        return data


def resolve_params(config: AppConfig, source: str) -> tuple[EngineParams, Calibration | None]:
    """Return concrete parameters plus optional calibration details."""
    config.validate()
    params = config.engine_params
    target = config.target
    if target.mode == "fixed":
        assert target.value is not None
        return params, None
    cal = calibrate_font(
        source,
        chars=target.sample_chars,
        ppem=params.ppem,
        target_scale=target.scale,
    )
    return replace(params, target_v=cal.target_v_reference), cal


def build_master(source: str, output: str, config: AppConfig, *,
                 jobs: int = 1, names: list[str] | None = None,
                 limit: int | None = None, progress: bool = True) -> BuildResult:
    """Build one InkSlab master from a source font and an :class:`AppConfig`."""
    params, calibration = resolve_params(config, source)
    stats = build_font(
        source,
        output,
        params,
        jobs=jobs,
        names=names,
        limit=limit,
        progress=progress,
        naming=config.output,
    )
    return BuildResult(
        source=source,
        output=output,
        target_v_reference=params.target_v,
        target_mode=config.target.mode,
        calibration=calibration,
        stats=stats,
    )
