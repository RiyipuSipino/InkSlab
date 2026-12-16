"""InkSlab: target-width emboldening for static TrueType Ming typefaces."""

from .builder import BuildResult, build_master, resolve_params
from .config import AppConfig, TargetConfig, load_config
from .naming import Naming
from .params import REFERENCE_UPEM, EngineParams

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
