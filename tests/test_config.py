"""Configuration and target-resolution tests."""

from __future__ import annotations

import json

import pytest

from inkslab.builder import resolve_params
from inkslab.config import AppConfig, TargetConfig, load_config, write_default_config
from inkslab.font import scale_params_to_upem
from inkslab.params import REFERENCE_UPEM, EngineParams


def test_scale_to_upem_is_linear():
    params = EngineParams(target_v=142.0, k=65.0, max_offset=120.0,
                          continuity_pos_tol=8.0)
    scaled = scale_params_to_upem(params, 1000.0)
    s = 1000.0 / REFERENCE_UPEM
    assert scaled.target_v == pytest.approx(142.0 * s)
    assert scaled.k == pytest.approx(65.0 * s)
    assert scaled.max_offset == pytest.approx(120.0 * s)
    assert scaled.continuity_pos_tol == pytest.approx(8.0 * s)
    assert scaled.upem == 1000.0
    # em-relative thresholds are not changed by upem scaling.
    assert scaled.gray_h_lo == params.gray_h_lo
    assert scaled.terminal_cap_min_slant == params.terminal_cap_min_slant


def test_default_config_roundtrip(tmp_path):
    path = tmp_path / "inkslab.json"
    write_default_config(str(path))
    config = load_config(str(path))
    assert config.target.mode == "auto"
    assert config.target.scale == 1.0
    assert config.params.target_v == 142.0
    assert "target_v" not in config.to_dict()["params"]
    assert "upem" not in config.to_dict()["params"]


def test_unknown_config_keys_are_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"params": {"no_such_parameter": 1}}),
                    encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(str(path))


def test_target_config_validation():
    with pytest.raises(ValueError):
        TargetConfig(mode="fixed", value=None).validate()
    with pytest.raises(ValueError):
        TargetConfig(mode="auto", scale=0).validate()
    TargetConfig(mode="auto", scale=1.2).validate()


def test_auto_target_uses_source_median(synthetic_1000):
    config = AppConfig()
    params, calibration = resolve_params(config, str(synthetic_1000))
    assert calibration is not None
    assert params.target_v == pytest.approx(calibration.target_v_reference)
    assert params.target_v > 0
    # 1000-upem target is normalised into the 2048 reference space.
    native = calibration.target_v_reference * calibration.source_upem / REFERENCE_UPEM
    assert native == pytest.approx(calibration.vertical_median)


def test_fixed_target_overrides_calibration():
    config = AppConfig(target=TargetConfig(mode="fixed", value=180.0))
    assert config.engine_params.target_v == 180.0
