"""Draw each map's floor plan from where players have actually stood.

No game art is used: millions of player and ability-cast positions from the
GRID feeds are binned on a grid. Cells that players visit are floor, the rest is
wall or void. The result is a clean, readable silhouette of the map, drawn in the
same coordinate system as every kill and plant.
"""
from __future__ import annotations

import glob
import json

import numpy as np

from . import data
from .parse_val import GRID

SIZE = 1024


def _blur(a, r):
    """Separable box blur (3 passes ≈ gaussian), numpy only."""
    for _ in range(3):
        k = 2 * r + 1
        p = np.pad(a, ((r, r), (0, 0)), mode="edge")
        c = np.cumsum(p, axis=0)
        a = (c[k - 1:] - np.vstack([np.zeros((1, a.shape[1])), c[:-k]])) / k
        p = np.pad(a, ((0, 0), (r, r)), mode="edge")
        c = np.cumsum(p, axis=1)
        a = (c[:, k - 1:] - np.hstack([np.zeros((a.shape[0], 1)), c[:, :-k]])) / k
    return a


def render(g, thr_pct=8, r=2):
    """Density grid -> RGBA floor plan (walkable = visited by players)."""
    from PIL import Image

    nz = g[g > 0]
    thr = max(2, np.percentile(nz, thr_pct))
    f = SIZE // GRID
    lg = _blur(np.log1p(g), 1)                       # fill single-cell holes
    mask = (lg >= np.log1p(thr) * 0.75).astype(float)
    floor = np.clip((_blur(np.kron(mask, np.ones((f, f))), r) - 0.35) / 0.3, 0, 1)
    heat = _blur(np.kron(np.clip(lg / np.percentile(lg[lg > 0], 98), 0, 1), np.ones((f, f))), 3)
    edge = np.clip(floor - _blur(floor, 2), 0, 1) * 5
    col = np.array([28, 40, 56])[None, None, :] * (1 - heat[..., None]) + np.array([48, 68, 92])[None, None, :] * heat[..., None]
    col = col + np.clip(edge, 0, 1)[..., None] * np.array([80, 110, 140])
    img = np.zeros((SIZE, SIZE, 4))
    img[..., :3] = col
    img[..., 3] = floor * 255
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGBA")


def mask(g, thr_pct=8):
    """128x128 walkable mask used by the replay to move players along corridors, not through walls."""
    from PIL import Image

    nz = g[g > 0]
    thr = max(2, np.percentile(nz, thr_pct))
    lg = _blur(np.log1p(g), 1)
    m = (lg >= np.log1p(thr) * 0.6).astype(np.uint8)
    small = m.reshape(GRID // 2, 2, GRID // 2, 2).max(axis=(1, 3))
    return Image.fromarray(small * 255, "L")


def build_all():
    from PIL import Image

    totals: dict[str, np.ndarray] = {}
    for p in glob.glob(str(data.CACHE_DIR / "val" / "*.json")):
        with open(p, encoding="utf-8") as f:
            s = json.load(f)
        for m, d in (s.get("density") or {}).items():
            arr = totals.setdefault(m, np.zeros(GRID * GRID, dtype=np.float64))
            for k, v in d.items():
                arr[int(k)] += v
    out_dir = data.CACHE_DIR / "maps"
    out_dir.mkdir(parents=True, exist_ok=True)
    for m, arr in totals.items():
        g = arr.reshape(GRID, GRID)
        if g.sum() < 2000:
            continue
        render(g).save(out_dir / f"{m}.png")
        mask(g).save(out_dir / f"{m}_mask.png")
    print(f"Map floor plans: {sorted(totals)} -> {out_dir}")


if __name__ == "__main__":
    build_all()
