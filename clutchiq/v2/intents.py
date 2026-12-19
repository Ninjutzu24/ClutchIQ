"""The offline assistant: an ordered registry of intents.

An intent is a name, a predicate over a parsed `Query` (nlu.py) and a handler that writes the answer
with the analysis tools. `respond()` tries the intents in registration order; the first whose
predicate matches and whose handler returns text wins (a handler may return None to let the next
intent try). Registration order is the priority order, and `help` is the final catch-all.

Some intents also register an evidence function (`@evidence`): the reasons and the sample behind
their answer, used by the follow-ups "why?" and "are you sure?" (followup.py).
"""
from __future__ import annotations

import random
import re
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from .. import comps, scouting, strategy
from . import glossary, playerreview, roles, tools
from .nlu import Query, display_name
from .texts import L

# ------------------------------------------------------------------ cue words (English + Romanian)
GREETING = r"(hi|hey|hello+|salut|buna|bună|hei|yo|servus|ciao)[!.,\s]*"
THANKS = r"\b(thanks|thank you|thx|mersi|merci|mulțumesc|multumesc|mulțumim|multumim)\b"
JOKE = r"\b(joke|glum[aă]|funny|amuzant)\b"
CAPABILITIES = r"what can you do|what do you do|how can you help|^help\W*$|ce (poți|poti|știi|stii) (să |sa )?face|cu ce mă poți ajuta"
IMPORTANT_ROUND = r"(most important|key|biggest|decisive) round|runda (cea mai )?(importantă|importanta|decisivă|decisiva)|runda cheie"
MISTAKES = r"mistake|wrong|improve|where .*die|why .*die|greș|gres|îmbunăt|imbunat|unde .*mor|what can i do better|my game"
BEST = r"best player|key player|\bstar\b|\bmvp\b|cel mai bun|jucătorul|jucatorul|who is (their|the) best"
MAP_PICK = r"\b(pick|ban|map pool|which map|what map)\b|ce hart|alegem|banăm|banam"
PLAN = (r"beat|against|\bvs\b|counter|strateg|\bplan\b|bate|împotriv|impotriv|contra|pistol|round 2|runda 2|"
        r"\beco\b|anti-?eco|force|help me|ajut")
PISTOL = r"pistol"
ROUND_TWO = r"\beco\b|anti-?eco|round 2|runda 2|force"
WORKS = r"what works|works for|ce (ne |le |îi |ii )?merge|merge bine|nu merge|doesn'?t work"
SUMMARY = r"summary|rezumat|why did we|de ce am|\blost\b|\blose\b|pierdut|\bwon\b|câștigat|castigat|this map|harta asta|meciul"
COMPS = r"\bcomps?\b|\bcompositions?\b|\bline-?ups?\b|\bagen[țt](s|i|ii|ul)?\b|\bcompozi[țt]i"
OURS = r"\b(we|us|our|noi|ne|nostr\w*)\b"


@dataclass(frozen=True)
class Intent:
    name: str
    when: Callable[[Query], bool]
    handle: Callable[[Query], "str | None"]


@dataclass(frozen=True)
class Reply:
    intent: str
    text: str


@dataclass(frozen=True)
class Evidence:
    """What an answer was based on: its reasons, one sentence about the sample, and the sample size
    (None when the answer is about recorded facts, e.g. one round). `calls` counts the confidence
    levels of a plan's calls."""
    why: list
    sample: str
    n: int | None = None
    calls: dict | None = None


INTENTS: list[Intent] = []
EVIDENCE: dict = {}


def intent(name: str, when: Callable[[Query], bool]):
    """Register the decorated handler; registration order is priority order."""
    def register(handle):
        INTENTS.append(Intent(name, when, handle))
        return handle
    return register


def evidence(name: str):
    """Register the decorated function as the evidence of intent `name`."""
    def register(fn):
        EVIDENCE[name] = fn
        return fn
    return register


def evidence_for(q: Query) -> "Evidence | None":
    """The evidence behind the answer `respond(q)` gives (None for small talk and help)."""
    for i in INTENTS:
        if i.when(q):
            fn = EVIDENCE.get(i.name)
            if fn is None:
                return None
            ev = fn(q)
            if ev is not None:
                return ev
    return None


def suggestions(ctx: dict, lang: str) -> list:
    """Three questions that fit the page the user is on (the same ideas as the chat chips)."""
    t, c = L(lang), ctx or {}
    mp = c.get("map", "").title()
    out = []
    if c.get("player"):
        out.append(t["s_player"].format(p=c["player"]))
    if c.get("series_id"):
        out += [t["s_lost"], t["s_round"]]
    if c.get("opponent") and mp and c.get("team_id"):
        out.append(t["s_beat_map"].format(o=c["opponent"], m=mp))
    if c.get("team_id") and mp:
        out.append(t["s_works"].format(m=mp))
    if c.get("opponent"):
        out += [t["s_pick"].format(o=c["opponent"]), t["s_beat"].format(o=c["opponent"])]
    out += t["s_generic"]
    return list(dict.fromkeys(out))[:3]


def classify(q: Query) -> str:
    """Name of the first intent whose predicate matches (without running any handler)."""
    return next(i.name for i in INTENTS if i.when(q))


def respond(q: Query) -> Reply:
    for i in INTENTS:
        if i.when(q):
            text = i.handle(q)
            if text:
                return Reply(i.name, text)
    raise LookupError("the help intent always answers")


# ------------------------------------------------------------------ helpers

def _name(tid) -> str:
    return display_name(tools.catalog().team_name(tid))


def _on_map(q: Query, mp) -> str:
    return f" — {mp.title()}" if mp else ""


def _no_games(q: Query, tid, mp) -> str:
    t = L(q.lang)
    return t["no_games"].format(t=_name(tid), m=t["on_map"].format(m=mp.title()) if mp else "")


def _scout(tid, mp):
    rep = scouting.scout(tid, mp, 25)
    return rep if rep.get("games") else None


def _default_map(us, them):
    """Their most played map among the maps both teams have data on, else their most played map."""
    common = strategy.common_maps(us, them)
    if common:
        return max(common, key=lambda c: (c["them"], c["us"]))["map"]
    pool = tools.tool_map_pool(them).get("maps") or []
    return pool[0]["map"] if pool else None


def _comp_team(q: Query):
    """The team a comp question is about: the one named, else ours ('what do we play'), else the opponent."""
    if q.teams:
        return q.teams[0]
    return q.us if q.us and q.has(OURS) else q.them


def _agents(agents) -> str:
    return ", ".join(a.title() for a in agents)


def _side(p: dict, t: dict) -> str:
    return t["side_both"] if p["side"] == "both" else t[f"side_{p['side']}"]


def _say(p: dict, field: str, lang: str) -> str:
    """A plan phase's call or why in `lang`: the engine writes English and keeps the template keys and numbers."""
    tpl = L(lang).get("phase_text", {}).get((p.get("keys") or [None, None])[field == "why"])
    return tpl.format(**p["args"]) if tpl else p[field]


def _note(p: dict, lang: str) -> str:
    """A scouting note (scouting.game_plan) in `lang`."""
    tpl = L(lang).get("note_text", {}).get(p.get("key"))
    return tpl.format(**p["args"]) if tpl else p["text"]


def _phases(phases: list, lang: str) -> str:
    t = L(lang)
    return "\n".join(t["phase"].format(name=t["phases"].get(p["phase"], p["phase"]), side=_side(p, t), call=_say(p, "call", lang),
                                       why=_say(p, "why", lang)) for p in phases)


def _plan_for(q: Query):
    """(map, note about an automatically chosen map, plan) for a game-plan question; plan is None without a map."""
    mp, note = q.map, ""
    if not mp:
        mp = _default_map(q.us, q.them)
        if not mp:
            return None, "", None
        note = L(q.lang)["auto_map"].format(m=mp.title())
    return mp, note, strategy.game_plan(q.us, q.them, mp)


def _plan_phases(q: Query, plan: dict) -> list:
    """The phases the question asks about: pistol (+ round 2), round 2 only, or all."""
    phases = plan["phases"]
    if q.has(PISTOL):
        return [p for p in phases if p["phase"].startswith(("Pistol", "Round 2"))]
    if q.has(ROUND_TWO):
        return [p for p in phases if p["phase"].startswith("Round 2")]
    return phases


def _pct(x) -> str:
    return f"{x:.0%}" if x is not None else "—"


def _scout_sample(q: Query, tid, rep) -> str:
    t = L(q.lang)
    return t["ev_scout"].format(g=rep["games"], t=_name(tid), m=t["on_map"].format(m=q.map.title()) if q.map else "",
                                w=rep["record"]["won"], l=rep["record"]["lost"])


def _scout_evidence(q: Query, tid) -> "Evidence | None":
    """The tendencies a scouting answer is built from."""
    rep = _scout(tid, q.map)
    if rep is None:
        return None
    t = L(q.lang)
    a, d, e = rep["attack"], rep["defense"], rep["economy"]
    why = []
    if a.get("rounds"):
        why.append(t["ev_attack"].format(r=_pct(a["round_win"]), n=a["rounds"], p=_pct(a["plant_rate"])))
    why += [t["ev_site"].format(s=s["site"], k=s["plants"], sh=_pct(s["share"]), w=_pct(s["post_plant_win"])) for s in a.get("sites", [])[:3]]
    if d.get("rounds"):
        why.append(t["ev_defense"].format(r=_pct(d["round_win"]), n=d["rounds"]))
    why += [t["ev_retake"].format(s=s["site"], w=_pct(s["retake_win"]), n=s["rounds"]) for s in d.get("retakes", [])[:2]]
    if e.get("pistol_lost"):
        why.append(t["ev_force"].format(f=_pct(e["force_after_pistol_loss"]), n=e["pistol_lost"]))
    return Evidence(why, _scout_sample(q, tid, rep), rep["games"])


# ------------------------------------------------------------------ small talk

@intent("greeting", lambda q: re.fullmatch(GREETING, q.low) is not None)
def greeting(q: Query):
    return random.choice(L(q.lang)["hello"])


@intent("thanks", lambda q: q.has(THANKS) and not (q.round_n or q.teams or q.player))
def thanks(q: Query):
    return random.choice(L(q.lang)["thanks"])


@intent("joke", lambda q: q.has(JOKE))
def joke(q: Query):
    return random.choice(L(q.lang)["joke"])


@intent("capabilities", lambda q: q.has(CAPABILITIES))
def capabilities(q: Query):
    return L(q.lang)["help"] + L(q.lang)["llm_hint"]


@intent("glossary", lambda q: glossary.lookup(q) is not None)
def glossary_(q: Query):
    """General VALORANT knowledge (trades, economy, roles...), labelled as such (glossary.py)."""
    return glossary.answer(glossary.lookup(q), q.lang)


# ------------------------------------------------------------------ the match on screen

@intent("explain_round", lambda q: (q.round_n is not None or q.has(IMPORTANT_ROUND)) and not (q.has(PLAN) and q.teams))
def explain_round(q: Query):
    t = L(q.lang)
    if not q.series:
        return t["nomatch"]
    sid, gid = q.series
    team = q.ctx.get("team_id")
    n = q.round_n if q.round_n is not None else tools.tool_match_summary(sid, gid, team)["most_important_round"]
    d = tools.tool_explain_round(sid, gid, n, team)
    if "error" in d:
        return t["no_round"].format(n=n, total=d["rounds"])
    head = t["round"].format(n=d["round"], s=t["sides"].get(d["side"], d["side"]), r=t["won"] if d["won"] else t["lost"],
                             a=f"{d['start_win_chance']:.0%}", b=f"{d['peak_win_chance']:.0%}")
    if d["tag"] == "thrown":
        head += t["thrown"]
    return head + "\n\n" + "\n".join("• " + line for line in d["timeline"])


@evidence("explain_round")
def explain_round_evidence(q: Query):
    if not q.series:
        return None
    sid, gid = q.series
    team = q.ctx.get("team_id")
    n = q.round_n if q.round_n is not None else tools.tool_match_summary(sid, gid, team)["most_important_round"]
    d = tools.tool_explain_round(sid, gid, n, team)
    if "error" in d:
        return None
    return Evidence(d["timeline"], L(q.lang)["ev_round"].format(n=d["round"], a=_pct(d["start_win_chance"]), b=_pct(d["peak_win_chance"])))


@intent("my_mistakes", lambda q: q.has(MISTAKES) and bool(q.player_or_ctx) and bool(q.series))
def my_mistakes(q: Query):
    t = L(q.lang)
    try:
        d = tools.tool_player_moments(*q.series, q.player_or_ctx)
    except (KeyError, StopIteration):      # the player did not play this map
        return None
    out = [t["mistakes_head"].format(n=d["name"], r=d["rating"], i=d["impact"])] + ["• " + p for p in d["patterns"]]
    for m in d["costly_moments"][:3]:
        where = f"{t['round_word']} {m['round']}" + (f" · {m['zone']}" if m.get("zone") else "")
        out.append(f"\n**{where}** — {m['facts']}\n→ {m['tip']}")
    return "\n".join(out)


@evidence("my_mistakes")
def my_mistakes_evidence(q: Query):
    t = L(q.lang)
    try:
        d = tools.tool_player_moments(*q.series, q.player_or_ctx)
    except (KeyError, StopIteration):
        return None
    why = [f"{t['round_word']} {m['round']}" + (f" · {m['zone']}" if m.get("zone") else "") + f": {m['facts']}" for m in d["costly_moments"][:3]]
    return Evidence(why + d["patterns"], t["ev_moments"].format(n=d["name"]))


# ------------------------------------------------------------------ players and teams

def role_team(q: Query):
    """The team a role question is about: ours for 'our duelist', else the opponent (named or on screen)."""
    if q.us and q.has(OURS):
        return q.us
    if q.teams:
        return q.them if q.them in q.teams else q.teams[0]
    return q.them


def _role_players(q: Query):
    """(role, team, comps report, [(player, agents of that role, maps on it)]) for the current lineup (5 most recent)."""
    role, team = roles.role_in(q), role_team(q)
    rep = comps.team_comps(team, q.map)
    rows = []
    for p in rep["players"][:5]:
        picks = [a for a in p["agents"] if roles.ROLE.get(a["agent"]) == role]
        if picks:
            rows.append((p, picks, sum(a["maps"] for a in picks)))
    rows.sort(key=lambda r: -r[2])
    return role, team, rep, rows[:3]


def _role_args(q: Query, t: dict, row) -> dict:
    p, picks, k = row
    return {"n": p["name"], "x": ", ".join(f"{roles.agent_name(a['agent'])} {a['maps']} ({_pct(a['win_rate'])})" for a in picks),
            "k": k, "p": p["games"]}


@intent("role", lambda q: roles.role_in(q) is not None and bool(role_team(q)))
def role(q: Query):
    """'Who is their duelist?': who in the current lineup played that role's agents, from the comps data."""
    t = L(q.lang)
    role_, team, rep, rows = _role_players(q)
    if not rep["games"]:
        return _no_games(q, team, q.map)
    m = t["on_map"].format(m=q.map.title()) if q.map else ""
    name = t["role_names"][role_]
    lines = [t["role_head"].format(t=_name(team), role=name, m=m, g=rep["games"])]
    lines += [t["role_line"].format(**_role_args(q, t, r)) + (t["small"] if r[2] < comps.SMALL_SAMPLE else "") for r in rows]
    if not rows:
        lines.append(t["role_none"].format(t=_name(team), role=name, m=m, g=rep["games"]))
    lines.append(t["role_note"].format(roles=t["role_plural"][role_], agents=", ".join(map(roles.agent_name, roles.agents_of(role_)))))
    return "\n".join(lines)


@evidence("role")
def role_evidence(q: Query):
    t = L(q.lang)
    role_, team, rep, rows = _role_players(q)
    if not rep["games"]:
        return None
    m = t["on_map"].format(m=q.map.title()) if q.map else ""
    why = [t["role_why"].format(**_role_args(q, t, r)) for r in rows]
    return Evidence(why, t["ev_role"].format(g=rep["games"], t=_name(team), m=m, role=t["role_names"][role_]), rep["games"])


@intent("comps", lambda q: q.has(COMPS) and bool(_comp_team(q)))
def team_comps(q: Query):
    t = L(q.lang)
    team = _comp_team(q)
    rep = comps.team_comps(team, q.map)
    if not rep["games"]:
        return _no_games(q, team, q.map)
    small = lambda c: t["small"] if c["small_sample"] else ""
    if q.map:
        lines = [t["comps_head"].format(t=_name(team), m=q.map.title(), g=rep["games"])]
        lines += ["• " + t["comp_line"].format(c=_agents(c["agents"]), n=c["games"], w=c["won"], r=f"{c['win_rate']:.0%}", d=c["last"])
                  + small(c) for c in rep["comps"][:3]] or [t["no_comp"]]
    else:
        lines = [t["comps_head_all"].format(t=_name(team), g=rep["games"])]
        lines += [t["comp_map_line"].format(m=m["map"].title(), n=m["games"], c=_agents(m["comps"][0]["agents"])) + small(m["comps"][0])
                  for m in rep["by_map"][:6] if m["comps"]] or [t["no_comp"]]
    lines.append("\n" + t["pools_head"])
    lines += [t["pool_line"].format(n=p["name"], x=", ".join(f"{a['agent'].title()} {a['maps']} ({a['win_rate']:.0%})" for a in p["agents"][:3]))
              for p in rep["players"][:5]]
    return "\n".join(lines)


@evidence("comps")
def comps_evidence(q: Query):
    t = L(q.lang)
    team = _comp_team(q)
    rep = comps.team_comps(team, q.map)
    if not rep["games"]:
        return None
    if q.map:
        why = [t["comp_line"].format(c=_agents(c["agents"]), n=c["games"], w=c["won"], r=_pct(c["win_rate"]), d=c["last"]) for c in rep["comps"][:3]]
    else:
        why = [t["comp_map_line"].format(m=m["map"].title(), n=m["games"], c=_agents(m["comps"][0]["agents"]))[2:]
               for m in rep["by_map"][:6] if m["comps"]]
    return Evidence(why, t["ev_comps"].format(g=rep["games"], t=_name(team), m=t["on_map"].format(m=q.map.title()) if q.map else ""),
                    rep["games"])


@intent("player_profile", lambda q: bool(q.player) and not q.teams)
def player_profile(q: Query):
    t = L(q.lang)
    p = playerreview.player_profile(q.player, 10)
    out = [t["player_head"].format(n=p["name"], t=p["team_name"], g=len(p["games"]), i=p["avg_impact"])]
    if p["mistake_types"]:
        out.append(t["dies"].format(x=", ".join(f"{m['label'].lower()} ({m['n']})" for m in p["mistake_types"][:3])))
    if p["death_zones"]:
        out.append(t["where"].format(x=", ".join(f"{z['zone']} ({z['n']})" for z in p["death_zones"][:3])))
    if p["by_map"]:
        out.append(t["best_maps"].format(x=", ".join(f"{m['map'].title()} ({m['impact']:+.1f})" for m in p["by_map"][:2])))
    return "\n".join(out)


@evidence("player_profile")
def player_profile_evidence(q: Query):
    t = L(q.lang)
    p = playerreview.player_profile(q.player, 10)
    why = [f"{m['label']}: {m['n']}" for m in p["mistake_types"][:3]]
    why += [f"{z['zone']}: {z['n']}" for z in p["death_zones"][:3]]
    why += [f"{m['map'].title()}: {m['impact']:+.1f}" for m in p["by_map"][:3]]
    return Evidence(why, t["ev_profile"].format(g=len(p["games"]), n=p["name"]), len(p["games"]))


@intent("best_players", lambda q: bool(q.teams) and q.has(BEST))
def best_players(q: Query):
    t = L(q.lang)
    rep = _scout(q.teams[0], q.map)
    if rep is None:
        return _no_games(q, q.teams[0], q.map)
    top = sorted(rep["players"], key=lambda x: -x["impact"])[:3]
    return "\n".join([t["top_head"].format(t=_name(q.teams[0]))] + [
        t["top_line"].format(n=x["name"], a=", ".join(x["agents"]), i=x["impact"], w=x["opening_kills"], l=x["opening_deaths"], o=x["op_kills"])
        for x in top])


@evidence("best_players")
def best_players_evidence(q: Query):
    t = L(q.lang)
    rep = _scout(q.teams[0], q.map)
    if rep is None:
        return None
    top = sorted(rep["players"], key=lambda x: -x["impact"])[:3]
    why = [t["ev_top"].format(n=x["name"], i=x["impact"], r=x["rounds"], w=x["opening_kills"], l=x["opening_deaths"]) for x in top]
    return Evidence(why, _scout_sample(q, q.teams[0], rep), rep["games"])


def _pick_maps(q: Query):
    """(maps with enough games, their best, their worst) for a pick/ban question, or None."""
    pool = tools.tool_map_pool(q.them).get("maps") or []
    ms = [m for m in pool if m["played"] >= 3] or [m for m in pool if m["played"] >= 2]
    if not ms:
        return None
    return ms, max(ms, key=lambda m: (m["win_rate"], m["played"])), min(ms, key=lambda m: m["win_rate"])


@intent("map_pick", lambda q: q.has(MAP_PICK) and bool(q.them))
def map_pick(q: Query):
    t = L(q.lang)
    picked = _pick_maps(q)
    if not picked:
        return None
    ms, best, worst = picked
    lines = [t["maps_head"].format(t=_name(q.them))]
    lines += [f"• {m['map'].title()}: {m['won']}/{m['played']} ({m['win_rate']:.0%})" for m in ms[:8]]
    lines.append("\n" + t["ban"].format(b=best["map"].title(), bw=best["won"], bn=best["played"],
                                        p=worst["map"].title(), pw=worst["won"], pn=worst["played"]))
    return "\n".join(lines)


@evidence("map_pick")
def map_pick_evidence(q: Query):
    picked = _pick_maps(q)
    if not picked:
        return None
    ms, best, worst = picked
    why = [f"{m['map'].title()}: {m['won']}/{m['played']} ({_pct(m['win_rate'])})" for m in ms[:8]]
    sample = L(q.lang)["ev_pool"].format(g=sum(m["played"] for m in ms), t=_name(q.them), b=best["map"].title(), bn=best["played"],
                                         p=worst["map"].title(), pn=worst["played"])
    return Evidence(why, sample, min(best["played"], worst["played"]))


@intent("game_plan", lambda q: q.has(PLAN) and bool(q.them) and bool(q.us) and q.us != q.them)
def game_plan(q: Query):
    t = L(q.lang)
    mp, note, plan = _plan_for(q)
    if plan is None:
        return t["which_map"].format(t=_name(q.them))
    if plan.get("error"):
        common = ", ".join(m["map"].title() for m in plan["common_maps"][:4]) or "—"
        return t["plan_nodata"].format(a=_name(q.us), b=_name(q.them), m=mp.title(), c=common)
    return t["plan_head"].format(a=_name(q.us), b=_name(q.them), m=mp.title()) + note + _phases(_plan_phases(q, plan), q.lang)


@evidence("game_plan")
def game_plan_evidence(q: Query):
    t = L(q.lang)
    mp, _, plan = _plan_for(q)
    if plan is None or plan.get("error"):
        return None
    phases = _plan_phases(q, plan)
    why = [f"**{t['phases'].get(p['phase'], p['phase'])}** ({_side(p, t)}): {_say(p, 'why', q.lang)}" for p in phases]
    a, b = plan["us"]["games"], plan["them"]["games"]
    sample = t["ev_plan"].format(a=a, us=display_name(plan["us"]["name"]), b=b, them=display_name(plan["them"]["name"]), m=mp.title())
    return Evidence(why, sample, min(a, b), dict(Counter(p.get("confidence", "low") for p in phases)))


@intent("scout", lambda q: q.has(PLAN) and bool(q.them))
def scout(q: Query):
    t = L(q.lang)
    rep = _scout(q.them, q.map)
    if rep is None:
        return _no_games(q, q.them, q.map)
    lines = [t["beat_head"].format(t=_name(q.them), m=_on_map(q, q.map)),
             t["record"].format(g=rep["games"], w=rep["record"]["won"], l=rep["record"]["lost"])]
    lines += ["• " + _note(p, q.lang) for p in rep["game_plan"][:6]]
    if not q.map:
        played = [m for m in (tools.tool_map_pool(q.them).get("maps") or []) if m["played"] >= 2]
        if played:
            worst = min(played, key=lambda m: m["win_rate"])
            lines.append("\n• " + t["weakest"].format(m=worst["map"].title(), w=worst["won"], n=worst["played"]))
    lines.append("\n" + t["which_team"].format(t=_name(q.them)))
    return "\n".join(lines)


@evidence("scout")
def scout_evidence(q: Query):
    return _scout_evidence(q, q.them)


@intent("what_works", lambda q: q.has(WORKS))
def what_works(q: Query):
    t = L(q.lang)
    team = q.teams[0] if q.teams else q.us
    if not team:
        return t["which_team_works"]
    if not q.map:
        return t["which_map_works"]
    s = strategy.team_strategies(team, q.map)
    return (f"{t['works']}\n" + "\n".join("• " + w for w in s["works"] or [t["none"]])
            + f"\n\n{t['fails']}\n" + "\n".join("• " + f for f in s["fails"] or [t["none"]]))


@evidence("what_works")
def what_works_evidence(q: Query):
    team = q.teams[0] if q.teams else q.us
    if not team or not q.map:
        return None
    s = strategy.team_strategies(team, q.map)
    return Evidence(s["works"] + s["fails"], L(q.lang)["ev_works"].format(g=s["games"], t=_name(team), m=q.map.title()), s["games"])


@intent("match_summary", lambda q: bool(q.series) and q.has(SUMMARY))
def match_summary(q: Query):
    t = L(q.lang)
    d = tools.tool_match_summary(*q.series, q.ctx.get("team_id"))
    me = d["focus"]
    opp = next(k for k in d["teams"] if k != me)
    won = d["score"][me] > d["score"][opp]
    head = t["summary_won" if won else "summary_lost"].format(t=d["teams"][me], a=d["score"][me], b=d["score"][opp], m=d["map"].title())
    lines = [head] + ["• " + i for i in d["insights"][:6]]
    if d["thrown_rounds"]:
        lines.append(t["thrown_rounds"].format(x=", ".join(map(str, d["thrown_rounds"]))))
    return "\n".join(lines)


@evidence("match_summary")
def match_summary_evidence(q: Query):
    t = L(q.lang)
    d = tools.tool_match_summary(*q.series, q.ctx.get("team_id"))
    why = d["insights"][:6] + ([t["thrown_rounds"].format(x=", ".join(map(str, d["thrown_rounds"])))[2:]] if d["thrown_rounds"] else [])
    return Evidence(why, t["ev_map"].format(r=sum(d["score"].values())))


@intent("team_overview", lambda q: bool(q.teams))
def team_overview(q: Query):
    t = L(q.lang)
    rep = _scout(q.teams[0], q.map)
    if rep is None:
        return _no_games(q, q.teams[0], q.map)
    return t["beat_head"].format(t=_name(q.teams[0]), m=_on_map(q, q.map)) + "\n" + "\n".join("• " + _note(p, q.lang) for p in rep["game_plan"][:5])


@evidence("team_overview")
def team_overview_evidence(q: Query):
    return _scout_evidence(q, q.teams[0])


@intent("help", lambda q: True)
def help_(q: Query):
    """Anything else: say honestly that this needs an AI model, and offer three questions for this page."""
    return L(q.lang)["unknown"] + "\n" + "\n".join("• " + s for s in suggestions(q.ctx, q.lang))
