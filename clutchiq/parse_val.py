"""Turn one GRID VALORANT series feed into compact per-round timelines.

Output (one dict per series):
{
  "series_id", "event", "stage", "date",
  "games": [{
     "game_id", "map", "teams": {team_id: name}, "winner",
     "rounds": [{
        "n", "sides": {team_id: "attacker"|"defender"}, "score": {team_id: int},
        "econ": {team_id: {"loadout": int, "money": int}},
        "players": {player_id: {"name", "team", "agent", "loadout", "weapon", "armor"}},
        "events": [{"t": sec, "type": "kill"|"plant"|"defuse"|"explode", ...}],
        "winner": team_id, "win_type": str, "duration": sec
     }]
  }]
}
"""
from __future__ import annotations

import math
from datetime import datetime

from . import data

WEAPON_PRICE = {
    "classic": 0, "shorty": 300, "frenzy": 450, "ghost": 500, "sheriff": 800, "bandit": 600,
    "stinger": 1100, "spectre": 1600, "bucky": 850, "judge": 1850, "bulldog": 2050,
    "guardian": 2250, "phantom": 2900, "vandal": 2900, "marshal": 950, "outlaw": 2400,
    "operator": 4700, "ares": 1600, "odin": 3200,
}
ARMOR = {"lightshield": "light", "heavyshield": "heavy", "regenshield": "regen"}
TRACK_STEP = 0.5   # seconds between stored position samples per player
GRID = 256         # density grid resolution for map silhouettes
CACHE_VERSION = 4  # bump when the parsed format changes; build re-parses old files


def _ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


class MapGeo:
    """Translate world coordinates to human callouts ("A Long", "B Site")."""

    def __init__(self, map_name: str):
        info = data.callouts().get(map_name.lower())
        self.points = info["callouts"] if info else []
        self.sites = [p for p in self.points if p["region"] == "Site"]
        self.info = info

    def uv(self, x, y):
        """World -> normalized minimap coordinates (0..1), valorant-api convention."""
        i = self.info
        if not i or x is None:
            return None
        return y * i["xMultiplier"] + i["xScalarToAdd"], x * i["yMultiplier"] + i["yScalarToAdd"]

    def callout(self, x, y) -> str | None:
        if x is None or not self.points:
            return None
        best = min(self.points, key=lambda p: (p["x"] - x) ** 2 + (p["y"] - y) ** 2)
        sup = best["super"]
        if sup in ("Attacker Side", "Defender Side"):
            return f"{sup.split()[0]} {best['region']}"
        return f"{sup} {best['region']}" if sup != "Mid" else f"Mid {best['region']}"

    def site(self, x, y) -> str | None:
        if x is None or not self.sites:
            return None
        best = min(self.sites, key=lambda p: (p["x"] - x) ** 2 + (p["y"] - y) ** 2)
        return best["super"]


def _pos(state: dict | None):
    if not state:
        return None, None
    p = (state.get("game") or {}).get("position")
    if not p:
        return None, None
    return round(p["x"], 1), round(p["y"], 1)


def _primary(items):
    best, armor = "classic", None
    for it in items or []:
        iid = it.get("id", "").lower()
        if iid in ARMOR:
            armor = ARMOR[iid]
        elif iid in WEAPON_PRICE and WEAPON_PRICE[iid] >= WEAPON_PRICE.get(best, 0):
            best = iid
    return best, armor


def parse_series(row: dict) -> dict:
    path = data.DATA_DIR / row["file"]
    games: dict[str, dict] = {}
    rolled_back: set[str] = set()
    final_games: list[str] | None = None
    cur_game = None
    cur_round = None
    geo = None
    t0 = 0.0
    session = 0
    density: dict[str, dict] = {}
    still: dict[str, float] = {}

    def close_round():
        nonlocal cur_round
        if cur_round is not None and cur_game is not None:
            if cur_round.get("winner"):
                games[cur_game]["rounds"].append(cur_round)
        cur_round = None

    for line in data.read_jsonl_zst(path):
        env = data.loads(line)
        at = env["occurredAt"]
        for e in env["events"]:
            et = e["type"]
            if cur_round is not None:
                tnow = _ts(at) - t0
                # GRID attaches every player's latest reported position to (almost) every event
                for gst in (e.get("seriesState") or {}).get("games") or []:
                    if gst.get("id") != cur_game:
                        continue
                    for tst in gst.get("teams") or []:
                        for pst in tst.get("players") or []:
                            pos = pst.get("position")
                            if not pos or pst.get("alive") is False or pst["id"] not in cur_round["players"]:
                                continue
                            x, y = round(pos["x"], 1), round(pos["y"], 1)
                            tr = cur_round["tracks"].setdefault(pst["id"], [])
                            if tr and abs(tr[-1][1] - x) + abs(tr[-1][2] - y) <= 30:
                                still[pst["id"]] = tnow          # still standing there at tnow
                                continue
                            if tr and still.get(pst["id"], -1) > tr[-1][0] + 0.2:
                                tr.append([round(still[pst["id"]], 2), tr[-1][1], tr[-1][2]])  # was still here until then
                            if not tr or tnow - tr[-1][0] >= 0.25:
                                tr.append([round(tnow, 2), x, y])
            if cur_round is not None and et.startswith("player-"):
                tnow = _ts(at) - t0
                for side in ("actor", "target"):
                    ent = e.get(side) or {}
                    if ent.get("type") != "player":
                        continue
                    x, y = _pos(ent.get("state"))
                    if x is None:
                        continue
                    tr = cur_round["tracks"].setdefault(ent["id"], [])
                    if not tr or tnow - tr[-1][0] >= TRACK_STEP:
                        tr.append([round(tnow, 2), x, y])
                    if geo is not None:
                        uv = geo.uv(x, y)
                        if uv and 0 <= uv[0] < 1 and 0 <= uv[1] < 1:
                            d = density.setdefault(games[cur_game]["map"], {})
                            k = int(uv[1] * GRID) * GRID + int(uv[0] * GRID)
                            d[k] = d.get(k, 0) + 1
                if et in ("player-pickedUp-item", "player-dropped-item") and (e.get("target") or {}).get("id") == "spike":
                    x, y = _pos(e["actor"].get("state"))
                    cur_round["spike"].append([round(tnow, 1), e["actor"]["id"], "up" if "pickedUp" in et else "drop", x, y])
                elif et in ("player-completed-beginDefuseBomb", "player-completed-stopDefuseBomb"):
                    x, y = _pos(e["actor"].get("state"))
                    cur_round["spike"].append([round(tnow, 1), e["actor"]["id"], "defuse_start" if "begin" in et else "defuse_stop", x, y])
                if et == "player-used-ability":
                    x, y = _pos(e["actor"].get("state"))
                    cur_round["util"].append({
                        "t": round(tnow, 1), "player": e["actor"]["id"],
                        "ability": e["target"].get("id") if e.get("target") else None,
                        "pos": [x, y] if x is not None else None,
                        "zone": geo.callout(x, y) if geo else None,
                    })
            if et == "grid-started-feed":
                session += 1
                if session > 1:  # second session (rare): ignore, first holds the result
                    return _finish(row, games, rolled_back, final_games, density)
                continue
            if e.get("includesFullState") and e.get("seriesState"):
                final_games = [g["id"] for g in e["seriesState"].get("games", []) if g.get("started")]

            if et == "series-started-game":
                g = e["target"]["state"] if e["target"]["type"] == "game" else None
                gs = e["seriesState"]["games"][-1] if e.get("seriesState", {}).get("games") else g
                gid = e["target"]["id"]
                mp = ((gs or {}).get("map") or {}).get("name", "unknown")
                games[gid] = {"game_id": gid, "map": mp, "teams": {}, "rounds": [], "winner": None}
                cur_game, geo = gid, MapGeo(mp)
                cur_round = None
            elif et == "series-!started-game":
                rolled_back.add(e["target"]["id"])
                close_round()
            elif et == "round-ended-freezetime" and e.get("includesFullState"):
                close_round()
                ss = e["seriesState"]
                g = next((x for x in ss["games"] if x["id"] == cur_game), ss["games"][-1])
                if g["id"] not in games:
                    mp = (g.get("map") or {}).get("name", "unknown")
                    games[g["id"]] = {"game_id": g["id"], "map": mp, "teams": {}, "rounds": [], "winner": None}
                    geo = MapGeo(mp)
                cur_game = g["id"]
                seg = g["segments"][-1] if g.get("segments") else {"sequenceNumber": len(games[cur_game]["rounds"]) + 1}
                rnd = {"n": seg.get("sequenceNumber"), "sides": {}, "score": {}, "econ": {}, "players": {}, "events": [],
                       "tracks": {}, "util": [], "spike": []}
                for t in g["teams"]:
                    games[cur_game]["teams"][t["id"]] = t.get("name")
                    rnd["sides"][t["id"]] = t.get("side")
                    rnd["score"][t["id"]] = t.get("score", 0)
                    rnd["econ"][t["id"]] = {"loadout": t.get("loadoutValue", 0), "money": t.get("money", 0)}
                    for p in t.get("players", []):
                        w, a = _primary((p.get("inventory") or {}).get("items"))
                        if any((it.get("id") or "").lower() == "spike" for it in (p.get("inventory") or {}).get("items") or []):
                            pp = p.get("position") or {}
                            rnd["spike"].append([0.0, p["id"], "up", pp.get("x"), pp.get("y")])
                        pp0 = p.get("position")
                        if pp0:
                            rnd["tracks"][p["id"]] = [[0.0, round(pp0["x"], 1), round(pp0["y"], 1)]]
                        rnd["players"][p["id"]] = {
                            "name": p.get("name"), "team": t["id"],
                            "agent": (p.get("character") or {}).get("name"),
                            "loadout": p.get("loadoutValue", 0), "weapon": w, "armor": a,
                        }
                cur_round = rnd
                t0 = _ts(at)
            elif cur_round is None:
                if et == "team-won-game" and cur_game in games:
                    games[cur_game]["winner"] = e["actor"]["id"]
                continue
            elif et in ("player-killed-player", "player-selfkilled-player", "player-teamkilled-player"):
                a, tg = e["actor"], e["target"]
                ax, ay = _pos(a.get("state"))
                vx, vy = _pos(tg.get("state"))
                wk = ((a.get("stateDelta") or {}).get("game") or {}).get("weaponKills") or {}
                weapon = next(iter(wk), None) if len(wk) == 1 else (max(wk, key=wk.get) if wk else None)
                ev = {
                    "t": round(_ts(at) - t0, 2), "type": "kill",
                    "killer": a["id"] if et == "player-killed-player" else None,
                    "victim": tg["id"], "weapon": weapon,
                    "kpos": [ax, ay] if ax is not None else None,
                    "vpos": [vx, vy] if vx is not None else None,
                    "kzone": geo.callout(ax, ay) if geo else None,
                    "vzone": geo.callout(vx, vy) if geo else None,
                }
                if et == "player-teamkilled-player":
                    ev["teamkill"] = True
                cur_round["events"].append(ev)
            elif et == "player-completed-plantBomb":
                x, y = _pos(e["actor"].get("state"))
                cur_round["events"].append({
                    "t": round(_ts(at) - t0, 2), "type": "plant", "player": e["actor"]["id"],
                    "pos": [x, y] if x is not None else None,
                    "site": geo.site(x, y) if geo else None,
                })
            elif et == "player-completed-defuseBomb":
                cur_round["events"].append({"t": round(_ts(at) - t0, 2), "type": "defuse", "player": e["actor"]["id"]})
            elif et == "player-completed-explodeBomb":
                cur_round["events"].append({"t": round(_ts(at) - t0, 2), "type": "explode"})
            elif et == "team-won-round":
                cur_round["winner"] = e["actor"]["id"]
                cur_round["win_type"] = (((e["actor"].get("stateDelta") or {}).get("round")) or {}).get("winType")
                cur_round["duration"] = round(_ts(at) - t0, 2)
            elif et == "game-ended-round":
                close_round()
            elif et == "team-won-game":
                close_round()
                if cur_game in games:
                    games[cur_game]["winner"] = e["actor"]["id"]
    close_round()
    _add_supplement_density(row, games, density)
    return _finish(row, games, rolled_back, final_games, density)


def _add_supplement_density(row, games, density):
    """Ability-cast positions (VALORANT supplement) add many more floor samples per map."""
    sup = row.get("ability_supplement")
    if not sup:
        return
    path = data.DATA_DIR / sup
    if not path.exists():
        return
    geos = {gid: MapGeo(g["map"]) for gid, g in games.items()}
    for line in data.read_jsonl_zst(path):
        c = data.loads(line)
        g = geos.get(c.get("game_id"))
        pos = (c.get("interpolated") or {}).get("position")
        if g is None or not pos:
            continue
        uv = g.uv(pos["x"], pos["y"])
        if uv and 0 <= uv[0] < 1 and 0 <= uv[1] < 1:
            d = density.setdefault(games[c["game_id"]]["map"], {})
            k = int(uv[1] * GRID) * GRID + int(uv[0] * GRID)
            d[k] = d.get(k, 0) + 1


def _finish(row, games, rolled_back, final_games, density=None):
    keep = []
    for gid, g in games.items():
        if gid in rolled_back:
            continue
        if final_games is not None and gid not in final_games:
            continue
        if len(g["rounds"]) < 5:
            continue
        g["rounds"].sort(key=lambda r: r["n"] or 0)
        keep.append(g)
    return {
        "v": CACHE_VERSION, "series_id": row["series_id"], "event": row["event"], "stage": row["stage"],
        "date": row["scheduled_start"][:10], "teams_label": row["teams"], "games": keep,
        "density": {m: {str(k): v for k, v in d.items()} for m, d in (density or {}).items()},
    }


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])
