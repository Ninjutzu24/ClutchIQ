import os

import uvicorn

from . import data

if __name__ == "__main__":
    data.check_data_dir()
    if not (data.CACHE_DIR / "model.pkl").exists():
        raise SystemExit("First build the cache:  python -m clutchiq.build   (or --limit 150 for a quick start)")
    port = int(os.environ.get("PORT", "8000"))
    print(f"ClutchIQ running on http://localhost:{port}")
    uvicorn.run("clutchiq.api:app", host="127.0.0.1", port=port)
