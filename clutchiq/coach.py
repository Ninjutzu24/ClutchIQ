"""AI coach: turns the structured review / scouting report into a short briefing.

Uses an LLM when ANTHROPIC_API_KEY is set; otherwise a deterministic,
rule-based writer produces the briefing, so the app works fully offline.
"""
from __future__ import annotations

import json
import os
import urllib.request

MODEL = os.environ.get("CLUTCHIQ_LLM_MODEL", "claude-sonnet-5-5")

SYSTEM = (
    "You are ClutchIQ, an assistant coach for a professional VALORANT team. "
    "You receive engine output: win-probability swings per event (like a chess engine), "
    "graded plays, economy, zone statistics and opponent tendencies. Write a concise briefing "
    "for the head coach: 3 short sections (What decided it / Fix next / Game plan or Drills), "
    "max 180 words, concrete round numbers, player names and map zones. Never invent numbers "
    "that are not in the data."
)


def _llm(prompt: str) -> str | None:
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        return None
    body = json.dumps({
        "model": MODEL, "max_tokens": 600, "system": SYSTEM,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=body,
        headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            out = json.load(r)
        return "".join(b.get("text", "") for b in out.get("content", []))
    except Exception as exc:  # network/key problems -> fall back silently
        print("LLM unavailable:", exc)
        return None


def review_brief(rv: dict) -> dict:
    names = rv["teams"]
    focus = names.get(rv["focus"])
    slim = {
        "map": rv["map"], "focus_team": focus, "opponent": names.get(rv["opponent"]),
        "score": {names[k]: v for k, v in rv["final_score"].items()},
        "insights": [i["text"] for i in rv["insights"]],
        "players": [{k: p[k] for k in ("name", "kills", "deaths", "impact", "accuracy", "grades", "opening_kills", "opening_deaths")}
                    for p in rv["players"] if p["team"] == rv["focus"]],
        "thrown_rounds": [r["n"] for r in rv["rounds"] if r["tag"] == "thrown"],
        "costly_zones": rv["zones"][:3],
    }
    text = _llm("Post-match review data:\n" + json.dumps(slim))
    if text:
        return {"source": "llm", "text": text}
    lines = [f"**What decided it.** {focus} {'won' if rv['winner'] == rv['focus'] else 'lost'} "
             f"{'-'.join(str(v) for v in slim['score'].values())} on {rv['map'].title()}."]
    for i in rv["insights"][:2]:
        lines.append(i["text"])
    fixes = [i["text"] for i in rv["insights"] if i["severity"] in ("high", "medium")][:3]
    if fixes:
        lines.append("**Fix next.** " + " ".join(fixes))
    best = [i["text"] for i in rv["insights"] if i["severity"] == "good"][:2]
    if best:
        lines.append("**Keep.** " + " ".join(best))
    return {"source": "rules", "text": "\n\n".join(lines)}


def scout_brief(rep: dict, us_name: str | None = None) -> dict:
    slim = {k: rep[k] for k in ("name", "map", "games", "record", "attack", "defense", "economy", "comps")}
    slim["players"] = rep["players"][:5]
    slim["game_plan"] = [p["text"] for p in rep["game_plan"]]
    text = _llm(f"Opponent scouting report{' for ' + us_name if us_name else ''}:\n" + json.dumps(slim))
    if text:
        return {"source": "llm", "text": text}
    att = [p["text"] for p in rep["game_plan"] if p["side"] in ("attack", "both")]
    dfn = [p["text"] for p in rep["game_plan"] if p["side"] in ("defense", "both")]
    out = [f"**{rep['name']}** — {rep['games']} recent maps{' on ' + rep['map'].title() if rep['map'] else ''}, "
           f"record {rep['record']['won']}-{rep['record']['lost']}."]
    if dfn:
        out.append("**When we defend.** " + " ".join(dfn[:3]))
    if att:
        out.append("**When we attack.** " + " ".join(att[:3]))
    return {"source": "rules", "text": "\n\n".join(out)}


def plan_brief(plan: dict) -> dict:
    """LLM-written coach notes for a game plan (falls back to a compact rules summary)."""
    if plan.get("error"):
        return {"source": "rules", "text": "Not enough data on this map for one of the teams."}
    slim = {"us": plan["us"]["name"], "them": plan["them"]["name"], "map": plan["map"],
            "phases": [{k: p[k] for k in ("phase", "side", "call", "why")} for p in plan["phases"]],
            "what_works": plan["works"], "what_fails": plan["fails"]}
    text = _llm("Write the pre-match briefing the head coach reads to the players (bullets per phase, "
                "max 220 words, keep every number from the data):\n" + json.dumps(slim))
    if text:
        return {"source": "llm", "text": text}
    lines = [f"**{plan['us']['name']} vs {plan['them']['name']} on {plan['map'].title()}: the 3 calls that matter**"]
    for p in [x for x in plan["phases"] if x["phase"] == "Gun rounds"][:2] + [x for x in plan["phases"] if x["phase"] == "Key players"][:1]:
        lines.append(f"• {p['call']}")
    return {"source": "rules", "text": "\n".join(lines)}
