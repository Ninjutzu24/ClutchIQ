"""Ask ClutchIQ: the assistant for players and coaches.

Three engines, tried in order:
1. Anthropic API      (ANTHROPIC_API_KEY set)
2. Any OpenAI-compatible local/remote model, e.g. Ollama on this PC (free, offline):
   CLUTCHIQ_LLM_URL (default http://localhost:11434/v1) + CLUTCHIQ_LLM_MODEL (default qwen2.5:7b)
3. The built-in offline engine: intent detection in English and Romanian over the same
   analysis functions. It always works, without any model.
LLM engines answer through ClutchIQ's own analysis functions (tool use), so numbers come from the engine.
"""
from __future__ import annotations

import json
import os
import random
import re
import urllib.request

from . import playerreview, review, scouting, store, strategy

ANTHROPIC_MODEL = os.environ.get("CLUTCHIQ_ANTHROPIC_MODEL", "claude-sonnet-5-5")
LOCAL_URL = os.environ.get("CLUTCHIQ_LLM_URL", "http://localhost:11434/v1")
LOCAL_MODEL = os.environ.get("CLUTCHIQ_LLM_MODEL", "qwen2.5:7b")
MAPS = ("abyss", "ascent", "bind", "breeze", "corrode", "fracture", "haven", "icebox", "lotus", "pearl", "split", "sunset")

# ---------------------------------------------------------------- lookup helpers


def _team_id(name_or_id):
    if not name_or_id:
        return None
    teams = store.index()["teams"]
    if name_or_id in teams:
        return name_or_id
    q = str(name_or_id).lower().strip()
    best = [t for t in teams.values() if t["name"].lower() == q] or [t for t in teams.values() if q in t["name"].lower()]
    best.sort(key=lambda t: -t["games"])
    return best[0]["id"] if best else None


def _teams_in(msg):
    """Teams mentioned in the message, longest names first, without overlaps."""
    found, taken = [], msg
    for t in sorted(store.index()["teams"].values(), key=lambda t: (-len(t["name"]), -t["games"])):
        nm = re.sub(r"\s*\(\d+\)$", "", t["name"]).lower()
        if len(nm) < 2 or nm in ("gc",):
            continue
        if re.search(r"(?<![\w])" + re.escape(nm) + r"(?![\w])", taken):
            if t["id"] not in [f for f in found]:
                found.append(t["id"])
            taken = taken.replace(nm, " ")
    return found


def _player_in(msg, ctx):
    players = store.index()["players"]
    best = None
    for pid, p in players.items():
        n = p["name"].lower()
        if len(n) >= 3 and re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", msg):
            if best is None or len(p["games"]) > len(players[best]["games"]):
                best = pid
    return best


def _map_in(msg):
    return next((m for m in MAPS if m in msg), None)


def _map_stats(team_id):
    wins, games = {}, {}
    for s in store.index()["series"]:
        for m in s["maps"]:
            if team_id in m["teams"]:
                games[m["map"]] = games.get(m["map"], 0) + 1
                wins[m["map"]] = wins.get(m["map"], 0) + (m["winner"] == team_id)
    return {m: (wins[m], games[m]) for m in games}


# ---------------------------------------------------------------- tools (shared by LLMs and offline engine)


def tool_match_summary(series_id, game_id, team_id=None):
    s, g = store.get_game(series_id, game_id)
    rv = review.review_game(s, g, team_id)
    return {"map": rv["map"], "teams": rv["teams"], "score": rv["final_score"], "insights": [i["text"] for i in rv["insights"]],
            "players": [{k: p[k] for k in ("name", "team", "impact", "kills", "deaths", "opening_kills", "opening_deaths", "clutches")} for p in rv["players"]],
            "thrown_rounds": [r["n"] for r in rv["rounds"] if r["tag"] == "thrown"], "comebacks": [r["n"] for r in rv["rounds"] if r["tag"] == "comeback"]}


def tool_player_moments(series_id, game_id, player_id):
    pr = playerreview.player_review(series_id, game_id, player_id)
    strip = lambda m: {k: m[k] for k in ("round", "t", "zone", "swing", "facts", "tip") if k in m}
    return {"name": pr["name"], "rating": pr["rating"], "impact": pr["row"]["impact"], "patterns": pr["patterns"],
            "costly_moments": [strip(m) for m in pr["mistakes"]], "best_plays": [strip(m) for m in pr["best"]]}


def tool_explain_round(series_id, game_id, round_n, team_id=None):
    s, g = store.get_game(series_id, game_id)
    rv = review.review_game(s, g, team_id)
    idx = next((i for i, r in enumerate(rv["rounds"]) if r["n"] == int(round_n)), None)
    if idx is None:
        return {"error": f"round {round_n} not found"}
    r, raw = rv["rounds"][idx], g["rounds"][idx]
    lines = []
    for ei, e in enumerate(r["review"]["events"]):
        if e["type"] == "kill":
            ex = playerreview.explain_death(raw, ei, e, second_person=False, team_names=g["teams"])
            k = raw["players"].get(e.get("killer"), {}).get("name", "?")
            lines.append(f"{e['t']:.0f}s {k} killed {raw['players'][e['victim']]['name']} in {e.get('vzone')}: {ex['facts']}")
        elif e["type"] == "plant":
            lines.append(f"{e['t']:.0f}s spike planted on {e.get('site')}")
        elif e["type"] == "defuse":
            lines.append(f"{e['t']:.0f}s spike defused")
    return {"round": r["n"], "side": r["side"], "won": r["won"], "buy": r["buy"], "start_win_chance": r["start_wp"],
            "peak_win_chance": r["best_wp"], "tag": r["tag"], "timeline": lines}


def tool_scout(team, map_name=None):
    t = _team_id(team)
    if not t:
        return {"error": f"unknown team {team}"}
    rep = scouting.scout(t, map_name or None, 25)
    return {k: rep[k] for k in ("name", "map", "games", "record", "attack", "defense", "economy", "comps", "game_plan")} | {"players": rep["players"][:6]}


def tool_game_plan(us, them, map_name):
    a, b = _team_id(us), _team_id(them)
    if not a or not b:
        return {"error": "unknown team"}
    p = strategy.game_plan(a, b, map_name)
    if p.get("error"):
        return p
    return {"phases": p["phases"], "attack_plan": p["attack_plan"], "defense_plan": p["defense_plan"], "works": p["works"], "fails": p["fails"]}


def tool_map_pool(team):
    t = _team_id(team)
    if not t:
        return {"error": f"unknown team {team}"}
    st = _map_stats(t)
    return {"team": store.index()["teams"][t]["name"],
            "maps": sorted([{"map": m, "won": w, "played": n, "win_rate": round(w / n, 2)} for m, (w, n) in st.items()], key=lambda x: -x["played"])}


def tool_player_profile(player):
    pid = player if player in store.index()["players"] else _player_in(str(player).lower(), {})
    if not pid:
        return {"error": f"unknown player {player}"}
    return playerreview.player_profile(pid, 10)


def tool_find(name):
    """Resolve a team or player name to ids."""
    t = _team_id(name)
    p = _player_in(str(name).lower(), {})
    return {"team": store.index()["teams"].get(t) and {"id": t, "name": store.index()["teams"][t]["name"]},
            "player": p and {"id": p, "name": store.index()["players"][p]["name"], "team": store.index()["players"][p]["team_name"]}}


TOOLS = {
    "match_summary": (tool_match_summary, "Summary of one map: score, insights, player impact, thrown rounds.", {"series_id": "string", "game_id": "string", "team_id": "string"}),
    "player_moments": (tool_player_moments, "A player's costliest moments and best plays on one map, explained, with tips.", {"series_id": "string", "game_id": "string", "player_id": "string"}),
    "explain_round": (tool_explain_round, "Step-by-step explanation of one round.", {"series_id": "string", "game_id": "string", "round_n": "integer", "team_id": "string"}),
    "scout": (tool_scout, "Opponent tendencies and counter plan. team = name or id; map_name optional.", {"team": "string", "map_name": "string"}),
    "game_plan": (tool_game_plan, "Phase-by-phase plan (pistol, round 2, gun rounds, key players) for team `us` vs `them` on a map.", {"us": "string", "them": "string", "map_name": "string"}),
    "map_pool": (tool_map_pool, "A team's maps played and win rate per map (for picks and bans).", {"team": "string"}),
    "player_profile": (tool_player_profile, "A player's form and habits across recent maps. player = name or id.", {"player": "string"}),
    "find": (tool_find, "Resolve a team or player name.", {"name": "string"}),
}

SYSTEM = """You are ClutchIQ, the assistant coach inside a VALORANT analysis app used by professional players.
Answer in the SAME LANGUAGE as the user's message. Players are not analysts: short plain sentences, concrete
(round numbers, map zones, names), max ~170 words, finish with 1-3 actionable tips. Use tools to get numbers and only
quote numbers that tools returned. If a team or map is missing, make a sensible choice (most played map) and say so.
You may be friendly and a little funny, but stay useful. Screen context: {ctx}"""


def _post(url, body, headers, timeout=90):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _run_tool(name, args):
    try:
        return TOOLS[name][0](**(args or {}))
    except Exception as exc:
        return {"error": repr(exc)}


def _anthropic(message, ctx, history):
    key = os.environ["ANTHROPIC_API_KEY"]
    tools = [{"name": n, "description": d, "input_schema": {"type": "object", "properties": {k: {"type": t} for k, t in props.items()}}}
             for n, (_, d, props) in TOOLS.items()]
    msgs = [*(history or [])[-6:], {"role": "user", "content": message}]
    for _ in range(6):
        out = _post("https://api.anthropic.com/v1/messages", {"model": ANTHROPIC_MODEL, "max_tokens": 1000,
                    "system": SYSTEM.format(ctx=json.dumps(ctx)), "tools": tools, "messages": msgs},
                    {"x-api-key": key, "anthropic-version": "2023-06-01"})
        msgs.append({"role": "assistant", "content": out["content"]})
        uses = [b for b in out["content"] if b.get("type") == "tool_use"]
        if not uses:
            return "".join(b.get("text", "") for b in out["content"])
        msgs.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": u["id"],
                     "content": json.dumps(_run_tool(u["name"], u["input"]), default=str)[:12000]} for u in uses]})
    return None


def _local_available():
    try:
        urllib.request.urlopen(LOCAL_URL.rstrip("/") + "/models", timeout=1.5)
        return True
    except Exception:
        return False


def _openai_compatible(message, ctx, history):
    tools = [{"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object",
              "properties": {k: {"type": t} for k, t in props.items()}}}} for n, (_, d, props) in TOOLS.items()]
    msgs = [{"role": "system", "content": SYSTEM.format(ctx=json.dumps(ctx))}, *(history or [])[-6:], {"role": "user", "content": message}]
    headers = {"authorization": "Bearer " + os.environ.get("CLUTCHIQ_LLM_KEY", "ollama")}
    for _ in range(6):
        out = _post(LOCAL_URL.rstrip("/") + "/chat/completions", {"model": LOCAL_MODEL, "messages": msgs, "tools": tools, "temperature": 0.3}, headers, 180)
        m = out["choices"][0]["message"]
        calls = m.get("tool_calls") or []
        msgs.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": calls} if calls else {})})
        if not calls:
            return m.get("content")
        for c in calls:
            args = c["function"].get("arguments") or "{}"
            args = json.loads(args) if isinstance(args, str) else args
            msgs.append({"role": "tool", "tool_call_id": c.get("id", c["function"]["name"]), "name": c["function"]["name"],
                         "content": json.dumps(_run_tool(c["function"]["name"], args), default=str)[:12000]})
    return None


# ---------------------------------------------------------------- offline engine

RO_WORDS = r"\b(ce|cum|unde|de ce|echipa|echipei|harta|hărți|harti|jucator|jucător|poți|poti|putem|bate[mț]?|batem|împotriva|impotriva|greșit|gresit|ajut|ajuta|salut|buna|bună|mersi|merci|mulțumesc|multumesc|runda|rundă|meci|strategie|noi|să|sa|și|si|eu|vreau)\b"


def _lang(msg):
    return "ro" if len(re.findall(RO_WORDS, msg)) >= 2 or re.search(r"[ăâîșțş]", msg) else "en"


T = {
    "en": {"which_map": "Which map? For example: “How do we beat {t} on Lotus?”",
           "which_team": "Which team are you? Pick it in Matches or Strategy Lab, or write it: “We are Cloud9, how do we beat {t}?”",
           "beat_head": "**How to beat {t}**{m}", "maps_head": "**{t}'s map pool**", "ban": "Ban **{b}** (their best: {bw}/{bn} won). Pick **{p}** (their worst: {pw}/{pn}).",
           "plan_head": "**{a} vs {b} on {m}**", "why": "why", "you": "you", "general": "general", "player_head": "**{n}** ({t}): last {g} maps, average impact {i:+.1f} per round.",
           "dies": "Usually dies by: {x}.", "where": "Most deaths in: {x}.", "best_maps": "Best maps: {x}.", "hello": ["Hey! Ready to find some free rounds? 🔍", "Salut! What are we fixing today?", "Hi! Give me a match, a player or an opponent."],
           "thanks": ["Anytime. Now go win those 50/50s. 💪", "Glad to help!"],
           "joke": ["Why did the Sentinel bring a ladder? To hold a higher angle. 🪜", "My favourite agent? The one who trades their entry. 😉"],
           "help": "I can help with:\n• **Your mistakes**: open a player and ask “Where did I make mistakes?”\n• **A round**: “Explain round 16”\n• **A plan**: “How do we beat NRG on Lotus?” or “What should we do on pistol vs LOUD?”\n• **Picks & bans**: “Which map should we pick against G2?”\n• **A player**: “How does Xeppaa usually die?”\n• **Your habits**: “What works for us on Haven?”",
           "works": "**What works**", "fails": "**What doesn't**", "none": "Not enough data yet.", "round": "**Round {n}** ({s}, {r}). Win chance started at {a} and peaked at {b}.", "thrown": " This round was **thrown**: you were clearly winning and lost it.",
           "won": "won", "lost": "lost", "nomatch": "Open a match first, then ask me about its rounds.",
           "llm_hint": "\n\n_(Tip: for free-form questions in any language, run a local model with Ollama — see README.)_"},
    "ro": {"which_map": "Pe ce hartă? De exemplu: „Cum îi batem pe {t} pe Lotus?”",
           "which_team": "Ce echipă sunteți voi? Alege-o în Matches sau Strategy Lab, sau scrie: „Suntem Cloud9, cum îi batem pe {t}?”",
           "beat_head": "**Cum îi bați pe {t}**{m}", "maps_head": "**Hărțile lui {t}**", "ban": "Banează **{b}** (cea mai bună a lor: {bw}/{bn} câștigate). Alege **{p}** (cea mai slabă: {pw}/{pn}).",
           "plan_head": "**{a} vs {b} pe {m}**", "why": "de ce", "you": "voi", "general": "general", "player_head": "**{n}** ({t}): ultimele {g} hărți, impact mediu {i:+.1f} pe rundă.",
           "dies": "Moare de obicei: {x}.", "where": "Cele mai multe morți în: {x}.", "best_maps": "Cele mai bune hărți: {x}.", "hello": ["Salut! Hai să găsim runde câștigate gratis. 🔍", "Salut! Ce reparăm azi?", "Bună! Dă-mi un meci, un jucător sau un adversar."],
           "thanks": ["Oricând. Acum du-te și câștigă duelurile alea 50/50. 💪", "Cu plăcere!"],
           "joke": ["De ce a adus Sentinel-ul o scară? Ca să țină un unghi mai înalt. 🪜", "Agentul meu preferat? Cel care își tradează entry-ul. 😉"],
           "help": "Te pot ajuta cu:\n• **Greșelile tale**: deschide un jucător și întreabă „Unde am greșit?”\n• **O rundă**: „Explică runda 16”\n• **Un plan**: „Cum îi batem pe NRG pe Lotus?” sau „Ce facem pe pistol cu LOUD?”\n• **Pick & ban**: „Ce hartă alegem contra G2?”\n• **Un jucător**: „Cum moare de obicei Xeppaa?”\n• **Ce merge**: „Ce ne merge pe Haven?”",
           "works": "**Ce merge**", "fails": "**Ce nu merge**", "none": "Încă nu sunt destule date.", "round": "**Runda {n}** ({s}, {r}). Șansa de câștig a pornit de la {a} și a ajuns la maximum {b}.", "thrown": " Runda a fost **aruncată**: erați clar în avantaj și ați pierdut-o.",
           "won": "câștigată", "lost": "pierdută", "nomatch": "Deschide întâi un meci, apoi întreabă-mă despre runde.",
           "llm_hint": "\n\n_(Pentru întrebări libere în orice limbă, pornește un model local cu Ollama — vezi README.)_"},
}
PHASE_RO = {"Pistol round": "Runda de pistol", "Round 2 (you won pistol)": "Runda 2 (ați câștigat pistolul)", "Round 2 (you lost pistol)": "Runda 2 (ați pierdut pistolul)",
            "Gun rounds": "Runde cu arme", "Key players": "Jucători-cheie", "Your team": "Echipa voastră"}
SIDE_RO = {"attack": "atac", "defense": "apărare"}


def _fmt_phases(plan, phases, L):
    out = []
    for p in phases:
        name = PHASE_RO.get(p["phase"], p["phase"]) if L is T["ro"] else p["phase"]
        side = L["general"] if p["side"] == "both" else (f"{L['you']} {SIDE_RO[p['side']]}" if L is T["ro"] else f"you {p['side']}")
        out.append(f"\n**{name}** ({side})\n{p['call']}\n{L['why']}: {p['why']}")
    return "\n".join(out)


def _offline(message, ctx):
    msg = message.lower().strip()
    lang = _lang(msg)
    L = T[lang]
    teams = _teams_in(msg)
    us_ctx = ctx.get("team_id")
    if re.fullmatch(r"(hi|hey|hello+|salut|buna|bună|hei|yo)[!. ]*", msg):
        return random.choice(T["ro" if re.search(r"salut|buna|bună|hei", msg) else "en"]["hello"])
    if re.search(r"\b(thanks|thank you|mersi|merci|mulțumesc|multumesc)\b", msg):
        return random.choice(T["ro" if re.search(r"mersi|merci|mulțumesc|multumesc", msg) else lang]["thanks"])
    if re.search(r"\b(joke|glum[aă]|funny|amuzant)\b", msg):
        return random.choice(L["joke"])
    # explain a round
    rn = re.search(r"(?:round|runda|rundă|r)\s*#?(\d{1,2})\b", msg)
    if rn:
        if not ctx.get("series_id"):
            return L["nomatch"]
        d = tool_explain_round(ctx["series_id"], ctx["game_id"], int(rn.group(1)), us_ctx)
        if "error" in d:
            return d["error"]
        head = L["round"].format(n=d["round"], s=d["side"], r=L["won"] if d["won"] else L["lost"], a=f"{d['start_win_chance']:.0%}", b=f"{d['peak_win_chance']:.0%}")
        if d["tag"] == "thrown":
            head += L["thrown"]
        return head + "\n\n" + "\n".join("• " + l for l in d["timeline"])
    # a player's mistakes on the current map
    pid = _player_in(msg, ctx) or ctx.get("player_id")
    mistakes = re.search(r"mistake|wrong|improve|where .*die|why .*die|greș|gres|îmbunăt|imbunat|unde .*mor|ce pot|what can i|my game|am greșit|am gresit", msg)
    if mistakes and pid and ctx.get("series_id"):
        try:
            d = tool_player_moments(ctx["series_id"], ctx["game_id"], pid)
            out = [f"**{d['name']}** — rating {d['rating']} (impact {d['impact']:+.1f})."] + ["• " + p for p in d["patterns"]]
            for m in d["costly_moments"][:3]:
                out.append(f"\n**Round {m['round']} · {m['zone'] or ''}** — {m['facts']}\n→ {m['tip']}")
            return "\n".join(out)
        except Exception:
            pass
    # player profile ("how does X usually die", "tell me about X")
    named_player = _player_in(msg, ctx)
    if named_player and not teams:
        p = playerreview.player_profile(named_player, 10)
        out = [L["player_head"].format(n=p["name"], t=p["team_name"], g=len(p["games"]), i=p["avg_impact"])]
        if p["mistake_types"]:
            out.append(L["dies"].format(x=", ".join(f"{m['label'].lower()} ({m['n']})" for m in p["mistake_types"][:3])))
        if p["death_zones"]:
            out.append(L["where"].format(x=", ".join(f"{z['zone']} ({z['n']})" for z in p["death_zones"][:3])))
        if p["by_map"]:
            out.append(L["best_maps"].format(x=", ".join(f"{m['map'].title()} ({m['impact']:+.1f})" for m in p["by_map"][:2])))
        return "\n".join(out)
    them_candidates = [t for t in teams if t != us_ctx]
    us = us_ctx
    if not us and len(teams) >= 2 and re.search(r"\b(we are|we're|suntem|noi suntem|as)\b", msg):
        us = teams[0]
        them_candidates = teams[1:]
    them = them_candidates[0] if them_candidates else ctx.get("opponent_id")
    mp = _map_in(msg) or ctx.get("map")
    # best / key players of a team
    if teams and re.search(r"best player|key player|star|cel mai bun|cine e|who is|jucătorul|jucatorul", msg):
        rep = scouting.scout(teams[0], mp, 25)
        top = sorted(rep["players"], key=lambda x: -x["impact"])[:3]
        head = f"**{rep['name']}** — " + ("cei mai importanți jucători" if lang == "ro" else "most impactful players")
        return head + "\n" + "\n".join(f"• **{x['name']}** ({', '.join(x['agents'])}): impact {x['impact']:+.1f}/round, first duels {x['opening_kills']}W-{x['opening_deaths']}L, {x['op_kills']} Operator kills" for x in top)
    # picks and bans
    if re.search(r"\b(pick|ban|map pool|which map|what map|ce hart|ce hartă|alegem|banăm|banam)\b", msg) and them:
        st = tool_map_pool(them)
        ms = [m for m in st["maps"] if m["played"] >= 3] or [m for m in st["maps"] if m["played"] >= 2]
        if ms:
            best = max(ms, key=lambda m: (m["win_rate"], m["played"]))
            worst = min(ms, key=lambda m: m["win_rate"])
            lines = [L["maps_head"].format(t=st["team"])] + [f"• {m['map'].title()}: {m['won']}/{m['played']} ({m['win_rate']:.0%})" for m in ms[:8]]
            lines.append("\n" + L["ban"].format(b=best["map"].title(), bw=best["won"], bn=best["played"], p=worst["map"].title(), pw=worst["won"], pn=worst["played"]))
            return "\n".join(lines)
    # plan / beat a team
    plan_intent = re.search(r"beat|against|\bvs\b|counter|strateg|plan|bate|împotriv|impotriv|contra|pistol|round 2|runda 2|eco|help me|ajut", msg)
    if plan_intent and them:
        if not us:
            # no own team: scout the opponent (across maps or on one map)
            rep = scouting.scout(them, mp, 25)
            head = L["beat_head"].format(t=rep["name"], m=f" — {mp.title()}" if mp else "")
            lines = [head, f"{rep['games']} maps · {rep['record']['won']}-{rep['record']['lost']}"]
            lines += ["• " + p["text"] for p in rep["game_plan"][:6]]
            if not mp:
                st = tool_map_pool(them)["maps"]
                ms = [m for m in st if m["played"] >= 2]
                if ms:
                    worst = min(ms, key=lambda m: m["win_rate"])
                    lines.append(f"\n• Weakest map: {worst['map'].title()} ({worst['won']}/{worst['played']})." if lang == "en" else f"\n• Harta lor cea mai slabă: {worst['map'].title()} ({worst['won']}/{worst['played']}).")
            lines.append("\n" + L["which_team"].format(t=rep["name"]))
            return "\n".join(lines)
        auto = ""
        if not mp:
            pool = tool_map_pool(them)["maps"]
            if not pool:
                return L["which_map"].format(t=store.index()["teams"][them]["name"])
            mp = pool[0]["map"]
            auto = (f"\n_(No map given, so I used their most played map: {mp.title()}. Name a map for another plan.)_" if lang == "en"
                    else f"\n_(Nu ai zis harta, așa că am ales harta pe care o joacă cel mai des: {mp.title()}.)_")
        plan = strategy.game_plan(us, them, mp)
        if plan.get("error"):
            cm = ", ".join(m["map"].title() for m in plan["common_maps"][:4]) or "—"
            return (f"No data for {plan['us']['name']} or {plan['them']['name']} on {mp.title()}. Maps where both have data: {cm}." if lang == "en"
                    else f"Nu am date pentru {plan['us']['name']} sau {plan['them']['name']} pe {mp.title()}. Hărți unde au date amândouă: {cm}.")
        phases = plan["phases"]
        if "pistol" in msg:
            phases = [p for p in phases if "Pistol" in p["phase"] or "Round 2" in p["phase"]]
        elif re.search(r"eco|round 2|runda 2|force", msg):
            phases = [p for p in phases if "Round 2" in p["phase"]]
        return L["plan_head"].format(a=plan["us"]["name"], b=plan["them"]["name"], m=mp.title()) + auto + _fmt_phases(plan, phases, L)
    if re.search(r"what works|ce merge|ce ne merge|works|merge bine|nu merge|doesn", msg):
        t = teams[0] if teams else us
        if t and mp:
            s = strategy.team_strategies(t, mp)
            return f"{L['works']}\n" + "\n".join("• " + w for w in s["works"] or [L["none"]]) + f"\n\n{L['fails']}\n" + "\n".join("• " + f for f in s["fails"] or [L["none"]])
        if not mp:
            return L["which_map"].format(t="")
    if ctx.get("series_id") and re.search(r"summary|rezumat|why did we|de ce am|lost|pierdut|won|câștigat|castigat|this map|harta asta|meciul", msg):
        d = tool_match_summary(ctx["series_id"], ctx["game_id"], us_ctx)
        names = d["teams"]; me = us_ctx if us_ctx in names else next(iter(names)); opp = next(k for k in names if k != me)
        won = d["score"][me] > d["score"][opp]
        if lang == "ro":
            head = f"**{names[me]} {'a câștigat' if won else 'a pierdut'} {d['score'][me]}–{d['score'][opp]} pe {d['map'].title()}.** " + ("Iată ce a decis harta:" if won else "Iată unde s-a pierdut:")
        else:
            head = f"**{names[me]} {'won' if won else 'lost'} {d['score'][me]}–{d['score'][opp]} on {d['map'].title()}.** " + ("Here is what decided it:" if won else "Here is where it was lost:")
        extra = f"\n• Thrown rounds: {', '.join(map(str, d['thrown_rounds']))}." if d["thrown_rounds"] else ""
        return head + "\n" + "\n".join("• " + i for i in d["insights"][:6]) + extra
    if teams and not plan_intent:
        rep = scouting.scout(teams[0], mp, 25)
        return L["beat_head"].format(t=rep["name"], m=f" — {mp.title()}" if mp else "") + "\n" + "\n".join("• " + p["text"] for p in rep["game_plan"][:5])
    return L["help"] + L["llm_hint"]


def answer(message: str, ctx: dict, history=None):
    ctx = {k: v for k, v in (ctx or {}).items() if v}
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            text = _anthropic(message, ctx, history)
            if text:
                return {"answer": text, "source": "claude"}
        except Exception as exc:
            print("Anthropic chat failed:", exc)
    if os.environ.get("CLUTCHIQ_LLM_URL") or _local_available():
        try:
            text = _openai_compatible(message, ctx, history)
            if text:
                return {"answer": text, "source": "local-llm"}
        except Exception as exc:
            print("Local LLM chat failed:", exc)
    return {"answer": _offline(message, ctx), "source": "offline"}
