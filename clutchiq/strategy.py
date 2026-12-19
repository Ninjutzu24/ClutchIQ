"""Strategy Lab: what works for a team, and what should work against a given opponent.

Everything is counted from real rounds, and every number carries its sample size,
so a coach can tell a habit from a coincidence.
"""
from __future__ import annotations

from functools import lru_cache

from collections import defaultdict

from . import comps, scouting, store, winprob
from .engine import review

MIN_N = 4


def _rate(w, n):
    return round(w / n, 3) if n else None


@lru_cache(maxsize=128)
def team_strategies(team_id, map_name, limit=30):
    winprob.load()
    games = store.team_games(team_id, map_name, limit)
    agg = {
        "att_site": defaultdict(lambda: [0, 0]), "att_noplant": [0, 0],
        "def_retake": defaultdict(lambda: [0, 0]), "def_hold": [0, 0],
        "open_zone_att": defaultdict(lambda: [0, 0]), "open_zone_def": defaultdict(lambda: [0, 0]),
        "open_won": {"attacker": [0, 0], "defender": [0, 0]}, "open_lost": {"attacker": [0, 0], "defender": [0, 0]},
        "buy": defaultdict(lambda: [0, 0]), "pistol": defaultdict(lambda: [0, 0]),
    }
    for sid, gid in games:
        s, g = store.get_game(sid, gid)
        rv = review.review_game(s, g, focus_team=team_id)
        for r in rv["rounds"]:
            side, won = r["side"], int(r["won"])
            b = r["buy"].get(team_id)
            agg["buy"][b][0] += won
            agg["buy"][b][1] += 1
            if r["n"] in (1, 13):
                agg["pistol"][side][0] += won
                agg["pistol"][side][1] += 1
            if side == "attacker":
                if r["site"]:
                    agg["att_site"][r["site"]][0] += won
                    agg["att_site"][r["site"]][1] += 1
                else:
                    agg["att_noplant"][0] += won
                    agg["att_noplant"][1] += 1
            else:
                if r["site"]:
                    agg["def_retake"][r["site"]][0] += won
                    agg["def_retake"][r["site"]][1] += 1
                else:
                    agg["def_hold"][0] += won
                    agg["def_hold"][1] += 1
            first = next((e for e in r["review"]["events"] if e["type"] == "kill" and e.get("killer")), None)
            if first:
                ours = r["players"].get(first["killer"], {}).get("team") == team_id
                bucket = agg["open_won" if ours else "open_lost"][side]
                bucket[0] += won
                bucket[1] += 1
                if ours:
                    z = first.get("vzone") or "?"
                    zz = agg["open_zone_att" if side == "attacker" else "open_zone_def"][z]
                    zz[0] += won
                    zz[1] += 1
    name = store.index()["teams"].get(team_id, {}).get("name", team_id)

    def rows(d):
        return sorted([{"key": k, "won": w, "n": n, "rate": _rate(w, n)} for k, (w, n) in d.items() if k and k != "?"],
                      key=lambda x: (-(x["n"] >= MIN_N), -(x["rate"] or 0)))

    out = {
        "team": team_id, "name": name, "map": map_name, "games": len(games),
        "attack_sites": rows(agg["att_site"]),
        "attack_no_plant": {"won": agg["att_noplant"][0], "n": agg["att_noplant"][1], "rate": _rate(*agg["att_noplant"])},
        "retakes": rows(agg["def_retake"]),
        "def_no_plant": {"won": agg["def_hold"][0], "n": agg["def_hold"][1], "rate": _rate(*agg["def_hold"])},
        "opening_zones_attack": rows(agg["open_zone_att"])[:6],
        "opening_zones_defense": rows(agg["open_zone_def"])[:6],
        "opening_value": {side: {"won_first": _rate(*agg["open_won"][side]), "n_won": agg["open_won"][side][1],
                                 "lost_first": _rate(*agg["open_lost"][side]), "n_lost": agg["open_lost"][side][1]}
                          for side in ("attacker", "defender")},
        "buy": rows(agg["buy"]),
        "pistol": {k: {"won": w, "n": n, "rate": _rate(w, n)} for k, (w, n) in agg["pistol"].items()},
    }
    out["works"], out["fails"] = _works_fails(out)
    return out


def _works_fails(t):
    works, fails = [], []
    for s in t["attack_sites"]:
        if s["n"] >= MIN_N:
            (works if s["rate"] >= 0.6 else fails if s["rate"] <= 0.4 else []).append(
                f"Attack: rounds where you plant {s['key']} → won {s['won']}/{s['n']} ({s['rate']:.0%}).")
    for s in t["retakes"]:
        if s["n"] >= MIN_N:
            (works if s["rate"] >= 0.45 else fails if (s["rate"] <= 0.35 and s["n"] >= 10) else []).append(
                f"Defense: retakes on {s['key']} → won {s['won']}/{s['n']} ({s['rate']:.0%}).")
    np_ = t["attack_no_plant"]
    if np_["n"] >= 8 and (np_["rate"] or 0) <= 0.15:
        fails.append(f"Attack rounds without a plant: you win only {np_['won']}/{np_['n']}. Commit to a site earlier and get the spike down.")
    for z in sorted(t["opening_zones_attack"], key=lambda z: -z["n"])[:3]:
        if z["n"] >= 5 and z["rate"] >= 0.7:
            works.append(f"Attack: when you get the first kill in {z['key']}, you win {z['rate']:.0%} of those rounds ({z['n']}).")
    for z in sorted(t["opening_zones_defense"], key=lambda z: -z["n"])[:3]:
        if z["n"] >= 5 and z["rate"] >= 0.75:
            works.append(f"Defense: first kills in {z['key']} win {z['rate']:.0%} of rounds ({z['n']}). Keep that setup.")
    for b in t["buy"]:
        if b["key"] == "pistol" and b["n"] >= 6:
            (works if b["rate"] >= 0.6 else fails if b["rate"] <= 0.35 else []).append(
                f"Pistol rounds: won {b['won']}/{b['n']} ({b['rate']:.0%}).")
        if b["key"] == "force" and b["n"] >= MIN_N:
            (works if b["rate"] >= 0.4 else fails if b["rate"] <= 0.25 else []).append(
                f"Force buys: won {b['won']}/{b['n']} ({b['rate']:.0%}).")
    ov = t["opening_value"]["attacker"]
    if ov["n_lost"] >= MIN_N and ov["lost_first"] is not None and ov["lost_first"] <= 0.25:
        fails.append(f"Attack: when you lose the first duel you win only {ov['lost_first']:.0%} of rounds ({ov['n_lost']}). Protect your entry.")
    return works, fails


def matchup(us, them, map_name, limit=30):
    """Our strategy profile vs their scouting profile on one map → recommended plan with expected odds."""
    ours = team_strategies(us, map_name, limit)
    theirs = scouting.scout(them, map_name, limit)
    their_retake = {s["site"]: s for s in theirs["defense"]["retakes"]}
    their_attack = {s["site"]: s for s in theirs["attack"]["sites"]}
    our_retake = {s["key"]: s for s in ours["retakes"]}
    attack_plan = []
    for s in ours["attack_sites"]:
        tr = their_retake.get(s["key"])
        if not tr or s["n"] < 2:
            continue
        # blend: our post-plant conversion and their retake failure, weighted by sample size
        n1, n2 = s["n"], tr["rounds"]
        est = (s["rate"] * n1 + (1 - (tr["retake_win"] or 0)) * n2) / (n1 + n2)
        attack_plan.append({"site": s["key"], "our_postplant": s["rate"], "our_n": n1,
                            "their_retake": tr["retake_win"], "their_n": n2, "expected": round(est, 3)})
    attack_plan.sort(key=lambda x: -x["expected"])
    defense_plan = []
    for site, a in their_attack.items():
        orr = our_retake.get(site)
        defense_plan.append({"site": site, "their_share": a["share"], "their_postplant": a["post_plant_win"],
                             "their_n": a["plants"], "our_retake": orr["rate"] if orr else None,
                             "our_n": orr["n"] if orr else 0})
    defense_plan.sort(key=lambda x: -(x["their_share"] or 0))
    calls = []
    if attack_plan:
        best = attack_plan[0]
        calls.append(f"Attack {best['site']}: you convert {best['our_postplant']:.0%} of your {best['site']} plants and "
                     f"{theirs['name']} retake {best['site']} only {best['their_retake']:.0%}. Expected round win ≈ {best['expected']:.0%}.")
        if len(attack_plan) > 1:
            worst = attack_plan[-1]
            calls.append(f"Avoid defaulting to {worst['site']} (≈ {worst['expected']:.0%}).")
    if defense_plan:
        top = defense_plan[0]
        line = f"Defend: {theirs['name']} go {top['site']} in {top['their_share']:.0%} of their plants."
        if top["our_retake"] is not None:
            line += f" Your {top['site']} retake wins {top['our_retake']:.0%} ({top['our_n']} rounds)"
            line += " — stack it or prepare the retake." if top["our_retake"] < 0.35 else " — you can play for the retake."
        calls.append(line)
    calls += [p["text"] for p in theirs["game_plan"][:3]]
    return {"us": ours, "them": {k: theirs[k] for k in ("team", "name", "games", "record", "attack", "defense", "economy", "players", "game_plan")},
            "attack_plan": attack_plan, "defense_plan": defense_plan, "calls": calls}


@lru_cache(maxsize=128)
def common_maps(us, them):
    """Maps where both teams have played, most data first."""
    def played(t):
        c = {}
        for sr in store.index()["series"]:
            for m in sr["maps"]:
                if t in m["teams"]:
                    c[m["map"]] = c.get(m["map"], 0) + 1
        return c
    a, b = played(us), played(them)
    return sorted([{"map": m, "us": a[m], "them": b[m]} for m in set(a) & set(b)], key=lambda x: -(min(x["us"], x["them"])))


def game_plan(us, them, map_name, limit=30):
    """A phase-by-phase plan for the next match: what to do in each situation, and why (with data)."""
    n_us, n_them = len(store.team_games(us, map_name, limit)), len(store.team_games(them, map_name, limit))
    if n_us == 0 or n_them == 0:
        idx = store.index()["teams"]
        return {"error": "no_data", "map": map_name, "us": {"id": us, "name": idx.get(us, {}).get("name", us), "games": n_us},
                "them": {"id": them, "name": idx.get(them, {}).get("name", them), "games": n_them}, "common_maps": common_maps(us, them)}
    return _game_plan(us, them, map_name, limit)


# The sentences of the game plan: a call (what to do) and a why (the data) per phase. Each phase keeps the template
# keys and the already formatted args, so the assistant can write it in another language with the same numbers
# (v2/texts.py).
PHASE_TEXT = {
    "pistol_defense": "Expect {them} to hit {site}. Put 3 on {site}, keep 2 for info elsewhere.",
    "pistol_defense_why": "{site} in {n} of their {total} planted pistol attacks.",
    "pistol_attack": "Hit {site} together and plant fast.",
    "pistol_attack_why": "Their {site} retake wins only {retake} ({n} rounds).",
    "anti_force": "Anti-force: buy armor, play close angles and stay together. Don't take long-range duels for free.",
    "anti_force_why": "They force-buy {force} of the time after losing a pistol.",
    "they_save": "They usually save: take map control and gather info, but don't over-commit utility.",
    "they_save_why": "They force only {force} of the time after losing a pistol.",
    "force_buy": "Force-buy: it pays off for you.",
    "full_save": "Save fully and come back with a full buy in round 3.",
    "force_why": "Your force buys win {won}/{n} ({rate}).",
    "default_site": "Default to {site} (expected round win ≈ {expected}).",
    "default_site_contest": "Default to {site} (expected round win ≈ {expected}). "
                            "Start rounds by contesting {zone}, where their defenders lose the first duel most.",
    "default_site_why": "You convert {post} of {site} plants; they retake {site} {retake}.",
    "clear_zone": "Clear {zone} with utility before anyone peeks it.",
    "clear_zone_why": "{n} of their opening picks on defense come from there.",
    "stack_site": "They go {site} in {share} of their plants: stack it and hold.",
    "light_site": "They go {site} in {share} of their plants: play it a bit lighter and retake with utility.",
    "post_plant_why": "Their post-plant on {site} wins {post}.",
    "post_plant_retake_why": "Their post-plant on {site} wins {post}; your retake there wins {retake}.",
    "no_dry_duels": "Don't take dry duels in {zone}: hold it with a crossfire or utility.",
    "no_dry_duels_why": "They win most opening fights there ({n}).",
    "late_hit": "They hit late: don't rotate on the first sound, wait for real info.",
    "fast_hit": "They hit fast: keep rotations short and utility ready early.",
    "plant_time_why": "Their average plant comes at {t}s.",
    "star": "{name} ({agents}) is their difference maker. Avoid their usual spots ({zones}) and always fight them with a trade partner.",
    "star_why": "Impact {impact} per round over {rounds} rounds.",
    "operator": "{name} is their Operator: smoke or flash their angles ({zones}) before crossing.",
    "operator_no_zones": "{name} is their Operator: smoke or flash their angles (long sightlines) before crossing.",
    "operator_why": "{kills} Operator kills.",
    "our_star": "Build rounds around {name}: give them the first duel with support.",
    "our_star_why": "Your highest impact on {map} ({impact} per round).",
}


@lru_cache(maxsize=128)
def _game_plan(us, them, map_name, limit=30):
    mu = matchup(us, them, map_name, limit)
    ours, th = mu["us"], mu["them"]
    us_sc = scouting.scout(us, map_name, limit)
    A, D, E = th["attack"], th["defense"], th["economy"]
    phases = []

    def add(phase, side, call, why, conf, **args):
        phases.append({"phase": phase, "side": side, "call": PHASE_TEXT[call].format(**args), "why": PHASE_TEXT[why].format(**args),
                       "confidence": conf, "keys": [call, why], "args": args})

    conf = lambda n: "high" if n >= 15 else "medium" if n >= 6 else "low"
    pct = lambda x: f"{x:.0%}"
    # pistols
    ps = A.get("pistol_sites") or {}
    if ps:
        site, n = max(ps.items(), key=lambda kv: kv[1])
        tot = sum(ps.values())
        add("Pistol round", "defense", "pistol_defense", "pistol_defense_why", conf(tot), them=them_name(th), site=site, n=n, total=tot)
    if mu["attack_plan"]:
        best = mu["attack_plan"][0]
        add("Pistol round", "attack", "pistol_attack", "pistol_attack_why", conf(best["their_n"]),
            site=best["site"], retake=pct(best["their_retake"]), n=best["their_n"])
    # round 2
    f = E.get("force_after_pistol_loss")
    if f is not None and E.get("pistol_lost", 0) >= 2:
        if f >= 0.5:
            add("Round 2 (you won pistol)", "both", "anti_force", "anti_force_why", conf(E["pistol_lost"]), force=pct(f))
        else:
            add("Round 2 (you won pistol)", "both", "they_save", "they_save_why", conf(E["pistol_lost"]), force=pct(f))
    force = next((b for b in ours["buy"] if b["key"] == "force"), None)
    if force and force["n"] >= 4:
        add("Round 2 (you lost pistol)", "both", "force_buy" if force["rate"] >= 0.35 else "full_save", "force_why", conf(force["n"]),
            won=force["won"], n=force["n"], rate=pct(force["rate"]))
    # gun rounds attack
    if mu["attack_plan"]:
        best = mu["attack_plan"][0]
        args = dict(site=best["site"], expected=pct(best["expected"]), post=pct(best["our_postplant"]), retake=pct(best["their_retake"]))
        if D["first_death_zones"]:
            args["zone"] = D["first_death_zones"][0]["zone"]
        add("Gun rounds", "attack", "default_site_contest" if "zone" in args else "default_site", "default_site_why",
            conf(min(best["our_n"], best["their_n"])), **args)
    if D["first_kill_zones"]:
        z = D["first_kill_zones"][0]
        add("Gun rounds", "attack", "clear_zone", "clear_zone_why", conf(z["count"]), zone=z["zone"], n=z["count"])
    # gun rounds defense
    if mu["defense_plan"]:
        top = mu["defense_plan"][0]
        retake = top["our_retake"]
        args = dict(site=top["site"], share=pct(top["their_share"]), post=pct(top["their_postplant"]))
        if retake is not None:
            args["retake"] = pct(retake)
        add("Gun rounds", "defense", "stack_site" if (retake is None or retake < 0.35) else "light_site",
            "post_plant_why" if retake is None else "post_plant_retake_why", conf(top["their_n"]), **args)
    if A["first_kill_zones"]:
        z = A["first_kill_zones"][0]
        add("Gun rounds", "defense", "no_dry_duels", "no_dry_duels_why", conf(z["count"]), zone=z["zone"], n=z["count"])
    if A.get("avg_plant_time"):
        t = A["avg_plant_time"]
        add("Gun rounds", "defense", "late_hit" if t > 55 else "fast_hit", "plant_time_why", "medium", t=f"{t:.0f}")
    # key players
    pl = th["players"]
    if pl:
        star = max(pl, key=lambda p: p["impact"])
        add("Key players", "both", "star", "star_why", conf(star["rounds"] // 10), name=star["name"], agents=", ".join(star["agents"]),
            zones=", ".join(star["fav_zones"]) or "—", impact=f"{star['impact']:+.1f}", rounds=star["rounds"])
        op = max(pl, key=lambda p: p["op_kills"])
        if op["op_kills"] >= 6:
            add("Key players", "both", "operator" if op["fav_zones"] else "operator_no_zones", "operator_why", conf(op["op_kills"]),
                name=op["name"], zones=", ".join(op["fav_zones"]), kills=op["op_kills"])
    if us_sc.get("players"):
        mine = max(us_sc["players"], key=lambda p: p["impact"])
        add("Your team", "both", "our_star", "our_star_why", "medium", name=mine["name"], map=map_name.title(), impact=f"{mine['impact']:+.1f}")
    return {"us": {"id": us, "name": ours["name"], "games": ours["games"]}, "them": {"id": them, "name": th["name"], "games": th["games"], "record": th["record"]},
            "map": map_name, "phases": phases, "attack_plan": mu["attack_plan"], "defense_plan": mu["defense_plan"],
            "works": ours["works"], "fails": ours["fails"], "their_players": th["players"][:6],
            "expected_comp": comps.expected_comp(us, them, map_name)}


def them_name(th):
    return th.get("name", "them")
