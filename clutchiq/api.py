"""FastAPI server for ClutchIQ.  Run:  python -m clutchiq  (then open http://localhost:8000)"""
from __future__ import annotations

import pathlib

from functools import lru_cache

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import coach, comps, data, scouting, store, strategy, winprob
from .engine import chat, playerreview, review

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"
app = FastAPI(title="ClutchIQ", version="1.0")
app.add_middleware(GZipMiddleware, minimum_size=2000)


@app.get("/api/status")
def status():
    idx = store.index()
    m = winprob.load()
    return {"series": len(idx["series"]), "teams": len(idx["teams"]), "model": m.metrics_}


@app.get("/api/teams")
def teams(q: str = "", limit: int = 50):
    ts = list(store.index()["teams"].values())
    if q:
        ql = q.lower()
        ts = [t for t in ts if ql in t["name"].lower()]
    ts.sort(key=lambda t: -t["games"])
    return ts[:limit]


@app.get("/api/series")
def series(team: str | None = None, limit: int = 30):
    out = []
    for s in store.index()["series"]:
        if team and not any(team in m["teams"] for m in s["maps"]):
            continue
        out.append(s)
        if len(out) >= limit:
            break
    return out


@lru_cache(maxsize=256)
def _review(series_id: str, game_id: str, focus: str | None):
    s, g = store.get_game(series_id, game_id)
    rv = review.review_game(s, g, focus)
    for raw, r in zip(g["rounds"], rv["rounds"]):
        for i, e in enumerate(r["review"]["events"]):
            if e["type"] == "kill":
                ex = playerreview.explain_death(raw, i, e, second_person=False, team_names=g["teams"])
                e["explain"], e["tip"], e["nearest_m"] = ex["facts"], ex["tip"], ex["nearest_m"]
    return rv


@app.get("/api/review/{series_id}/{game_id}")
def get_review(series_id: str, game_id: str, focus: str | None = None):
    try:
        return _review(series_id, game_id, focus or None)
    except (KeyError, FileNotFoundError):
        raise HTTPException(404, "game not found")


@app.get("/api/players_summary/{series_id}/{game_id}")
def players_summary(series_id: str, game_id: str, focus: str | None = None):
    rv = _review(series_id, game_id, focus or None)
    out = []
    for p in rv["players"]:
        pr = playerreview.player_review(series_id, game_id, p["id"])
        out.append({"id": p["id"], "name": p["name"], "team": p["team"], "agents": p["agents"], "impact": p["impact"],
                    "kills": p["kills"], "deaths": p["deaths"], "rating": pr["rating"], "patterns": pr["patterns"][:2],
                    "worst": pr["mistakes"][:2], "best": pr["best"][:1]})
    for m in out:
        for k in ("worst", "best"):
            m[k] = [{x: y for x, y in mm.items() if x != "snapshot"} for mm in m[k]]
    return {"teams": rv["teams"], "focus": rv["focus"], "players": out}


@app.get("/api/players")
def players(q: str = "", limit: int = 30):
    return playerreview.search_players(q, limit)


@app.get("/api/plan")
def plan(us: str, them: str, map: str):
    return strategy.game_plan(us, them, map)


@app.get("/api/plan/brief")
def plan_brief(us: str, them: str, map: str):
    return coach.plan_brief(strategy.game_plan(us, them, map))


@app.get("/api/review/{series_id}/{game_id}/brief")
def review_brief(series_id: str, game_id: str, focus: str | None = None):
    s, g = store.get_game(series_id, game_id)
    return coach.review_brief(review.review_game(s, g, focus))


@app.get("/api/scout/{team_id}")
def scout(team_id: str, map: str | None = None, limit: int = 30, exclude: str | None = None):
    return scouting.scout(team_id, map or None, limit, exclude)


@app.get("/api/comps/{team_id}")
def team_comps(team_id: str, map: str | None = None, limit: int = 40):
    return comps.team_comps(team_id, map or None, limit)


@app.get("/api/scout/{team_id}/brief")
def scout_brief(team_id: str, map: str | None = None, limit: int = 30, us: str | None = None):
    rep = scouting.scout(team_id, map or None, limit)
    return coach.scout_brief(rep, us)


@app.get("/api/map/{name}")
def map_info(name: str):
    info = data.callouts().get(name.lower())
    if not info:
        raise HTTPException(404, "unknown map")
    return info


@app.get("/api/player/{series_id}/{game_id}/{player_id}")
def player(series_id: str, game_id: str, player_id: str):
    try:
        return playerreview.player_review(series_id, game_id, player_id)
    except (KeyError, StopIteration):
        raise HTTPException(404, "player not in this game")


@app.get("/api/profile/{player_id}")
def profile(player_id: str, limit: int = 10):
    return playerreview.player_profile(player_id, limit)


@app.get("/api/strategy/{team_id}")
def strategies(team_id: str, map: str, limit: int = 30):
    return strategy.team_strategies(team_id, map, limit)


@app.get("/api/matchup")
def matchup(us: str, them: str, map: str, limit: int = 30):
    return strategy.matchup(us, them, map, limit)


@app.post("/api/chat")
def ask(payload: dict = Body(...)):
    return chat.answer(payload.get("message", ""), payload.get("context") or {}, payload.get("history"))


@app.get("/api/chat/engine")
def chat_engine():
    """Which model will answer the next question, so the chat can show "Thinking with Ollama…"."""
    info = getattr(chat, "engine_info", None)
    return info() if info else {"engine": "Offline", "model": None, "timeout": None}


@app.get("/api/images")
def images():
    """Optional images the team adds themselves (see web/img/README.md)."""
    out = {}
    for kind in ("teams", "players"):
        d = WEB / "img" / kind
        out[kind] = sorted(f.stem for f in d.glob("*.png")) if d.exists() else []
    return out


@app.get("/api/mapmask/{name}")
def map_mask(name: str):
    path = data.CACHE_DIR / "maps" / f"{name.lower()}_mask.png"
    if not path.exists():
        raise HTTPException(404, "no mask; run python -m clutchiq.build")
    return FileResponse(path, media_type="image/png")


@app.get("/api/mapimg/{name}")
def map_image(name: str):
    path = data.CACHE_DIR / "maps" / f"{name.lower()}.png"
    if not path.exists():
        raise HTTPException(404, "no floor plan; run python -m clutchiq.build")
    return FileResponse(path, media_type="image/png")


app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")
