"""End-to-end build tests on a tiny synthetic TrueType font."""

from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import Future
from dataclasses import asdict

from fontTools.ttLib import TTFont

from inkslab import font as font_module
from inkslab.analysis import audit_font
from inkslab.builder import build_master
from inkslab.config import AppConfig, TargetConfig
from inkslab.font import FontStats, _iter_batch_results, scale_params_to_upem
from inkslab.naming import Naming
from inkslab.params import EngineParams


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


class _FakeExecutor:
    """ProcessPoolExecutor stand-in whose first pool dies mid-batch."""

    created = 0
    crash_all = False
    worker_history: list = []

    def __init__(self, *, max_workers=None, initializer=None, initargs=None):
        type(self).created += 1
        type(self).worker_history.append(max_workers)
        self.generation = type(self).created
        self.broken = (type(self).crash_all
                       or self.generation == 1)

    def submit(self, fn, batch):
        future = Future()
        if self.broken:
            future.set_exception(font_module.BrokenProcessPool("worker died"))
        else:
            future.set_result([
                (name, None, None, 0.0, 0.0, 0, 0, 0, 0, False, False)
                for name in batch])
        return future

    def shutdown(self, wait=True, cancel_futures=False):
        pass


def test_parallel_retries_after_worker_crash(monkeypatch):
    """A dead worker must be retried instead of hanging the build."""
    batches = [["a", "b"], ["c"], ["d", "e"]]
    monkeypatch.setattr(font_module, "ProcessPoolExecutor", _FakeExecutor)
    monkeypatch.setattr(_FakeExecutor, "created", 0)
    monkeypatch.setattr(_FakeExecutor, "worker_history", [])
    stats = FontStats()
    results = list(_iter_batch_results(batches, "unused", {}, jobs=2,
                                       stats=stats))

    names = [row[0] for batch in results for row in batch]
    assert sorted(names) == ["a", "b", "c", "d", "e"]
    assert len(results) == len(batches)
    assert stats.worker_crashes >= 1
    assert _FakeExecutor.created >= 2
    # After a worker died the pool is rebuilt with fewer workers.
    assert _FakeExecutor.worker_history[0] == 2
    assert max(_FakeExecutor.worker_history[1:]) < 2


def test_repeated_worker_crash_falls_back_in_process(monkeypatch,
                                                      synthetic_1000):
    """A batch that keeps killing workers is finished in this process."""
    batches = [["uni4E00"], ["uni4E8C"]]
    params = scale_params_to_upem(EngineParams(target_v=150.0), 1000)
    monkeypatch.setattr(font_module, "ProcessPoolExecutor", _FakeExecutor)
    monkeypatch.setattr(_FakeExecutor, "created", 0)
    monkeypatch.setattr(_FakeExecutor, "worker_history", [])
    monkeypatch.setattr(_FakeExecutor, "crash_all", True)
    stats = FontStats()
    results = list(_iter_batch_results(batches, str(synthetic_1000),
                                       asdict(params), jobs=2, stats=stats))

    names = [row[0] for batch in results for row in batch]
    assert sorted(names) == ["uni4E00", "uni4E8C"]
    assert stats.worker_crashes >= 2


def test_build_synthetic_parallel_workers(synthetic_1000, tmp_path):
    out_path = tmp_path / "synthetic-parallel.ttf"
    result = build_master(str(synthetic_1000), str(out_path), AppConfig(),
                          jobs=2, progress=False)
    assert result.stats.processed == 6
    assert result.stats.errors == 0
    assert result.stats.worker_crashes == 0


def test_import_limits_blas_threads():
    """Workers must not commit an OpenBLAS thread pool each."""
    env = {k: v for k, v in os.environ.items()
           if not k.endswith("_NUM_THREADS")}
    code = ("import os, inkslab; "
            "print(os.environ['OPENBLAS_NUM_THREADS'], "
            "os.environ['OMP_NUM_THREADS'])")
    out = subprocess.run([sys.executable, "-c", code], env=env,
                         capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["1", "1"]
