"""JSON configuration interface for InkSlab.

The file has three sections::

    {
      "target": {"mode": "auto", "scale": 1.0, "value": null,
                 "h_ratio": 0.95, "d_ratio": 0.97},
      "params": { ... EngineParams fields except the target block ... },
      "output": {"family": null, "style": null, "weight": null,
                 "version": null}
    }

``target.value`` is in reference design units (2048 upem) and is only used
when ``mode`` is ``"fixed"``.  ``scale`` multiplies the calibration result when
``mode`` is ``"auto"``.  All font-unit fields in ``params`` use the same
reference design space and are rescaled to the input font automatically.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields, replace

from .naming import Naming
from .params import EngineParams

TARGET_FIELDS = {"mode", "scale", "value", "h_ratio", "d_ratio",
                 "sample_chars"}
OUTPUT_FIELDS = {"family", "style", "weight", "version"}


@dataclass
class TargetConfig:
    mode: str = "auto"
    scale: float = 1.0
    value: float | None = None
    h_ratio: float = 0.95
    d_ratio: float = 0.97
    sample_chars: str | None = None

    def validate(self) -> None:
        if self.mode not in ("auto", "fixed"):
            raise ValueError('target.mode must be "auto" or "fixed"')
        if self.mode == "fixed":
            if self.value is None or self.value <= 0:
                raise ValueError("target.value must be > 0 in fixed mode")
        if self.mode == "auto" and self.scale <= 0:
            raise ValueError("target.scale must be > 0")
        if self.h_ratio <= 0 or self.d_ratio <= 0:
            raise ValueError("target ratios must be > 0")


@dataclass
class AppConfig:
    target: TargetConfig = None  # type: ignore[assignment]
    params: EngineParams = None  # type: ignore[assignment]
    output: Naming = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.target is None:
            self.target = TargetConfig()
        if self.params is None:
            self.params = EngineParams()
        if self.output is None:
            self.output = Naming()

    def validate(self) -> None:
        self.target.validate()
        self.params.validate()

    @property
    def engine_params(self) -> EngineParams:
        """Return the full engine parameter set with target values applied."""
        value = self.target.value
        if value is None:
            # A documented default used only by direct API callers; auto
            # builds overwrite it during calibration.
            value = self.params.target_v
        return replace(
            self.params,
            target_v=float(value),
            target_h_ratio=self.target.h_ratio,
            target_d_ratio=self.target.d_ratio,
        )

    def to_dict(self) -> dict:
        """Serialisable form, suitable for writing a template."""
        params = asdict(self.params)
        for key in ("target_v", "target_h_ratio", "target_d_ratio", "upem"):
            params.pop(key, None)
        return {
            "target": asdict(self.target),
            "params": params,
            "output": asdict(self.output),
        }


def load_config(path: str | None = None) -> AppConfig:
    """Read and validate an InkSlab JSON config (or return defaults)."""
    if path is None:
        return AppConfig()
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("config root must be a JSON object")
    unknown_root = set(data) - {"target", "params", "output"}
    if unknown_root:
        raise ValueError(f"unknown config sections: {sorted(unknown_root)}")

    target_data = data.get("target", {})
    unknown_target = set(target_data) - TARGET_FIELDS
    if unknown_target:
        raise ValueError(f"unknown target fields: {sorted(unknown_target)}")
    target = TargetConfig(**target_data)

    params_data = data.get("params", {})
    allowed_params = {f.name for f in fields(EngineParams)} - {
        "target_v", "target_h_ratio", "target_d_ratio", "upem"}
    unknown_params = set(params_data) - allowed_params
    if unknown_params:
        raise ValueError(f"unknown engine parameters: {sorted(unknown_params)}")
    params = EngineParams(**params_data)

    output_data = data.get("output", {})
    unknown_output = set(output_data) - OUTPUT_FIELDS
    if unknown_output:
        raise ValueError(f"unknown output fields: {sorted(unknown_output)}")
    output = Naming(**output_data)

    config = AppConfig(target=target, params=params, output=output)
    config.validate()
    return config


def write_default_config(path: str) -> None:
    """Write a complete default JSON config."""
    config = AppConfig()
    data = config.to_dict()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def coerce_value(value: str):
    """Parse a CLI ``--set key=value`` value without guessing silently."""
    low = value.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        return value
