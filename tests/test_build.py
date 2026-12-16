"""End-to-end build tests on a tiny synthetic TrueType font."""

from __future__ import annotations

from fontTools.ttLib import TTFont

from inkslab.analysis import audit_font
from inkslab.builder import build_master
from inkslab.config import AppConfig, TargetConfig
from inkslab.naming import Naming


def test_build_synthetic_1000_upem(synthetic_1000, tmp_path):
    out_path = tmp_path / "synthetic-ink.ttf"
    config = AppConfig()
    config.output = Naming(family="Synthetic Ming Ink", style="Medium",
                           weight=500, version="1.100")
    result = build_master(str(synthetic_1000), str(out_path), config,
                          jobs=1, progress=False)
    assert result.target_mode == "auto"
    assert result.calibration is not None
    assert result.stats.processed == 6
    assert result.stats.errors == 0
    assert result.stats.changed > 0
    assert result.stats.source_upem == 1000.0

    src = TTFont(str(synthetic_1000), lazy=True)
    out = TTFont(str(out_path), lazy=True)
    assert out["head"].unitsPerEm == 1000
    assert out["name"].getDebugName(1) == "Synthetic Ming Ink"
    assert out["name"].getDebugName(2) == "Medium"
    assert out["name"].getDebugName(6) == "SyntheticMingInk-Medium"
    assert out["OS/2"].usWeightClass == 500

    for gn in src.getGlyphOrder():
        src_adv = src["hmtx"][gn][0]
        out_adv = out["hmtx"][gn][0]
        assert src_adv == out_adv

    report = audit_font(str(synthetic_1000), str(out_path),
                        "一二三十口田", ppem=128)
    assert report["lost_counters"] == []
    assert report["advance_mismatch"] == []
    assert report["glyphs"] == 6


def test_build_explicit_target(synthetic_2048, tmp_path):
    out_path = tmp_path / "synthetic-fixed.ttf"
    config = AppConfig(target=TargetConfig(mode="fixed", value=150.0))
    config.output = Naming(family="Synthetic Ming Fixed", style="Regular",
                           weight=400)
    result = build_master(str(synthetic_2048), str(out_path), config,
                          jobs=1, progress=False)
    assert result.target_mode == "fixed"
    assert result.calibration is None
    assert result.target_v_reference == 150.0
    assert result.stats.errors == 0
