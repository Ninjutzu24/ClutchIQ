"""Which implementation of review / playerreview / chat the app uses.

CLUTCHIQ_ENGINE=v2 (default) uses clutchiq/v2/; CLUTCHIQ_ENGINE=v1 uses the original modules.
Both return the same API responses. Modules are imported lazily on first use, so
`from .engine import review` works from anywhere without import cycles.
"""
from __future__ import annotations

import importlib
import os

VERSION = "v1" if os.environ.get("CLUTCHIQ_ENGINE", "v2").strip().lower() == "v1" else "v2"
_MODULES = ("review", "playerreview", "chat")


def __getattr__(name):
    if name not in _MODULES:
        raise AttributeError(name)
    module = importlib.import_module(f".{name}" if VERSION == "v1" else f".v2.{name}", __package__)
    globals()[name] = module
    return module
