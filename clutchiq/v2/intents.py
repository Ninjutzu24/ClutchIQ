"""The offline assistant: an ordered registry of intents.

An intent is a name, a predicate over a parsed `Query` (nlu.py) and a handler that writes the answer
with the analysis tools. `respond()` tries the intents in registration order; the first whose
predicate matches and whose handler returns text wins (a handler may return None to let the next
intent try). Registration order is the priority order, and `help` is the final catch-all.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from typing import Callable

from .. import scouting, strategy
from . import playerreview, tools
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


@dataclass(frozen=True)
class Intent:
    name: str
    when: Callable[[Query], bool]
    handle: Callable[[Query], "str | None"]


@dataclass(frozen=True)
class Reply:
    intent: str
    text: str


INTENTS: list[Intent] = []


def intent(name: str, when: Callable[[Query], bool]):
    """Register the decorated handler; registration order is priority order."""
    def register(handle):
        INTENTS.append(Intent(name, when, handle))
        return handle
    return register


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


def _phases(phases: list, lang: str) -> str:
    t = L(lang)
    out = []
    for p in phases:
        side = t["side_both"] if p["side"] == "both" else t[f"side_{p['side']}"]
        out.append(t["phase"].format(name=t["phases"].get(p["phase"], p["phase"]), side=side, call=p["call"], why=p["why"]))
    return "\n".join(out)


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


# ------------------------------------------------------------------ players and teams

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


@intent("map_pick", lambda q: q.has(MAP_PICK) and bool(q.them))
def map_pick(q: Query):
    t = L(q.lang)
    pool = tools.tool_map_pool(q.them).get("maps") or []
    ms = [m for m in pool if m["played"] >= 3] or [m for m in pool if m["played"] >= 2]
    if not ms:
        return None
    best = max(ms, key=lambda m: (m["win_rate"], m["played"]))
    worst = min(ms, key=lambda m: m["win_rate"])
    lines = [t["maps_head"].format(t=_name(q.them))]
    lines += [f"• {m['map'].title()}: {m['won']}/{m['played']} ({m['win_rate']:.0%})" for m in ms[:8]]
    lines.append("\n" + t["ban"].format(b=best["map"].title(), bw=best["won"], bn=best["played"],
                                        p=worst["map"].title(), pw=worst["won"], pn=worst["played"]))
    return "\n".join(lines)


@intent("game_plan", lambda q: q.has(PLAN) and bool(q.them) and bool(q.us) and q.us != q.them)
def game_plan(q: Query):
    t = L(q.lang)
    mp, note = q.map, ""
    if not mp:
        mp = _default_map(q.us, q.them)
        if not mp:
            return t["which_map"].format(t=_name(q.them))
        note = t["auto_map"].format(m=mp.title())
    plan = strategy.game_plan(q.us, q.them, mp)
    if plan.get("error"):
        common = ", ".join(m["map"].title() for m in plan["common_maps"][:4]) or "—"
        return t["plan_nodata"].format(a=_name(q.us), b=_name(q.them), m=mp.title(), c=common)
    phases = plan["phases"]
    if q.has(PISTOL):
        phases = [p for p in phases if p["phase"].startswith(("Pistol", "Round 2"))]
    elif q.has(ROUND_TWO):
        phases = [p for p in phases if p["phase"].startswith("Round 2")]
    return t["plan_head"].format(a=_name(q.us), b=_name(q.them), m=mp.title()) + note + _phases(phases, q.lang)


@intent("scout", lambda q: q.has(PLAN) and bool(q.them))
def scout(q: Query):
    t = L(q.lang)
    rep = _scout(q.them, q.map)
    if rep is None:
        return _no_games(q, q.them, q.map)
    lines = [t["beat_head"].format(t=_name(q.them), m=_on_map(q, q.map)),
             t["record"].format(g=rep["games"], w=rep["record"]["won"], l=rep["record"]["lost"])]
    lines += ["• " + p["text"] for p in rep["game_plan"][:6]]
    if not q.map:
        played = [m for m in (tools.tool_map_pool(q.them).get("maps") or []) if m["played"] >= 2]
        if played:
            worst = min(played, key=lambda m: m["win_rate"])
            lines.append("\n• " + t["weakest"].format(m=worst["map"].title(), w=worst["won"], n=worst["played"]))
    lines.append("\n" + t["which_team"].format(t=_name(q.them)))
    return "\n".join(lines)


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


@intent("team_overview", lambda q: bool(q.teams))
def team_overview(q: Query):
    t = L(q.lang)
    rep = _scout(q.teams[0], q.map)
    if rep is None:
        return _no_games(q, q.teams[0], q.map)
    return t["beat_head"].format(t=_name(q.teams[0]), m=_on_map(q, q.map)) + "\n" + "\n".join("• " + p["text"] for p in rep["game_plan"][:5])


@intent("help", lambda q: True)
def help_(q: Query):
    return L(q.lang)["help"] + L(q.lang)["llm_hint"]
