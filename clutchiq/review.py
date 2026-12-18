"""Chess-style post-match review for one VALORANT map.

For every kill, plant and defuse we compute the win-probability swing it
caused (WPA, "win probability added"), then grade it like a chess engine:
Brilliant / Great / Good for positive swings and Inaccuracy / Mistake /
Blunder for the players whose deaths cost their team the most.
"""
from __future__ import annotations

from collections import defaultdict

from . import winprob

TRADE_WINDOW = 5.0  # seconds: a death avenged within this window counts as traded

GRADES_GOOD = [(0.35, "brilliant"), (0.20, "great"), (0.10, "good")]
GRADES_BAD = [(0.35, "blunder"), (0.20, "mistake"), (0.10, "inaccuracy")]


def buy_type(rnd, team_id) -> str:
    n = rnd["n"] or 0
    if n in (1, 13):
        return "pistol"
    ps = [p for p in rnd["players"].values() if p["team"] == team_id]
    if not ps:
        return "unknown"
    avg = sum(p["loadout"] or 0 for p in ps) / len(ps)
    if avg < 1500:
        return "eco"
    if avg < 3700:
        return "force"
    return "full"


def _grade(delta, bad=False):
    table = GRADES_BAD if bad else GRADES_GOOD
    for thr, name in table:
        if abs(delta) >= thr:
            return name
    return None


def review_round(rnd, map_name):
    """Return attacker win probability after every event plus per-event WPA."""
    att = winprob.attacker_team(rnd)
    states = list(winprob.round_states(rnd, map_name))
    feats = [f for _, f in states if f is not None]
    probs = list(winprob.predict(feats)) if feats else []
    wp_after = {}
    it = iter(probs)
    for idx, f in states:
        wp_after[idx] = 0.0 if f is None else float(next(it))
    won_by_att = rnd["winner"] == att
    # state after explode -> 1.0 for attackers
    for i, ev in enumerate(rnd["events"]):
        if ev["type"] == "explode":
            wp_after[i] = 1.0
    start = wp_after.get(-1, 0.5)
    prev = start
    timeline = [{"t": 0.0, "wp_att": round(start, 4), "label": "Round start"}]
    events = []
    team_of = {pid: p["team"] for pid, p in rnd["players"].items()}
    deaths_t = {}
    for i, ev in enumerate(rnd["events"]):
        cur = wp_after.get(i, prev)
        d_att = cur - prev
        e = dict(ev)
        e["wp_att_before"], e["wp_att_after"] = round(prev, 4), round(cur, 4)
        if ev["type"] == "kill":
            v_team = team_of.get(ev["victim"])
            sign = 1 if v_team != att else -1  # victim is defender -> attackers gain
            # swing from the victim's team perspective (negative = bad for them)
            e["swing_victim_team"] = round(-sign * d_att, 4)
            e["swing_killer_team"] = round(sign * d_att, 4) if ev.get("killer") else None
            deaths_t[ev["victim"]] = (ev["t"], ev.get("killer"))
        elif ev["type"] in ("plant", "defuse"):
            p_team = team_of.get(ev.get("player"))
            e["swing_actor_team"] = round(d_att if p_team == att else -d_att, 4)
        events.append(e)
        timeline.append({"t": ev["t"], "wp_att": round(cur, 4), "label": ev["type"]})
        prev = cur
    end = 1.0 if won_by_att else 0.0
    timeline.append({"t": rnd.get("duration") or (timeline[-1]["t"] + 1), "wp_att": end, "label": "Round end"})

    # trades: victim's death avenged quickly by a teammate killing the killer
    for e in events:
        if e["type"] != "kill" or not e.get("killer"):
            continue
        k = e["killer"]
        if k in deaths_t:
            t_k, avenger = deaths_t[k]
            if 0 <= t_k - e["t"] <= TRADE_WINDOW and avenger and team_of.get(avenger) == team_of.get(e["victim"]):
                e["traded"] = True
    # grades
    first_kill_done = False
    for e in events:
        if e["type"] == "kill":
            if not first_kill_done and e.get("killer"):
                e["opening"] = True
                first_kill_done = True
            sv = e["swing_victim_team"]
            blame = sv * (0.5 if e.get("traded") else 1.0)
            e["death_grade"] = _grade(blame, bad=True) if blame < 0 else None
            if e.get("killer") and e.get("swing_killer_team") is not None:
                e["kill_grade"] = _grade(e["swing_killer_team"]) if e["swing_killer_team"] > 0 else None
        elif e["type"] in ("plant", "defuse"):
            e["grade"] = _grade(e["swing_actor_team"]) if e["swing_actor_team"] > 0 else None
    max_wp = max(x["wp_att"] for x in timeline[:-1])
    min_wp = min(x["wp_att"] for x in timeline[:-1])
    key = max(events, key=lambda e: abs(e["wp_att_after"] - e["wp_att_before"]), default=None)
    return {
        "attacker": att, "start_wp_att": round(start, 4), "max_wp_att": round(max_wp, 4),
        "min_wp_att": round(min_wp, 4), "timeline": timeline, "events": events,
        "key_event": events.index(key) if key else None,
    }


def _clutch(rnd, rv):
    """Detect a 1vN situation: last alive player of the eventual winner."""
    alive = {pid: True for pid in rnd["players"]}
    team_of = {pid: p["team"] for pid, p in rnd["players"].items()}
    best = None
    for e in rv["events"]:
        if e["type"] == "kill":
            alive[e["victim"]] = False
            for tid in set(team_of.values()):
                mine = [p for p, ok in alive.items() if ok and team_of[p] == tid]
                opp = [p for p, ok in alive.items() if ok and team_of[p] != tid]
                if len(mine) == 1 and len(opp) >= 1 and best is None:
                    best = (mine[0], tid, len(opp))
    if best and best[1] == rnd["winner"]:
        return {"player": best[0], "team": best[1], "vs": best[2]}
    return None


_RV_CACHE: dict = {}


def review_game(series, game, focus_team=None):
    """Cached: reviewing a map is deterministic, so keep results for repeated views/scouting."""
    key = (series["series_id"], game["game_id"], focus_team if focus_team in game["teams"] else None)
    hit = _RV_CACHE.get(key)
    if hit is None:
        if len(_RV_CACHE) > 1500:
            _RV_CACHE.clear()
        hit = _RV_CACHE[key] = _review_game(series, game, focus_team)
    return hit


def _review_game(series, game, focus_team=None):
    winprob.load()
    teams = game["teams"]
    if focus_team is None or focus_team not in teams:
        focus_team = next(iter(teams))
    opp = next((t for t in teams if t != focus_team), None)
    rounds_out = []
    players = {}
    per_player = defaultdict(lambda: defaultdict(float))
    counts = defaultdict(lambda: defaultdict(int))
    zone_deaths = defaultdict(lambda: {"deaths": 0, "untraded": 0, "cost": 0.0})
    curve = []
    for rnd in game["rounds"]:
        rv = review_round(rnd, game["map"])
        att = rv["attacker"]
        to_focus = (lambda p: p) if att == focus_team else (lambda p: 1 - p)
        for pid, p in rnd["players"].items():
            players.setdefault(pid, {"name": p["name"], "team": p["team"], "agents": set()})
            players[pid]["agents"].add(p["agent"])
            per_player[pid]["rounds"] += 1
        for e in rv["events"]:
            if e["type"] == "kill":
                if e.get("killer") and e.get("swing_killer_team") is not None:
                    per_player[e["killer"]]["wpa"] += e["swing_killer_team"]
                    per_player[e["killer"]]["kills"] += 1
                    if e.get("kill_grade"):
                        counts[e["killer"]][e["kill_grade"]] += 1
                    if e.get("opening"):
                        per_player[e["killer"]]["opening_kills"] += 1
                per_player[e["victim"]]["wpa"] += e["swing_victim_team"] * (0.5 if e.get("traded") else 1.0)
                per_player[e["victim"]]["deaths"] += 1
                if e.get("opening"):
                    per_player[e["victim"]]["opening_deaths"] += 1
                if e.get("death_grade"):
                    counts[e["victim"]][e["death_grade"]] += 1
                if rnd["players"].get(e["victim"], {}).get("team") == focus_team:
                    z = zone_deaths[e.get("vzone") or "Unknown"]
                    z["deaths"] += 1
                    z["untraded"] += 0 if e.get("traded") else 1
                    z["cost"] += e["swing_victim_team"]
            elif e["type"] in ("plant", "defuse"):
                per_player[e["player"]]["wpa"] += e["swing_actor_team"]
                if e.get("grade"):
                    counts[e["player"]][e["grade"]] += 1
        clutch = _clutch(rnd, rv)
        if clutch:
            per_player[clutch["player"]]["clutches"] += 1
        start_f = to_focus(rv["start_wp_att"])
        best_f = max(to_focus(rv["max_wp_att"]), to_focus(rv["min_wp_att"]))
        worst_f = min(to_focus(rv["max_wp_att"]), to_focus(rv["min_wp_att"]))
        won = rnd["winner"] == focus_team
        tag = None
        if not won and best_f >= 0.85:
            tag = "thrown"       # had a winning position and lost it
        elif won and worst_f <= 0.15:
            tag = "comeback"
        elif won and start_f <= 0.25:
            tag = "upset"
        plant = next((e for e in rnd["events"] if e["type"] == "plant"), None)
        rounds_out.append({
            "n": rnd["n"], "side": rnd["sides"].get(focus_team), "won": won,
            "win_type": rnd.get("win_type"), "score": rnd["score"],
            "buy": {focus_team: buy_type(rnd, focus_team), opp: buy_type(rnd, opp)},
            "econ": rnd["econ"], "start_wp": round(start_f, 3), "best_wp": round(best_f, 3),
            "worst_wp": round(worst_f, 3), "tag": tag, "site": plant["site"] if plant else None,
            "clutch": clutch, "attacker": att, "review": rv, "players": rnd["players"],
            "duration": rnd.get("duration"),
            "tracks": rnd.get("tracks", {}), "util": rnd.get("util", []), "spike": rnd.get("spike", []),
        })
        curve.append(round(start_f, 3))

    player_rows = []
    for pid, info in players.items():
        st = per_player[pid]
        r = max(st["rounds"], 1)
        c = counts[pid]
        # "accuracy" in the chess.com spirit: 100 minus weighted mistakes per round, plus impact
        penalty = (c["blunder"] * 3 + c["mistake"] * 1.5 + c["inaccuracy"] * 0.5) / r * 100 / 3
        impact = st["wpa"] / r * 100
        player_rows.append({
            "id": pid, "name": info["name"], "team": info["team"],
            "agents": sorted(a for a in info["agents"] if a),
            "rounds": int(st["rounds"]), "kills": int(st["kills"]), "deaths": int(st["deaths"]),
            "opening_kills": int(st["opening_kills"]), "opening_deaths": int(st["opening_deaths"]),
            "clutches": int(st["clutches"]), "wpa": round(st["wpa"], 3),
            "impact": round(impact, 1),
            "accuracy": round(max(0.0, min(100.0, 100 - penalty + impact)), 1),
            "grades": {g: int(c[g]) for g in ("brilliant", "great", "good", "inaccuracy", "mistake", "blunder")},
        })
    player_rows.sort(key=lambda p: (p["team"] != focus_team, -p["wpa"]))

    insights = _insights(rounds_out, player_rows, zone_deaths, focus_team, opp, teams)
    return {
        "series_id": series["series_id"], "event": series["event"], "date": series["date"],
        "game_id": game["game_id"], "map": game["map"], "teams": teams, "focus": focus_team,
        "opponent": opp, "winner": game["winner"],
        "final_score": _final_score(game),
        "rounds": rounds_out, "players": player_rows, "insights": insights,
        "zones": sorted(
            [{"zone": z, **v, "cost": round(v["cost"], 3)} for z, v in zone_deaths.items()],
            key=lambda z: z["cost"],
        ),
    }


def _final_score(game):
    score = {t: 0 for t in game["teams"]}
    for r in game["rounds"]:
        if r["winner"] in score:
            score[r["winner"]] += 1
    return score


def _insights(rounds, players, zones, focus, opp, names):
    """Plain-language 'where it went wrong / what to improve' notes for the coach."""
    out = []
    fn = names.get(focus, "Your team")
    thrown = [r for r in rounds if r["tag"] == "thrown"]
    if thrown:
        worst = max(thrown, key=lambda r: r["best_wp"])
        out.append({
            "kind": "thrown", "severity": "high",
            "text": f"{fn} lost {len(thrown)} round(s) from a winning position. Worst: round {worst['n']} "
                    f"({worst['side']}), peak win chance {worst['best_wp']:.0%}. Review the post-plant / retake discipline.",
            "rounds": [r["n"] for r in thrown],
        })
    comebacks = [r for r in rounds if r["tag"] == "comeback"]
    if comebacks:
        out.append({
            "kind": "comeback", "severity": "good",
            "text": f"{fn} won {len(comebacks)} round(s) from a losing position (≤15%). Keep what worked there.",
            "rounds": [r["n"] for r in comebacks],
        })
    # opening duels
    ok = sum(p["opening_kills"] for p in players if p["team"] == focus)
    od = sum(p["opening_deaths"] for p in players if p["team"] == focus)
    if ok + od >= 6:
        rate = ok / (ok + od)
        sev = "high" if rate < 0.4 else ("good" if rate > 0.6 else "medium")
        worst_p = max((p for p in players if p["team"] == focus), key=lambda p: p["opening_deaths"] - p["opening_kills"])
        out.append({
            "kind": "openings", "severity": sev,
            "text": f"Opening duels: {ok} won / {od} lost ({rate:.0%}). "
                    + (f"{worst_p['name']} died first {worst_p['opening_deaths']} times; give them a safer first contact or a trade partner."
                       if worst_p["opening_deaths"] - worst_p["opening_kills"] >= 2 else ""),
        })
    # costly zones
    bad = [ (z, v) for z, v in zones.items() if v["untraded"] >= 3 ]
    bad.sort(key=lambda kv: kv[1]["cost"])
    for z, v in bad[:2]:
        out.append({
            "kind": "zone", "severity": "medium",
            "text": f"{v['untraded']} untraded deaths in {z} (cost ≈ {abs(v['cost']):.1f} rounds of win chance). "
                    f"Play it with a trade partner or utility first.",
        })
    # economy
    by_buy = {}
    for r in rounds:
        b = r["buy"].get(focus)
        by_buy.setdefault(b, [0, 0])
        by_buy[b][0] += r["won"]
        by_buy[b][1] += 1
    if by_buy.get("force", [0, 0])[1] >= 3:
        w, n = by_buy["force"]
        out.append({
            "kind": "economy", "severity": "medium" if w / n < 0.35 else "good",
            "text": f"Force buys: won {w}/{n}. " + ("Consider full saves to fix the economy for the next round." if w / n < 0.35 else "Your force buys are paying off."),
        })
    # sides
    for side in ("attacker", "defender"):
        rs = [r for r in rounds if r["side"] == side]
        if rs:
            w = sum(r["won"] for r in rs)
            exp = sum(r["start_wp"] for r in rs)
            diff = w - exp
            if abs(diff) >= 1.5:
                out.append({
                    "kind": "side", "severity": "good" if diff > 0 else "high",
                    "text": f"On {side} you won {w}/{len(rs)} rounds, {'+' if diff > 0 else ''}{diff:.1f} vs what the economy predicted. "
                            + ("Execution beat the odds." if diff > 0 else "Rounds were lost in execution, not in the buy phase."),
                })
    # best and weakest player
    mine = [p for p in players if p["team"] == focus]
    if mine:
        top = max(mine, key=lambda p: p["wpa"])
        low = min(mine, key=lambda p: p["wpa"])
        out.append({"kind": "mvp", "severity": "good",
                    "text": f"Highest impact: {top['name']} (+{top['wpa']:.2f} rounds of win chance, {top['grades']['brilliant']} brilliant plays)."})
        if low["wpa"] < -0.5:
            out.append({"kind": "player", "severity": "medium",
                        "text": f"Most costly: {low['name']} ({low['wpa']:.2f} rounds of win chance, {low['grades']['mistake'] + low['grades']['blunder']} mistakes/blunders). Watch their deaths in the round list."})
    return out
