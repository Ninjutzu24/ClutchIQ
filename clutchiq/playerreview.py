"""Player-facing review: explain each important moment in plain language.

Pro players are not analysts. For every costly death and every big play we
rebuild the moment (who was alive, where everybody last stood, how far the
nearest teammate was, what the spike was doing) and write one sentence about
what happened plus one concrete thing to try next time.
"""
from __future__ import annotations

from functools import lru_cache

import math
from collections import Counter, defaultdict

from . import review, store, winprob

ISOLATED_M = 15.0   # metres: no teammate closer than this means nobody could trade you
NEAR_M = 20.0
KNOWN_WINDOW = 8.0  # seconds a "last known position" stays valid


def _mmss(t):
    left = max(0, 100 - t)
    return f"{int(t)}s"


def positions_at(rnd, T):
    """Last known position of every player still alive at time T."""
    dead = {}
    for e in rnd["events"]:
        if e["type"] == "kill":
            dead.setdefault(e["victim"], e["t"])
    out = {}
    for pid, tr in rnd.get("tracks", {}).items():
        if dead.get(pid, 1e9) < T:
            continue
        last = None
        for t, x, y in tr:
            if t <= T + 0.05:
                last = (t, x, y)
            else:
                break
        if last and T - last[0] <= KNOWN_WINDOW:
            out[pid] = (last[1], last[2])
    return out


def _dist_m(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1]) / 100.0


def _alive_before(rnd, idx):
    alive = {pid: True for pid in rnd["players"]}
    for e in rnd["events"][:idx]:
        if e["type"] == "kill":
            alive[e["victim"]] = False
    return alive


def snapshot(rnd, idx):
    e = rnd["events"][idx]
    T = e["t"]
    pos = positions_at(rnd, T - 0.01)
    for key, pid in (("kpos", e.get("killer")), ("vpos", e.get("victim"))):
        if pid and e.get(key):
            pos[pid] = tuple(e[key])
    alive = _alive_before(rnd, idx)
    return [{"id": pid, "name": rnd["players"][pid]["name"], "team": rnd["players"][pid]["team"],
             "x": xy[0], "y": xy[1], "role": "victim" if pid == e.get("victim") else "killer" if pid == e.get("killer") else None}
            for pid, xy in pos.items() if pid in rnd["players"] and alive.get(pid, False)]


def explain_death(rnd, idx, ev, second_person=True, team_names=None):
    """Plain-language explanation + tip for one death (ev is the reviewed event)."""
    P = rnd["players"]
    v, k = ev["victim"], ev.get("killer")
    vteam = P[v]["team"]
    alive = _alive_before(rnd, idx)
    us = sum(1 for p, ok in alive.items() if ok and P[p]["team"] == vteam)
    them = sum(1 for p, ok in alive.items() if ok and P[p]["team"] != vteam)
    planted = any(e["type"] == "plant" and e["t"] <= ev["t"] for e in rnd["events"])
    side = rnd["sides"].get(vteam)
    pos = positions_at(rnd, ev["t"] - 0.01)
    vpos = tuple(ev["vpos"]) if ev.get("vpos") else pos.get(v)
    mates = [_dist_m(vpos, xy) for p, xy in pos.items() if p != v and P.get(p, {}).get("team") == vteam] if vpos else []
    nearest = min(mates) if mates else None
    foes_near = sum(1 for p, xy in pos.items() if P.get(p, {}).get("team") != vteam and vpos and _dist_m(vpos, xy) <= NEAR_M)
    kdist = _dist_m(vpos, ev["kpos"]) if vpos and ev.get("kpos") else None
    vw, kw = P[v].get("weapon"), (P.get(k) or {}).get("weapon")
    zone = ev.get("vzone") or "this area"
    before = ev["wp_att_before"] if side == "attacker" else 1 - ev["wp_att_before"]
    after = ev["wp_att_after"] if side == "attacker" else 1 - ev["wp_att_after"]

    vn = P[v]["name"]
    you, your, Your = ("you", "your", "Your") if second_person else (vn, f"{vn}'s", f"{vn}'s")
    facts = [f"It was {us}v{them}" + (" with the spike planted" if planted else "") + "."]
    if k:
        facts.append(f"{P[k]['name']} killed {you} with a {ev.get('weapon') or kw or 'weapon'}"
                     + (f" from {kdist:.0f} m" if kdist else "") + ".")
    if nearest is not None:
        facts.append(f"{Your} closest teammate was {nearest:.0f} m away" + (f" — too far to trade {you}." if nearest > ISOLATED_M else "."))
    elif us > 1:
        facts.append(f"None of {your} teammates had been seen nearby in the last few seconds.")
    if ev.get("traded"):
        facts.append(f"A teammate traded {you} within 5 seconds.")
    tn = (team_names or {}).get(vteam)
    facts.append(f"{'Your team' if second_person else (tn or 'The team')}'s chance to win the round went {before:.0%} → {after:.0%}." if (second_person or not tn)
                 else f"{tn}'s chance to win the round went {before:.0%} → {after:.0%}.")

    # one concrete thing to try (first rule that matches)
    tip, tag = None, None
    isolated = (nearest is None and us > 1) or (nearest is not None and nearest > ISOLATED_M)
    if ev.get("traded"):
        tip, tag = "Good spacing: you were traded. Keep playing this close to your partner.", "traded"
    elif us == 1 and them >= 2:
        tip, tag = (f"Last alive vs {them}: take fights one at a time — use the spike/time to force them to come to you, "
                    "and reposition after every kill."), "clutch_lost"
    elif ev.get("opening") and isolated:
        tip, tag = "First fight of the round with no trade partner. Peek together (teammate within ~10 m) or use utility before taking the duel.", "dry_entry"
    elif planted and side == "attacker" and us >= them:
        tip, tag = "Post-plant with the advantage: the clock works for you. Hold a safe angle and let them come to you instead of taking the duel.", "postplant_peek"
    elif us > them and isolated:
        tip, tag = "You were a player up but fought alone. With the numbers advantage, group up and trade together.", "advantage_wasted"
    elif foes_near >= 2:
        tip, tag = f"You were fighting {foes_near} enemies at once in {zone}. Fall back to a teammate or isolate one duel with utility.", "outnumbered"
    elif isolated:
        tip, tag = f"You were isolated in {zone}. Stay within trade distance or rotate earlier.", "isolated"
    elif vw and kw and _cheap(vw) and not _cheap(kw) and kdist and kdist > 15:
        tip, tag = f"{vw.title()} vs {kw.title()} at {kdist:.0f} m: on a light buy, play close angles where your gun can win.", "range_eco"
    else:
        tip, tag = "Clean duel lost. Check the crosshair placement and the angle you held in the VOD.", "duel"
    return {"facts": " ".join(facts), "tip": tip, "tag": tag, "nearest_m": nearest, "us": us, "them": them,
            "planted": planted, "isolated": isolated}


def _cheap(w):
    from .parse_val import WEAPON_PRICE
    return WEAPON_PRICE.get(w, 0) < 2000


def explain_kill(rnd, idx, ev):
    P = rnd["players"]
    k = ev["killer"]
    kteam = P[k]["team"]
    alive = _alive_before(rnd, idx)
    us = sum(1 for p, ok in alive.items() if ok and P[p]["team"] == kteam)
    them = sum(1 for p, ok in alive.items() if ok and P[p]["team"] != kteam)
    side = rnd["sides"].get(kteam)
    before = ev["wp_att_before"] if side == "attacker" else 1 - ev["wp_att_before"]
    after = ev["wp_att_after"] if side == "attacker" else 1 - ev["wp_att_after"]
    planted = any(e["type"] == "plant" and e["t"] <= ev["t"] for e in rnd["events"])
    what = "Opening kill" if ev.get("opening") else ("Clutch kill" if us == 1 else "Kill")
    if us == 1:
        tip = f"Clutch situation (1v{them}): you isolated a single duel instead of fighting everyone at once."
    elif ev.get("opening"):
        tip = "Strong first contact: the round started 5v4 for your team. This is the duel to keep taking."
    elif us < them:
        tip = "You turned a disadvantage around by winning this duel. It was a high-value fight."
    elif planted and side == "attacker":
        tip = "Good post-plant: you held a position and let them come into your crosshair."
    elif planted and side == "defender":
        tip = "Retake kill: you opened the site for your team to reach the spike."
    else:
        tip = "You converted the advantage by winning this duel."
    return {"facts": f"{what} on {P[ev['victim']]['name']} in {ev.get('vzone') or 'the site'} while {us}v{them}"
                     f"{' after the plant' if planted else ''}. Your team's win chance went {before:.0%} → {after:.0%}.",
            "tip": tip}


@lru_cache(maxsize=128)
def player_review(series_id, game_id, player_id):
    s, g = store.get_game(series_id, game_id)
    team = None
    for r in g["rounds"]:
        if player_id in r["players"]:
            team = r["players"][player_id]["team"]
            break
    if team is None:
        raise KeyError(player_id)
    rv = review.review_game(s, g, focus_team=team)
    name = next(p["name"] for p in rv["players"] if p["id"] == player_id)
    bad, good = [], []
    tags = Counter()
    zones = Counter()
    deaths = opens_lost = isolated = 0
    for ri, (rraw, rr) in enumerate(zip(g["rounds"], rv["rounds"])):
        for ei, ev in enumerate(rr["review"]["events"]):
            if ev["type"] != "kill":
                continue
            if ev["victim"] == player_id:
                deaths += 1
                ex = explain_death(rraw, ei, ev)
                tags[ex["tag"]] += 1
                isolated += ex["isolated"]
                if ev.get("opening"):
                    opens_lost += 1
                if not ev.get("traded"):
                    zones[ev.get("vzone") or "?"] += 1
                cost = ev["swing_victim_team"] * (0.5 if ev.get("traded") else 1)
                bad.append({"round": rr["n"], "ri": ri, "ei": ei, "t": ev["t"], "zone": ev.get("vzone"),
                            "swing": round(cost, 3), "grade": ev.get("death_grade"), **ex,
                            "snapshot": snapshot(rraw, ei), "won_round": rr["won"]})
            elif ev.get("killer") == player_id and ev.get("swing_killer_team") is not None:
                ex = explain_kill(rraw, ei, ev)
                good.append({"round": rr["n"], "ri": ri, "ei": ei, "t": ev["t"], "zone": ev.get("vzone"),
                             "swing": round(ev["swing_killer_team"], 3), "grade": ev.get("kill_grade"), **ex,
                             "snapshot": snapshot(rraw, ei)})
    bad.sort(key=lambda x: x["swing"])
    good.sort(key=lambda x: -x["swing"])
    row = next(p for p in rv["players"] if p["id"] == player_id)
    patterns = []
    if deaths:
        if isolated / deaths >= 0.4:
            patterns.append(f"{isolated} of your {deaths} deaths ({isolated / deaths:.0%}) happened with no teammate within {ISOLATED_M:.0f} m. Playing closer to a trade partner is your biggest quick win.")
        z, n = zones.most_common(1)[0]
        if n >= 3 and z != "?":
            patterns.append(f"You died {n} times untraded in {z}. Change how you take or hold that area (utility first, different angle, or a partner).")
        if opens_lost >= 3:
            patterns.append(f"You died first in the round {opens_lost} times. Your team started those rounds 4v5.")
        if tags["postplant_peek"] >= 2:
            patterns.append(f"{tags['postplant_peek']} deaths came from taking duels after the plant while ahead. Let the timer work.")
        if tags["advantage_wasted"] >= 2:
            patterns.append(f"{tags['advantage_wasted']} times you died alone while your team had the numbers advantage.")
    if not patterns:
        patterns.append("No repeated pattern in your deaths on this map. Focus on the individual moments below.")
    return {
        "series_id": series_id, "game_id": game_id, "map": g["map"], "player": player_id, "name": name,
        "team": team, "teams": rv["teams"], "event": s["event"], "date": s["date"],
        "rating": rating(row["impact"]), "row": row, "patterns": patterns, "won": g["winner"] == team,
        "mistakes": bad[:5], "best": good[:3], "deaths": deaths,
    }


def rating(impact_pp):
    for thr, letter in ((6, "A+"), (3, "A"), (1, "B"), (-1, "C"), (-4, "D")):
        if impact_pp >= thr:
            return letter
    return "F"


@lru_cache(maxsize=128)
def player_profile(player_id, limit=12):
    """Patterns for one player across their recent maps (career view)."""
    info = store.index()["players"].get(player_id)
    if not info:
        raise KeyError(player_id)
    rows, tags, zones, maps, pats = [], Counter(), Counter(), defaultdict(list), Counter()
    for sid, gid, mp, date in info["games"][:limit]:
        pr = player_review(sid, gid, player_id)
        rows.append({"series_id": sid, "game_id": gid, "map": mp, "date": date, "rating": pr["rating"],
                     "impact": pr["row"]["impact"], "kills": pr["row"]["kills"], "deaths": pr["row"]["deaths"],
                     "won": pr["won"], "team": pr["team"],
                     "opp": next(v for k, v in pr["teams"].items() if k != pr["team"])})
        maps[mp].append(pr["row"]["impact"])
        for m in pr["mistakes"]:
            tags[m["tag"]] += 1
            if m.get("zone"):
                zones[m["zone"]] += 1
    labels = {"dry_entry": "First fight with no trade partner", "isolated": "Isolated, no teammate in trade range",
              "postplant_peek": "Taking duels after the plant while ahead", "advantage_wasted": "Dying alone with the numbers advantage",
              "outnumbered": "Fighting 2+ enemies at once", "range_eco": "Long-range duels on a light buy",
              "clutch_lost": "Lost clutch situations", "duel": "Clean duels lost", "traded": "Traded deaths (fine)"}
    return {"player": player_id, "name": info["name"], "team": info["team"], "team_name": info["team_name"],
            "agents": sorted(info["agents"], key=lambda a: -info["agents"][a])[:3],
            "games_total": len(info["games"]), "games": rows,
            "avg_impact": round(sum(r["impact"] for r in rows) / len(rows), 1) if rows else 0,
            "by_map": sorted([{"map": m, "impact": round(sum(v) / len(v), 1), "n": len(v)} for m, v in maps.items()], key=lambda x: -x["impact"]),
            "mistake_types": [{"tag": t, "label": labels.get(t, t), "n": n} for t, n in tags.most_common(5) if t != "traded"],
            "death_zones": [{"zone": z, "n": n} for z, n in zones.most_common(5)]}


def search_players(q="", limit=30):
    ps = list(store.index()["players"].values())
    if q:
        ql = q.lower()
        ps = [p for p in ps if ql in p["name"].lower() or ql in (p["team_name"] or "").lower()]
    ps.sort(key=lambda p: (p["last"], len(p["games"])), reverse=True)
    return [{k: p[k] for k in ("id", "name", "team", "team_name", "last")} | {"games": len(p["games"]),
             "agents": sorted(p["agents"], key=lambda a: -p["agents"][a])[:2]} for p in ps[:limit]]
