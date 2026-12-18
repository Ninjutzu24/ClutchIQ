"""Light in-memory index over the parsed cache (series are loaded lazily)."""
from __future__ import annotations

import glob
import json
import os
from functools import lru_cache

from . import data


@lru_cache(maxsize=256)
def load_series(series_id: str) -> dict:
    path = data.CACHE_DIR / "val" / f"{series_id}.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _index_cached(stamp):
    series, teams, players = [], {}, {}
    for p in glob.glob(str(data.CACHE_DIR / "val" / "*.json")):
        s = json.load(open(p, encoding="utf-8"))
        maps = []
        for g in s["games"]:
            score = {t: 0 for t in g["teams"]}
            for r in g["rounds"]:
                if r["winner"] in score:
                    score[r["winner"]] += 1
            maps.append({"game_id": g["game_id"], "map": g["map"], "teams": g["teams"],
                         "winner": g["winner"], "score": score})
            r0 = g["rounds"][len(g["rounds"]) // 2] if g["rounds"] else {"players": {}}
            for pid, pl in r0["players"].items():
                pp = players.setdefault(pid, {"id": pid, "name": pl["name"], "team": pl["team"], "team_name": g["teams"].get(pl["team"]),
                                              "games": [], "agents": {}, "last": ""})
                pp["games"].append([s["series_id"], g["game_id"], g["map"], s["date"]])
                if pl.get("agent"):
                    pp["agents"][pl["agent"]] = pp["agents"].get(pl["agent"], 0) + 1
                if s["date"] >= pp["last"]:
                    pp.update(last=s["date"], name=pl["name"], team=pl["team"], team_name=g["teams"].get(pl["team"]))
            for tid, name in g["teams"].items():
                t = teams.setdefault(tid, {"id": tid, "name": name, "games": 0, "last": ""})
                t["games"] += 1
                if s["date"] >= t["last"]:
                    t["last"], t["name"] = s["date"], name
        if maps:
            series.append({"series_id": s["series_id"], "event": s["event"], "stage": s["stage"],
                           "date": s["date"], "label": s["teams_label"], "maps": maps})
    series.sort(key=lambda s: s["date"], reverse=True)
    for pp in players.values():
        pp["games"].sort(key=lambda x: x[3], reverse=True)
    return {"series": series, "teams": teams, "players": players}


def index():
    d = data.CACHE_DIR / "val"
    stamp = (len(os.listdir(d)) if d.exists() else 0)
    disk = data.CACHE_DIR / "index.json"
    if stamp not in _MEM:
        _MEM.clear()
        if disk.exists():
            blob = json.load(open(disk, encoding="utf-8"))
            if blob.get("stamp") == stamp and "players" in blob.get("index", {}):
                _MEM[stamp] = blob["index"]
        if stamp not in _MEM:
            _MEM[stamp] = _index_cached(stamp)
            disk.write_text(json.dumps({"stamp": stamp, "index": _MEM[stamp]}), encoding="utf-8")
    return _MEM[stamp]


_MEM: dict = {}


def team_games(team_id: str, map_name: str | None = None, limit: int = 40, exclude_series: str | None = None):
    """Most recent games of a team (optionally on one map)."""
    out = []
    for s in index()["series"]:
        if s["series_id"] == exclude_series:
            continue
        for m in s["maps"]:
            if team_id in m["teams"] and (map_name is None or m["map"] == map_name):
                out.append((s["series_id"], m["game_id"]))
        if len(out) >= limit:
            break
    return out[:limit]


def get_game(series_id: str, game_id: str):
    s = load_series(series_id)
    for g in s["games"]:
        if g["game_id"] == game_id:
            return s, g
    raise KeyError(game_id)
