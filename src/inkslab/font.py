"""Font-level assembly for InkSlab.

Only outlines, naming and weight metadata are modified.  Advance widths,
cmap and layout tables are preserved.  Hinting is removed because the
original bytecode points at the old outlines.
"""

from __future__ import annotations

import os
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from dataclasses import asdict, dataclass, field, replace

from fontTools.ttLib import TTFont

from .naming import Naming, set_naming, strip_hinting, update_sidebearings
from .params import REFERENCE_UPEM, EngineParams
from .pipeline import bolden_glyph


def scale_params_to_upem(params: EngineParams, upem: float) -> EngineParams:
    """Rescale reference-design-unit fields to the source font's units.

    Lengths in *em* are already relative.  The four fields expressed in
    reference units (2048 units/em) are scaled linearly.  Raster size
    (``ppem``) stays independent of the source units.
    """
    if not upem or upem <= 0:
        raise ValueError("upem must be positive")
    if abs(float(upem) - REFERENCE_UPEM) < 1e-9:
        return replace(params, upem=float(upem))
    s = float(upem) / REFERENCE_UPEM
    return replace(
        params,
        upem=float(upem),
        target_v=params.target_v * s,
        k=params.k * s,
        max_offset=params.max_offset * s,
        continuity_pos_tol=params.continuity_pos_tol * s,
    )


def check_supported_font(font: TTFont) -> None:
    """Raise a clear error for unsupported font formats."""
    if "glyf" not in font:
        raise ValueError(
            "InkSlab only supports static TrueType fonts with a 'glyf' table. "
            "CFF/CFF2 OpenType fonts must be converted to TrueType outlines "
            "first.")
    if "fvar" in font or "gvar" in font:
        raise ValueError(
            "InkSlab requires a static TrueType instance; variable fonts must "
            "be instantiated first.")


@dataclass
class FontStats:
    total_glyphs: int = 0
    processed: int = 0
    changed: int = 0
    errors: int = 0
    empty: int = 0
    composites: int = 0
    mean_offset: float = 0.0
    max_offset: float = 0.0
    hole_changes: int = 0
    counter_fallbacks: int = 0
    seconds: float = 0.0
    error_samples: list = field(default_factory=list)
    source_upem: float = REFERENCE_UPEM
    worker_crashes: int = 0

    def as_dict(self) -> dict:
        return asdict(self)


_WORKER = {}


def _init_worker(path, params_dict):
    _WORKER["font"] = TTFont(path, lazy=True)
    _WORKER["params"] = EngineParams(**params_dict)


def _close_worker():
    font = _WORKER.pop("font", None)
    if font is not None:
        try:
            font.close()
        except Exception:
            pass
    _WORKER.clear()


def _process_batch(names):
    font = _WORKER["font"]
    glyf = font["glyf"]
    params = _WORKER["params"]
    out = []
    for name in names:
        try:
            glyph = glyf[name]
            res = bolden_glyph(name, glyph, None, params)
            out.append((name, res.glyph, res.error, res.max_offset,
                        res.mean_offset, res.holes_before, res.holes_after,
                        res.attempts, res.nodes, res.fallback, res.changed))
        except Exception as exc:  # pragma: no cover - defensive
            out.append((name, None, f"{type(exc).__name__}: {exc}",
                        0.0, 0.0, 0, 0, 0, 0, False, False))
    return out


_MAX_WORKER_RETRIES = 2


def _iter_batch_results(batches, src, params_dict, jobs, stats):
    """Yield results for every batch, surviving worker-process crashes.

    A native crash inside a worker (a buggy third-party DLL injected into
    ``python.exe``, or memory/pagefile exhaustion) kills the process.
    ``multiprocessing.Pool`` then blocks forever waiting for that batch, so a
    long build looks frozen at its last progress line.
    ``ProcessPoolExecutor`` reports the loss as ``BrokenProcessPool``:
    recreate the pool with fewer workers and retry the unfinished batches,
    and run a batch in this process after repeated failures, so the build
    either finishes or fails loudly instead of hanging.
    """
    if jobs <= 1:
        _init_worker(src, params_dict)
        try:
            for batch in batches:
                yield _process_batch(batch)
        finally:
            _close_worker()
        return

    worker_limit = jobs

    def warn(requeued):
        stats.worker_crashes += 1
        print(f"  warning: a worker process died (native crash or out of "
              f"memory/pagefile); reducing to {worker_limit} worker(s) and "
              f"retrying {requeued} unfinished batch(es).  The traceback "
              f"above or the Windows Application event log names the "
              f"failing module.", flush=True)

    attempts = [0] * len(batches)
    pending = deque(range(len(batches)))
    serial: list[int] = []
    in_flight = {}  # future -> batch index
    executor = None
    startup_failures = 0
    completed_any = False

    def retry_or_serial(idx):
        if attempts[idx] >= _MAX_WORKER_RETRIES:
            serial.append(idx)
        else:
            pending.append(idx)

    def reduce_workers():
        nonlocal worker_limit
        worker_limit = max(1, worker_limit // 2)

    try:
        while pending or in_flight or serial:
            if executor is None and pending:
                executor = ProcessPoolExecutor(
                    max_workers=worker_limit, initializer=_init_worker,
                    initargs=(src, params_dict))

            # Keep at most one batch per worker in flight, so a worker crash
            # requeues only a handful of batches.
            while (executor is not None and pending
                   and len(in_flight) < worker_limit):
                idx = pending.popleft()
                if attempts[idx] >= _MAX_WORKER_RETRIES:
                    serial.append(idx)
                    continue
                try:
                    future = executor.submit(_process_batch, batches[idx])
                except BrokenProcessPool:
                    startup = not in_flight
                    attempts[idx] += 1
                    retry_or_serial(idx)
                    requeued = 1 + len(in_flight)
                    for other, other_idx in in_flight.items():
                        other.cancel()
                        attempts[other_idx] += 1
                        retry_or_serial(other_idx)
                    in_flight.clear()
                    executor.shutdown(wait=False, cancel_futures=True)
                    executor = None
                    reduce_workers()
                    warn(requeued)
                    if startup:
                        startup_failures += 1
                        if startup_failures >= _MAX_WORKER_RETRIES:
                            serial.extend(pending)
                            pending.clear()
                    break
                in_flight[future] = idx
                startup_failures = 0

            if in_flight:
                done, _ = wait(tuple(in_flight), return_when=FIRST_COMPLETED)
                broken = 0
                for future in done:
                    idx = in_flight.pop(future)
                    try:
                        result = future.result()
                    except BrokenProcessPool:
                        attempts[idx] += 1
                        retry_or_serial(idx)
                        broken += 1
                    else:
                        completed_any = True
                        yield result
                if broken:
                    requeued = broken + len(in_flight)
                    for future, idx in list(in_flight.items()):
                        future.cancel()
                        attempts[idx] += 1
                        retry_or_serial(idx)
                    in_flight.clear()
                    executor.shutdown(wait=False, cancel_futures=True)
                    executor = None
                    reduce_workers()
                    warn(requeued)
                    if not completed_any:
                        startup_failures += 1
                        if startup_failures >= _MAX_WORKER_RETRIES:
                            serial.extend(pending)
                            pending.clear()
                continue

            if serial:
                if executor is not None:
                    executor.shutdown(wait=False, cancel_futures=True)
                    executor = None
                _init_worker(src, params_dict)
                try:
                    while serial:
                        yield _process_batch(batches[serial.pop(0)])
                finally:
                    _close_worker()
    finally:
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
        if _WORKER:
            _close_worker()


def build_font(src: str, dst: str, params: EngineParams, *, jobs: int = 1,
               names: list[str] | None = None, limit: int | None = None,
               progress: bool = True, naming: Naming | None = None) -> FontStats:
    """Build one master.

    ``params`` must contain a concrete target width in reference units
    (2048 units/em).  Use :func:`inkslab.builder.build_master` to resolve an
    automatic or fixed target from a font before calling this lower-level
    function.
    """
    params.validate()
    if params.target_v is None:
        raise ValueError("target_v must be resolved before build_font()")
    t0 = time.perf_counter()
    font = TTFont(src, lazy=True)
    check_supported_font(font)
    glyf = font["glyf"]
    source_upem = float(font["head"].unitsPerEm)
    scaled = scale_params_to_upem(params, source_upem)
    scaled.upem = source_upem

    order = list(font.getGlyphOrder())
    todo = []
    empty = 0
    composites = 0
    for n in order:
        g = glyf[n]
        if g.numberOfContours == 0:
            empty += 1
            continue
        if g.numberOfContours < 0:
            composites += 1
            continue
        todo.append(n)
    if names is not None:
        wanted = set(names)
        todo = [n for n in todo if n in wanted]
    if limit is not None:
        todo = todo[:limit]

    stats = FontStats(total_glyphs=len(order), empty=empty,
                      composites=composites, source_upem=source_upem)
    offsets = []
    max_off = 0.0
    errors = []
    hole_changes = 0
    counter_fallbacks = 0

    chunk = 400
    batches = [todo[i:i + chunk] for i in range(0, len(todo), chunk)]

    results_iter = _iter_batch_results(batches, src, asdict(scaled), jobs,
                                       stats)

    done = 0
    t_start = time.perf_counter()
    for batch_res in results_iter:
        for (name, glyph, err, maxo, meano, hb, ha, _attempts, _nodes,
             fallback, changed) in batch_res:
            done += 1
            if err:
                errors.append((name, err))
                continue
            if glyph is None:
                continue
            if fallback:
                counter_fallbacks += 1
            glyf[name] = glyph
            if changed:
                stats.changed += 1
            offsets.append(meano)
            max_off = max(max_off, maxo)
            if hb != ha:
                hole_changes += 1
        if progress:
            elapsed = time.perf_counter() - t_start
            rate = done / max(elapsed, 1e-6)
            eta = (len(todo) - done) / max(rate, 1e-6)
            print(f"  {done}/{len(todo)} glyphs  {rate:.1f}/s  "
                  f"elapsed {elapsed / 60:.1f} min  eta {eta / 60:.1f} min",
                  flush=True)

    stats.processed = done
    stats.errors = len(errors)
    stats.error_samples = errors[:20]
    stats.mean_offset = float(sum(offsets) / len(offsets)) if offsets else 0.0
    stats.max_offset = max_off
    stats.hole_changes = hole_changes
    stats.counter_fallbacks = counter_fallbacks

    if naming is not None:
        set_naming(font, naming)
    strip_hinting(font)
    update_sidebearings(font, [n for n in todo if n in glyf])
    try:
        font["maxp"].recalc(font)
    except Exception:
        pass

    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    font.save(dst)
    try:
        font.close()
    except Exception:
        pass
    stats.seconds = time.perf_counter() - t0
    return stats
