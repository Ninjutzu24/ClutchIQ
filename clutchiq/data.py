"""Data access for the GRID hackathon data repository.

The licensed data is never copied into this project. We read it from a local
clone (STL_DATA_DIR) and write derived caches to an ignored folder (CACHE_DIR).
"""
from __future__ import annotations

import csv
import json
import os
import pathlib
from functools import lru_cache

try:  # Python 3.14+
    from compression import zstd as _zstd  # type: ignore

    def _open_zst(path):
        return _zstd.open(path, "rt", encoding="utf-8")
except ImportError:  # Python <= 3.13
    import zstandard as _zstd  # type: ignore

    def _open_zst(path):
        return _zstd.open(path, "rt", encoding="utf-8")

try:
    import orjson as _json

    def loads(s):
        return _json.loads(s)
except ImportError:  # pragma: no cover
    loads = json.loads

ROOT = pathlib.Path(__file__).resolve().parent
PROJECT = ROOT.parent
DATA_DIR = pathlib.Path(
    os.environ.get("STL_DATA_DIR", PROJECT.parent / "stl-hackathon-2026-grid-starter")
).resolve()
CACHE_DIR = pathlib.Path(os.environ.get("CLUTCHIQ_CACHE", PROJECT / ".cache")).resolve()


def read_jsonl_zst(path):
    with _open_zst(path) as f:
        for line in f:
            yield line


def check_data_dir() -> None:
    if not (DATA_DIR / "val" / "series.csv").exists():
        raise SystemExit(
            f"GRID data not found at {DATA_DIR}.\n"
            "Clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter next to this "
            "project, or set STL_DATA_DIR to its path."
        )


@lru_cache(maxsize=1)
def val_series_index() -> list[dict]:
    with open(DATA_DIR / "val" / "series.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=1)
def val_games_meta() -> list[dict]:
    with open(DATA_DIR / "meta" / "games.csv", newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["title"] == "val"]


@lru_cache(maxsize=1)
def val_teams() -> dict[str, dict]:
    with open(DATA_DIR / "meta" / "teams.csv", newline="", encoding="utf-8") as f:
        return {r["team_id"]: r for r in csv.DictReader(f) if r["title"] == "val"}


@lru_cache(maxsize=1)
def callouts() -> dict:
    with open(ROOT / "assets" / "callouts.json", encoding="utf-8") as f:
        return json.load(f)
