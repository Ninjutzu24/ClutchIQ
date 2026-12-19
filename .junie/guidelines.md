# Junie guidelines for ClutchIQ

- Python 3.11+, FastAPI backend in `clutchiq/`, vanilla JS front-end in `web/` (no build step).
- GRID data is licensed. NEVER copy, commit or print large parts of it. Read it from `STL_DATA_DIR`
  (default `../stl-hackathon-2026-grid-starter`). Derived files go in `.cache/` (git-ignored).
- Stream `.jsonl.zst` with `clutchiq.data.read_jsonl_zst`; never decompress to disk.
- After changing `parse_val.py`, delete `.cache/val` and rerun `python -m clutchiq.build`.
- Every engine change needs a test in `tests/test_engine.py`; run the tests before finishing.
- Run tests with the project venv: `.venv\Scripts\python.exe -m pytest -q` (bare `pytest`/`python` are not on PATH).
- Grades: thresholds live in `review.py` (`GRADES_GOOD`, `GRADES_BAD`). Keep the About page text in `web/app.js` in sync.
- UI text is English (hackathon rule).
