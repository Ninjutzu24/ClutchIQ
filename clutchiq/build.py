"""Build the local ClutchIQ cache from the GRID data clone.

    python -m clutchiq.build              # all VALORANT series (uses all CPU cores)
    python -m clutchiq.build --limit 120  # quick start: most recent 120 series

Writes parsed rounds to .cache/val/<series>.json and trains the win-probability
model into .cache/model.pkl. The cache is derived from licensed data and is
git-ignored: never commit it.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import data, parse_val


def _work(row):
    out = data.CACHE_DIR / "val" / f"{row['series_id']}.json"
    if out.exists():
        try:
            with open(out, encoding="utf-8") as f:
                if json.loads(f.read(40).split(',"series_id"')[0] + "}").get("v") == parse_val.CACHE_VERSION:
                    return row["series_id"], "cached"
        except Exception:
            pass
    try:
        s = parse_val.parse_series(row)
    except Exception as exc:  # keep going on a bad feed
        return row["series_id"], f"error: {exc!r}"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, separators=(",", ":")), encoding="utf-8")
    tmp.replace(out)
    return row["series_id"], f"{len(s['games'])} maps"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="only the N most recent series")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--skip-model", action="store_true")
    args = ap.parse_args(argv)

    data.check_data_dir()
    (data.CACHE_DIR / "val").mkdir(parents=True, exist_ok=True)
    rows = sorted(data.val_series_index(), key=lambda r: r["scheduled_start"], reverse=True)
    if args.limit:
        # always include every Cloud9 series so the demo team is complete
        c9 = [r for r in rows if "Cloud9" in r["teams"]]
        rows = list({r["series_id"]: r for r in rows[: args.limit] + c9}.values())
    t = time.time()
    done = 0
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(_work, r) for r in rows]
        for f in as_completed(futs):
            sid, msg = f.result()
            done += 1
            if done % 25 == 0 or msg.startswith("error"):
                print(f"[{done}/{len(rows)}] {sid}: {msg}  ({time.time() - t:.0f}s)", flush=True)
    print(f"Parsed {len(rows)} series in {time.time() - t:.0f}s")
    from . import mapimg

    mapimg.build_all()
    if not args.skip_model:
        from . import winprob

        winprob.train_and_save()


if __name__ == "__main__":
    main()
