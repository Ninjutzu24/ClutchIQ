"""Analysis functions shared by the LLM engines (tool calling) and the offline intents.

Each tool takes plain strings/numbers and returns JSON-ready data, so every number in an answer
comes from the engine. Unknown names come back as {"error": ...} instead of raising.
"""
from __future__ import annotations

from .. import comps, scouting, store, strategy
from . import playerreview, review
from .explain import explain_death
from .nlu import Catalog


def catalog() -> Catalog:
    return Catalog.from_index(store.index())


def confidence(n) -> str:
    """How much a sample can be trusted, with the Strategy Lab's rule: 15+ high, 6-14 medium, else low."""
    return "high" if n >= 15 else "medium" if n >= 6 else "low"


def map_stats(team_id: str) -> dict:
    """{map: (won, played)} over every map of the team in the cache."""
    out: dict = {}
    for s in store.index()["series"]:
        for m in s["maps"]:
            if team_id in m["teams"]:
                w, n = out.get(m["map"], (0, 0))
                out[m["map"]] = (w + (m["winner"] == team_id), n + 1)
    return out


def most_important_round(rv: dict):
    """The first thrown round, else the round with the biggest swing (same rule as the web app's button)."""
    thrown = [r for r in rv["rounds"] if r["tag"] == "thrown"]
    if thrown:
        return thrown[0]["n"]
    return max(rv["rounds"], key=lambda r: r["best_wp"] - r["worst_wp"])["n"] if rv["rounds"] else None


def tool_match_summary(series_id, game_id, team_id=None):
    s, g = store.get_game(series_id, game_id)
    rv = review.review_game(s, g, team_id)
    return {"map": rv["map"], "teams": rv["teams"], "focus": rv["focus"], "score": rv["final_score"],
            "insights": [i["text"] for i in rv["insights"]],
            "players": [{k: p[k] for k in ("name", "team", "impact", "kills", "deaths", "opening_kills", "opening_deaths", "clutches")}
                        for p in rv["players"]],
            "thrown_rounds": [r["n"] for r in rv["rounds"] if r["tag"] == "thrown"],
            "comebacks": [r["n"] for r in rv["rounds"] if r["tag"] == "comeback"],
            "most_important_round": most_important_round(rv)}


def tool_player_moments(series_id, game_id, player_id):
    pr = playerreview.player_review(series_id, game_id, player_id)
    keep = ("round", "t", "zone", "swing", "facts", "tip")
    return {"name": pr["name"], "rating": pr["rating"], "impact": pr["row"]["impact"], "patterns": pr["patterns"],
            "costly_moments": [{k: m[k] for k in keep if k in m} for m in pr["mistakes"]],
            "best_plays": [{k: m[k] for k in keep if k in m} for m in pr["best"]]}


def tool_explain_round(series_id, game_id, round_n, team_id=None):
    s, g = store.get_game(series_id, game_id)
    rv = review.review_game(s, g, team_id)
    idx = next((i for i, r in enumerate(rv["rounds"]) if r["n"] == int(round_n)), None)
    if idx is None:
        return {"error": f"round {round_n} not found", "rounds": len(rv["rounds"])}
    r, raw = rv["rounds"][idx], g["rounds"][idx]
    lines = []
    for ei, e in enumerate(r["review"]["events"]):
        if e["type"] == "kill":
            ex = explain_death(raw, ei, e, second_person=False, team_names=g["teams"])
            killer = raw["players"].get(e.get("killer"), {}).get("name", "?")
            lines.append(f"{e['t']:.0f}s {killer} killed {raw['players'][e['victim']]['name']} in {e.get('vzone')}: {ex['facts']}")
        elif e["type"] == "plant":
            lines.append(f"{e['t']:.0f}s spike planted on {e.get('site')}")
        elif e["type"] == "defuse":
            lines.append(f"{e['t']:.0f}s spike defused")
    return {"round": r["n"], "side": r["side"], "won": r["won"], "buy": r["buy"], "start_win_chance": r["start_wp"],
            "peak_win_chance": r["best_wp"], "tag": r["tag"], "timeline": lines}


def tool_scout(team, map_name=None):
    tid = catalog().team_id(team)
    if not tid:
        return {"error": f"unknown team {team}"}
    rep = scouting.scout(tid, map_name or None, 25)
    if not rep.get("games"):
        return {"error": f"no games for {catalog().team_name(tid)}" + (f" on {map_name}" if map_name else "")}
    return {k: rep[k] for k in ("name", "map", "games", "record", "attack", "defense", "economy", "comps", "game_plan")} \
        | {"players": rep["players"][:6]}


def tool_comps(team, map_name=None):
    tid = catalog().team_id(team)
    if not tid:
        return {"error": f"unknown team {team}"}
    rep = comps.team_comps(tid, map_name or None)
    if not rep["games"]:
        return {"error": f"no games for {catalog().team_name(tid)}" + (f" on {map_name}" if map_name else "")}
    return {**rep, "comps": rep["comps"][:5], "players": rep["players"][:8]}


def tool_game_plan(us, them, map_name):
    cat = catalog()
    a, b = cat.team_id(us), cat.team_id(them)
    if not a or not b:
        return {"error": "unknown team"}
    p = strategy.game_plan(a, b, map_name)
    if p.get("error"):
        return p
    sample = {"map": p["map"], "us_maps": p["us"]["games"], "them_maps": p["them"]["games"],
              "confidence": confidence(min(p["us"]["games"], p["them"]["games"]))}
    return {k: p[k] for k in ("phases", "attack_plan", "defense_plan", "works", "fails")} | {"sample": sample}


def tool_map_pool(team):
    tid = catalog().team_id(team)
    if not tid:
        return {"error": f"unknown team {team}"}
    maps = [{"map": m, "won": w, "played": n, "win_rate": round(w / n, 2)} for m, (w, n) in map_stats(tid).items()]
    return {"team": catalog().team_name(tid), "maps": sorted(maps, key=lambda x: -x["played"])}


def tool_player_profile(player):
    pid = catalog().player_id(player)
    if not pid:
        return {"error": f"unknown player {player}"}
    return playerreview.player_profile(pid, 10)


def tool_find(name):
    """Resolve a team or player name to ids."""
    cat = catalog()
    tid, pid = cat.team_id(name), cat.player_id(name)
    return {"team": {"id": tid, "name": cat.team_name(tid)} if tid else None,
            "player": {"id": pid, "name": cat.players[pid]["name"], "team": cat.players[pid]["team_name"]} if pid else None}


TOOLS = {
    "match_summary": (tool_match_summary, "Summary of one map: score, insights, player impact, thrown rounds.",
                      {"series_id": "string", "game_id": "string", "team_id": "string"}),
    "player_moments": (tool_player_moments, "A player's costliest moments and best plays on one map, explained, with tips.",
                       {"series_id": "string", "game_id": "string", "player_id": "string"}),
    "explain_round": (tool_explain_round, "Step-by-step explanation of one round.",
                      {"series_id": "string", "game_id": "string", "round_n": "integer", "team_id": "string"}),
    "scout": (tool_scout, "Opponent tendencies and counter plan. team = name or id; map_name optional.",
              {"team": "string", "map_name": "string"}),
    "comps": (tool_comps, "A team's agent compositions (5 agents, games, maps won, last date) and each player's agent pool, "
                          "counted from the agents actually played. team = name or id; map_name optional (per-map breakdown when empty).",
              {"team": "string", "map_name": "string"}),
    "game_plan": (tool_game_plan, "Phase-by-phase plan (pistol, round 2, gun rounds, key players) for team `us` vs `them` on a map. "
                                  "Each phase has a `why` (the data behind it) and a `confidence`; `sample` gives the maps used.",
                  {"us": "string", "them": "string", "map_name": "string"}),
    "map_pool": (tool_map_pool, "A team's maps played and win rate per map (for picks and bans).", {"team": "string"}),
    "player_profile": (tool_player_profile, "A player's form and habits across recent maps. player = name or id.",
                       {"player": "string"}),
    "find": (tool_find, "Resolve a team or player name.", {"name": "string"}),
}


def run_tool(name: str, args: dict | None):
    try:
        return TOOLS[name][0](**(args or {}))
    except Exception as exc:          # the model sees the error and can recover
        return {"error": repr(exc)}
