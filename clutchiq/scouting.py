"""Opponent scouting: how does a team play a map, and how do we beat it?"""
from __future__ import annotations

from functools import lru_cache

from collections import Counter, defaultdict

from . import store, winprob
from .engine import review


def _pct(a, b):
    return round(a / b, 3) if b else None


SMALL_SAMPLE_GAMES = 3  # fewer maps than this: the report is a hint, not a habit
MAX_PLAYER_ROUNDS = 20  # a player needs this many rounds to be listed (or half of the rounds analysed, if fewer)


def min_player_rounds(players: dict) -> int:
    """Rounds a player needs to appear in the Players table.

    A fixed 20 hid everyone for a team with one short map (1UP Esports on Bind showed an empty table),
    so the threshold is half of the rounds analysed for the team, capped at 20 and at least 1.
    """
    most = max((st["rounds"] for st in players.values()), default=0)
    return max(1, min(MAX_PLAYER_ROUNDS, (most + 1) // 2))


@lru_cache(maxsize=128)
def scout(team_id: str, map_name: str | None = None, limit: int = 30, exclude_series: str | None = None):
    winprob.load()
    games = store.team_games(team_id, map_name, limit, exclude_series)
    if not games:
        return {"team": team_id, "games": 0}
    name = store.index()["teams"].get(team_id, {}).get("name", team_id)
    att = {"rounds": 0, "won": 0, "plants": Counter(), "plant_wins": Counter(), "plant_times": [],
           "pistol_sites": Counter(), "first_death_zone": Counter(), "first_kill_zone": Counter(),
           "opening_won": 0, "opening_total": 0}
    dfn = {"rounds": 0, "won": 0, "retake": Counter(), "retake_wins": Counter(),
           "first_kill_zone": Counter(), "first_death_zone": Counter(), "opening_won": 0, "opening_total": 0}
    econ = {"pistol_lost": 0, "force_after_pistol_loss": 0, "by_buy": defaultdict(lambda: [0, 0])}
    players = defaultdict(lambda: {"name": "", "agents": Counter(), "rounds": 0, "kills": 0, "deaths": 0,
                                   "ok": 0, "od": 0, "op_kills": 0, "wpa": 0.0, "clutches": 0, "zones": Counter()})
    comps = Counter()
    map_counts = Counter()
    results = []
    for sid, gid in games:
        s, g = store.get_game(sid, gid)
        map_counts[g["map"]] += 1
        rv = review.review_game(s, g, focus_team=team_id)
        opp = rv["opponent"]
        results.append({"series_id": sid, "game_id": gid, "date": s["date"], "map": g["map"],
                        "opponent": g["teams"].get(opp), "score": rv["final_score"], "won": g["winner"] == team_id})
        comp = None
        for p in rv["players"]:
            if p["team"] != team_id:
                continue
            st = players[p["id"]]
            st["name"] = p["name"]
            for a in p["agents"]:
                st["agents"][a] += 1
            for k_src, k_dst in (("rounds", "rounds"), ("kills", "kills"), ("deaths", "deaths"),
                                 ("opening_kills", "ok"), ("opening_deaths", "od"), ("clutches", "clutches")):
                st[k_dst] += p[k_src]
            st["wpa"] += p["wpa"]
        prev_pistol_lost = False
        for r in rv["rounds"]:
            side = r["side"]
            bucket = att if side == "attacker" else dfn
            bucket["rounds"] += 1
            bucket["won"] += r["won"]
            b = r["buy"].get(team_id)
            econ["by_buy"][b][0] += r["won"]
            econ["by_buy"][b][1] += 1
            if r["n"] in (1, 13):
                prev_pistol_lost = not r["won"]
                if prev_pistol_lost:
                    econ["pistol_lost"] += 1
            elif r["n"] in (2, 14) and prev_pistol_lost:
                if b in ("force", "full"):
                    econ["force_after_pistol_loss"] += 1
                prev_pistol_lost = False
            if comp is None:
                comp = tuple(sorted(p["agent"] for p in r["players"].values() if p["team"] == team_id and p["agent"]))
            evs = r["review"]["events"]
            kills = [e for e in evs if e["type"] == "kill" and e.get("killer")]
            if kills:
                first = kills[0]
                ours = r["players"].get(first["killer"], {}).get("team") == team_id
                bucket["opening_total"] += 1
                bucket["opening_won"] += ours
                if ours:
                    bucket["first_kill_zone"][first.get("kzone") or "?"] += 1
                else:
                    bucket["first_death_zone"][first.get("vzone") or "?"] += 1
            for e in evs:
                if e["type"] == "kill" and e.get("killer") in players and r["players"].get(e["killer"], {}).get("team") == team_id:
                    if e.get("weapon") == "operator":
                        players[e["killer"]]["op_kills"] += 1
                    if e.get("kzone"):
                        players[e["killer"]]["zones"][e["kzone"]] += 1
            site = r["site"]
            if site:
                if side == "attacker":
                    att["plants"][site] += 1
                    att["plant_wins"][site] += r["won"]
                    pt = next((e["t"] for e in evs if e["type"] == "plant"), None)
                    if pt:
                        att["plant_times"].append(pt)
                    if r["n"] in (1, 13):
                        att["pistol_sites"][site] += 1
                else:
                    dfn["retake"][site] += 1
                    dfn["retake_wins"][site] += r["won"]
        if comp and len(comp) == 5:
            comps[comp] += 1

    def zone_list(c, n=4):
        tot = sum(c.values())
        return [{"zone": z, "count": k, "share": _pct(k, tot)} for z, k in c.most_common(n) if z != "?"]

    plants_total = sum(att["plants"].values())
    report = {
        "team": team_id, "name": name, "map": map_name, "games": len(results),
        "record": {"won": sum(r["won"] for r in results), "lost": sum(not r["won"] for r in results)},
        "maps": dict(map_counts.most_common()),
        "results": results,
        "attack": {
            "round_win": _pct(att["won"], att["rounds"]), "rounds": att["rounds"],
            "plant_rate": _pct(plants_total, att["rounds"]),
            "sites": [{"site": s, "share": _pct(k, plants_total), "plants": k,
                       "post_plant_win": _pct(att["plant_wins"][s], k)} for s, k in att["plants"].most_common()],
            "avg_plant_time": round(sum(att["plant_times"]) / len(att["plant_times"]), 1) if att["plant_times"] else None,
            "pistol_sites": dict(att["pistol_sites"]),
            "opening_win": _pct(att["opening_won"], att["opening_total"]),
            "first_kill_zones": zone_list(att["first_kill_zone"]),
            "first_death_zones": zone_list(att["first_death_zone"]),
        },
        "defense": {
            "round_win": _pct(dfn["won"], dfn["rounds"]), "rounds": dfn["rounds"],
            "retakes": [{"site": s, "rounds": k, "retake_win": _pct(dfn["retake_wins"][s], k)}
                        for s, k in dfn["retake"].most_common()],
            "opening_win": _pct(dfn["opening_won"], dfn["opening_total"]),
            "first_kill_zones": zone_list(dfn["first_kill_zone"]),
            "first_death_zones": zone_list(dfn["first_death_zone"]),
        },
        "economy": {
            "pistol_lost": econ["pistol_lost"],
            "force_after_pistol_loss": _pct(econ["force_after_pistol_loss"], econ["pistol_lost"]),
            "by_buy": {b: {"won": w, "rounds": n, "win": _pct(w, n)} for b, (w, n) in econ["by_buy"].items() if b},
        },
        "comps": [{"agents": list(c), "games": k} for c, k in comps.most_common(3)],
        "players": sorted([
            {"id": pid, "name": st["name"], "agents": [a for a, _ in st["agents"].most_common(2)],
             "rounds": st["rounds"], "kpr": _pct(st["kills"], st["rounds"]),
             "opening_kills": st["ok"], "opening_deaths": st["od"],
             "opening_rate": _pct(st["ok"] + st["od"], st["rounds"]),
             "op_kills": st["op_kills"], "clutches": st["clutches"],
             "impact": round(st["wpa"] / max(st["rounds"], 1) * 100, 1),
             "fav_zones": [z for z, _ in st["zones"].most_common(2)]}
            for pid, st in players.items() if st["rounds"] >= min_player_rounds(players)
        ], key=lambda p: -p["impact"]),
        "small_sample": len(games) < SMALL_SAMPLE_GAMES,
    }
    report["game_plan"] = game_plan(report)
    return report


# The sentences of the counter-strategy notes. Each note keeps its template `key` and the already formatted
# `args`, so the assistant can write the same note in another language with the same numbers (v2/texts.py).
NOTES = {
    "lean_site": "{team} plants {site} in {share} of their planted rounds. "
                 "Lean an extra defender toward {site} and rotate early on {site} info.",
    "weak_post_plant": "Their post-plant on {site} converts only {post}. Retaking {site} with full utility is a good bet.",
    "attack_openings": "On attack they win most opening fights in {zone}. Don't take dry duels there; hold it with utility or a crossfire.",
    "weak_retake": "Their retake on {site} wins only {retake}. Target {site}: get the plant, then play the post-plant.",
    "defense_first_deaths": "Their defenders lose the first duel most often in {zone}. Hit that area early to start rounds 5v4.",
    "defense_first_kills": "Their defenders get opening picks in {zone}. Clear it with utility before peeking.",
    "force_after_pistol": "After losing a pistol round they force-buy {force} of the time. "
                          "Expect pressure in round 2: play close angles and buy armor.",
    "save_after_pistol": "After losing pistol they usually save. Round 2 is safe to play for info and to stack.",
    "operator": "{name} is their Operator threat ({kills} op kills, often in {zones}). Smoke or flash long sightlines before crossing.",
    "operator_no_zones": "{name} is their Operator threat ({kills} op kills, often in long angles). "
                         "Smoke or flash long sightlines before crossing.",
    "entry_wins": "{name} takes the first duel in {share} of rounds and wins {rate} of them. "
                  "Deny their first contact with utility and trade-ready setups.",
    "entry_loses": "{name} takes the first duel in {share} of rounds and wins {rate} of them. "
                   "They lose most of those duels: set up to punish the aggressive peek.",
}


def game_plan(r):
    """Turn tendencies into concrete counter-strategy notes (the 'engine line')."""
    plan = []
    a, d, e = r["attack"], r["defense"], r["economy"]

    def note(side, priority, key, **args):
        plan.append({"side": side, "priority": priority, "text": NOTES[key].format(**args), "key": key, "args": args})

    if a["sites"]:
        top = a["sites"][0]
        if top["share"] and top["share"] >= 0.5 and top["plants"] >= 5:
            note("defense", 1, "lean_site", team=r["name"], site=top["site"], share=f"{top['share']:.0%}")
        weakest = min((s for s in a["sites"] if s["plants"] >= 4), key=lambda s: s["post_plant_win"] or 0, default=None)
        if weakest and weakest["post_plant_win"] is not None and weakest["post_plant_win"] < 0.55:
            note("defense", 2, "weak_post_plant", site=weakest["site"], post=f"{weakest['post_plant_win']:.0%}")
    if a["first_kill_zones"]:
        note("defense", 2, "attack_openings", zone=a["first_kill_zones"][0]["zone"])
    if d["retakes"]:
        weak = min((s for s in d["retakes"] if s["rounds"] >= 4), key=lambda s: s["retake_win"] or 0, default=None)
        if weak and weak["retake_win"] is not None:
            note("attack", 1, "weak_retake", site=weak["site"], retake=f"{weak['retake_win']:.0%}")
    if d["first_death_zones"]:
        note("attack", 2, "defense_first_deaths", zone=d["first_death_zones"][0]["zone"])
    if d["first_kill_zones"]:
        note("attack", 3, "defense_first_kills", zone=d["first_kill_zones"][0]["zone"])
    if e["force_after_pistol_loss"] is not None and e["pistol_lost"] >= 3:
        if e["force_after_pistol_loss"] >= 0.6:
            note("both", 2, "force_after_pistol", force=f"{e['force_after_pistol_loss']:.0%}")
        elif e["force_after_pistol_loss"] <= 0.3:
            note("both", 3, "save_after_pistol")
    ops = [p for p in r["players"] if p["op_kills"] >= 8]
    for p in ops[:1]:
        if p["fav_zones"]:
            note("both", 2, "operator", name=p["name"], kills=p["op_kills"], zones=", ".join(p["fav_zones"]))
        else:
            note("both", 2, "operator_no_zones", name=p["name"], kills=p["op_kills"])
    entries = sorted(r["players"], key=lambda p: -(p["opening_rate"] or 0))
    if entries and entries[0]["opening_rate"] and entries[0]["opening_rate"] >= 0.25:
        p = entries[0]
        rate = p["opening_kills"] / max(p["opening_kills"] + p["opening_deaths"], 1)
        note("both", 2, "entry_wins" if rate >= 0.5 else "entry_loses", name=p["name"], share=f"{p['opening_rate']:.0%}", rate=f"{rate:.0%}")
    plan.sort(key=lambda x: x["priority"])
    return plan
