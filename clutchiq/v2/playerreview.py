"""Player-facing review: explain each important moment in plain language.

Pro players are not analysts. For every costly death and every big play we rebuild the moment
(model.Moment), explain it with the rules in explain.py, and look for patterns that repeat
across the player's deaths on the map (or across their recent maps for the career page).
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache

from .. import store
from . import review
from .explain import TAG_LABELS, explain_death, explain_kill
from .model import ISOLATED_M, KNOWN_WINDOW, NEAR_M, Round, TRADE_WINDOW

__all__ = ["ISOLATED_M", "KNOWN_WINDOW", "NEAR_M", "TRADE_WINDOW", "positions_at", "snapshot", "explain_death",
           "explain_kill", "rating", "DeathStats", "death_patterns", "player_review", "player_profile", "search_players"]

MISTAKES_SHOWN = 5
BEST_SHOWN = 3
NO_PATTERN = "No repeated pattern in your deaths on this map. Focus on the individual moments below."


def positions_at(rnd: dict, T: float) -> dict:
    """Last known position of every player still alive at time T."""
    return Round(rnd).positions_at(T)


def snapshot(rnd: dict, idx: int) -> list:
    """Everybody alive just before event `idx`, at their last known position (for the mini map)."""
    r = Round(rnd)
    e = r.events[idx]
    pos = r.positions_at(e["t"] - 0.01)
    for key, pid in (("kpos", e.get("killer")), ("vpos", e.get("victim"))):
        if pid and e.get(key):
            pos[pid] = tuple(e[key])
    alive = r.alive_before(idx)
    role = {e.get("killer"): "killer", e.get("victim"): "victim"}
    return [{"id": pid, "name": r.players[pid]["name"], "team": r.players[pid]["team"], "x": x, "y": y,
             "role": role.get(pid)} for pid, (x, y) in pos.items() if pid in alive]


def rating(impact_pp: float) -> str:
    for threshold, letter in ((6, "A+"), (3, "A"), (1, "B"), (-1, "C"), (-4, "D")):
        if impact_pp >= threshold:
            return letter
    return "F"


# ------------------------------------------------------------------ patterns across deaths

@dataclass
class DeathStats:
    deaths: int = 0
    isolated: int = 0
    opens_lost: int = 0
    tags: Counter = field(default_factory=Counter)
    untraded_zones: Counter = field(default_factory=Counter)

    def add(self, ev: dict, ex: dict) -> None:
        self.deaths += 1
        self.tags[ex["tag"]] += 1
        self.isolated += ex["isolated"]
        self.opens_lost += bool(ev.get("opening"))
        if not ev.get("traded"):
            self.untraded_zones[ev.get("vzone") or "?"] += 1


def isolation_pattern(s: DeathStats):
    if s.isolated / s.deaths >= 0.4:
        return (f"{s.isolated} of your {s.deaths} deaths ({s.isolated / s.deaths:.0%}) happened with no teammate within "
                f"{ISOLATED_M:.0f} m. Playing closer to a trade partner is your biggest quick win.")


def zone_pattern(s: DeathStats):
    known = [(z, n) for z, n in s.untraded_zones.most_common() if z != "?"]
    if known and known[0][1] >= 3:
        z, n = known[0]
        return f"You died {n} times untraded in {z}. Change how you take or hold that area (utility first, different angle, or a partner)."


def first_death_pattern(s: DeathStats):
    if s.opens_lost >= 3:
        return f"You died first in the round {s.opens_lost} times. Your team started those rounds 4v5."


def postplant_pattern(s: DeathStats):
    if s.tags["postplant_peek"] >= 2:
        return f"{s.tags['postplant_peek']} deaths came from taking duels after the plant while ahead. Let the timer work."


def advantage_pattern(s: DeathStats):
    if s.tags["advantage_wasted"] >= 2:
        return f"{s.tags['advantage_wasted']} times you died alone while your team had the numbers advantage."


PATTERNS = (isolation_pattern, zone_pattern, first_death_pattern, postplant_pattern, advantage_pattern)


def death_patterns(stats: DeathStats) -> list:
    found = [p for p in (rule(stats) for rule in PATTERNS) if p] if stats.deaths else []
    return found or [NO_PATTERN]


# ------------------------------------------------------------------ one player on one map

def _team_of(game: dict, player_id: str):
    return next((r["players"][player_id]["team"] for r in game["rounds"] if player_id in r["players"]), None)


@lru_cache(maxsize=128)
def player_review(series_id: str, game_id: str, player_id: str) -> dict:
    s, g = store.get_game(series_id, game_id)
    team = _team_of(g, player_id)
    if team is None:
        raise KeyError(player_id)
    rv = review.review_game(s, g, focus_team=team)
    row = next(p for p in rv["players"] if p["id"] == player_id)
    stats = DeathStats()
    bad, good = [], []
    for ri, (raw, rr) in enumerate(zip(g["rounds"], rv["rounds"])):
        for ei, ev in enumerate(rr["review"]["events"]):
            if ev["type"] != "kill":
                continue
            where = {"round": rr["n"], "ri": ri, "ei": ei, "t": ev["t"], "zone": ev.get("vzone")}
            if ev["victim"] == player_id:
                ex = explain_death(raw, ei, ev)
                stats.add(ev, ex)
                cost = ev["swing_victim_team"] * (review.TRADED_BLAME if ev.get("traded") else 1)
                bad.append({**where, "swing": round(cost, 3), "grade": ev.get("death_grade"), **ex,
                            "snapshot": snapshot(raw, ei), "won_round": rr["won"]})
            elif ev.get("killer") == player_id and ev.get("swing_killer_team") is not None:
                good.append({**where, "swing": round(ev["swing_killer_team"], 3), "grade": ev.get("kill_grade"),
                             **explain_kill(raw, ei, ev), "snapshot": snapshot(raw, ei)})
    bad.sort(key=lambda m: m["swing"])
    good.sort(key=lambda m: -m["swing"])
    return {
        "series_id": series_id, "game_id": game_id, "map": g["map"], "player": player_id, "name": row["name"],
        "team": team, "teams": rv["teams"], "event": s["event"], "date": s["date"],
        "rating": rating(row["impact"]), "row": row, "patterns": death_patterns(stats), "won": g["winner"] == team,
        "mistakes": bad[:MISTAKES_SHOWN], "best": good[:BEST_SHOWN], "deaths": stats.deaths,
    }


# ------------------------------------------------------------------ career view

@lru_cache(maxsize=128)
def player_profile(player_id: str, limit: int = 12) -> dict:
    """Patterns for one player across their recent maps."""
    info = store.index()["players"].get(player_id)
    if not info:
        raise KeyError(player_id)
    rows, tags, zones, by_map = [], Counter(), Counter(), defaultdict(list)
    for sid, gid, mp, date in info["games"][:limit]:
        pr = player_review(sid, gid, player_id)
        rows.append({"series_id": sid, "game_id": gid, "map": mp, "date": date, "rating": pr["rating"],
                     "impact": pr["row"]["impact"], "kills": pr["row"]["kills"], "deaths": pr["row"]["deaths"],
                     "won": pr["won"], "team": pr["team"],
                     "opp": next(v for k, v in pr["teams"].items() if k != pr["team"])})
        by_map[mp].append(pr["row"]["impact"])
        for m in pr["mistakes"]:
            tags[m["tag"]] += 1
            if m.get("zone"):
                zones[m["zone"]] += 1
    return {"player": player_id, "name": info["name"], "team": info["team"], "team_name": info["team_name"],
            "agents": sorted(info["agents"], key=lambda a: -info["agents"][a])[:3],
            "games_total": len(info["games"]), "games": rows,
            "avg_impact": round(sum(r["impact"] for r in rows) / len(rows), 1) if rows else 0,
            "by_map": sorted([{"map": m, "impact": round(sum(v) / len(v), 1), "n": len(v)} for m, v in by_map.items()],
                             key=lambda x: -x["impact"]),
            "mistake_types": [{"tag": t, "label": TAG_LABELS.get(t, t), "n": n} for t, n in tags.most_common(5) if t != "traded"],
            "death_zones": [{"zone": z, "n": n} for z, n in zones.most_common(5)]}


def search_players(q: str = "", limit: int = 30) -> list:
    ps = list(store.index()["players"].values())
    if q:
        ql = q.lower()
        ps = [p for p in ps if ql in p["name"].lower() or ql in (p["team_name"] or "").lower()]
    ps.sort(key=lambda p: (p["last"], len(p["games"])), reverse=True)
    return [{k: p[k] for k in ("id", "name", "team", "team_name", "last")}
            | {"games": len(p["games"]), "agents": sorted(p["agents"], key=lambda a: -p["agents"][a])[:2]}
            for p in ps[:limit]]
