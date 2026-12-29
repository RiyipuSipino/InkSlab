"""InkSlab: target-width emboldening for static TrueType Ming typefaces."""

import os as _os

# NumPy/SciPy ship multi-threaded BLAS/OpenMP runtimes that reserve a large
# per-thread work buffer at import (about 0.5 GB committed with 16 threads,
# ~1 GB once SciPy is loaded).  Each InkSlab worker only runs tiny vectorised
# probes, so a BLAS thread pool per process just wastes memory: with
# ``--jobs 16`` the workers can exhaust the Windows commit limit and fail to
# import SciPy ("paging file is too small").  Keep one BLAS thread per
# process unless the user configured otherwise.
for _name in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "BLIS_NUM_THREADS",
):
    _os.environ.setdefault(_name, "1")
del _os, _name

from .builder import BuildResult, build_master, resolve_params  # noqa: E402
from .config import AppConfig, TargetConfig, load_config  # noqa: E402
from .naming import Naming  # noqa: E402
from .params import REFERENCE_UPEM, EngineParams  # noqa: E402

__all__ = [
    "AppConfig",
    "BuildResult",
    "EngineParams",
    "Naming",
    "REFERENCE_UPEM",
    "TargetConfig",
    "build_master",
    "load_config",
    "resolve_params",
]

__version__ = "0.2.0"
