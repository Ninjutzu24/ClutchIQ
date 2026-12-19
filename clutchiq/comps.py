"""Team compositions, counted only from the agent each player played in the parsed games.

No outside game knowledge (roles, meta, agent art): a comp is just the five agents a team's
lineup played on a map, sorted by name. Every number carries its sample size, and anything
seen in fewer than SMALL_SAMPLE games is flagged so the UI can grey it out.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache

from . import store

SMALL_SAMPLE = 3


def _rate(w, n):
    return round(w / n, 3) if n else None


def game_lineup(game: dict, team_id: str) -> dict:
    """{player_id: {"name", "agent"}} for the five players of `team_id` who played the most rounds."""
    rounds, agents, names = Counter(), defaultdict(Counter), {}
    for r in game.get("rounds", []):
        for pid, p in r.get("players", {}).items():
            if p.get("team") != team_id or not p.get("agent"):
                continue
            rounds[pid] += 1
            agents[pid][p["agent"]] += 1
            names[pid] = p.get("name") or pid
    return {pid: {"name": names[pid], "agent": agents[pid].most_common(1)[0][0]} for pid, _ in rounds.most_common(5)}


def comp_of(lineup: dict):
    """The five agents of a lineup, sorted; None when the lineup is not a full five."""
    agents = sorted(p["agent"] for p in lineup.values())
    return tuple(agents) if len(agents) == 5 else None


def summarize(games, team_id: str) -> dict:
    """Comps and player agent pools over (series, game) pairs, most played first."""
    comps: dict = {}
    players: dict = {}
    n = 0
    for s, g in games:
        lineup = game_lineup(g, team_id)
        if not lineup:
            continue
        n += 1
        won, date = g.get("winner") == team_id, s.get("date", "")
        comp = comp_of(lineup)
        if comp:
            c = comps.setdefault(comp, {"games": 0, "won": 0, "last": ""})
            c["games"] += 1
            c["won"] += won
            c["last"] = max(c["last"], date)
        for pid, p in lineup.items():
            st = players.setdefault(pid, {"name": p["name"], "games": 0, "last": "", "agents": defaultdict(lambda: [0, 0])})
            st["games"] += 1
            if date >= st["last"]:
                st["last"], st["name"] = date, p["name"]
            st["agents"][p["agent"]][0] += 1
            st["agents"][p["agent"]][1] += won
    comp_rows = [{"agents": list(k), "games": c["games"], "won": c["won"], "lost": c["games"] - c["won"],
                  "win_rate": _rate(c["won"], c["games"]), "last": c["last"], "share": _rate(c["games"], n),
                  "small_sample": c["games"] < SMALL_SAMPLE} for k, c in comps.items()]
    comp_rows.sort(key=lambda c: (c["games"], c["last"]), reverse=True)
    player_rows = []
    for pid, st in players.items():
        pool = [{"agent": a, "maps": m, "won": w, "win_rate": _rate(w, m), "small_sample": m < SMALL_SAMPLE}
                for a, (m, w) in st["agents"].items()]
        pool.sort(key=lambda a: (-a["maps"], -a["won"], a["agent"]))
        player_rows.append({"id": pid, "name": st["name"], "games": st["games"], "last": st["last"], "agents": pool})
    player_rows.sort(key=lambda p: (p["last"], p["games"]), reverse=True)     # current roster first
    return {"games": n, "comps": comp_rows, "players": player_rows}


def by_map(games, team_id: str, top: int = 3) -> list:
    """The most played comps on each map, maps with most games first."""
    maps = defaultdict(list)
    for s, g in games:
        maps[g["map"]].append((s, g))
    out = []
    for m, gs in maps.items():
        sm = summarize(gs, team_id)
        if sm["games"]:
            out.append({"map": m, "games": sm["games"], "comps": sm["comps"][:top]})
    return sorted(out, key=lambda x: (-x["games"], x["map"]))


@lru_cache(maxsize=256)
def team_comps(team_id: str, map_name: str | None = None, limit: int = 40) -> dict:
    """A team's comps and player agent pools on one map (or on every map, with a per-map breakdown)."""
    games = [store.get_game(sid, gid) for sid, gid in store.team_games(team_id, map_name, limit)]
    name = store.index()["teams"].get(team_id, {}).get("name", team_id)
    out = {"team": team_id, "name": name, "map": map_name, **summarize(games, team_id)}
    if map_name is None:
        out["by_map"] = by_map(games, team_id)
    return out


def expected_comp(us: str, them: str, map_name: str, limit: int = 40) -> dict:
    """The opponent's most likely comp on a map (most played, most recent on a tie) and our comps there."""
    th, ou = team_comps(them, map_name, limit), team_comps(us, map_name, limit)
    return {"map": map_name, "small_sample_under": SMALL_SAMPLE,
            "them": {"team": th["team"], "name": th["name"], "games": th["games"],
                     "comp": th["comps"][0] if th["comps"] else None, "alternatives": th["comps"][1:3]},
            "us": {"team": ou["team"], "name": ou["name"], "games": ou["games"], "comps": ou["comps"][:5]}}
