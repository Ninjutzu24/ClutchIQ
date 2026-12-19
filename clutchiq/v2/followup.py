"""Follow-up questions for the offline assistant, answered from the conversation so far.

The web app sends the last messages of the chat. A follow-up is answered by re-reading the last real
question (not an earlier follow-up) with the current screen context:
- "why?" / "de ce?"                -> the reasons behind that answer (the evidence of its intent);
- "are you sure?" / "ești sigur?"  -> the sample it is based on and how much to trust it;
- "and on Haven?" / "și pe Haven?" -> the same question again with the new map, team, player or round;
- "what about their duelist?"     -> a role question about the team of that question (when no team is named).
The reply is in the language of the follow-up.
"""
from __future__ import annotations

import re
from dataclasses import replace

from . import glossary, intents, nlu, roles, tools
from .intents import Reply
from .nlu import Catalog, Query
from .texts import L

WHY = (r"(and |but |so |ok,? |okay,? |și |si |dar |bine,? )?(why|how come|de ce|dece|pentru ce)"
       r"( (is that|that|so|this|not|then|exactly|asta|așa|asa|exact|atunci|nu))?[\s?!.]*")
SURE = (r"(are you |r u |you |u |ești |esti |e[șs]ti tu |sunte[țt]i )?(sure|certain|sigur[aă]?)( about (that|this|it)| de asta| pe asta)?[\s?!.]*"
        r"|(really|serios|pe bune)[\s?!.]*"
        r"|how (sure|confident|reliable|certain) .{0,30}"
        r"|(is|are) (that|this|it|these|those) (reliable|accurate|true|right)[\s?!.]*"
        r"|can i trust (this|that|it|you)[\s?!.]*"
        r"|c[âa]t de (sigur[aă]?|de [îi]ncredere|precis[aă]?)( e[șs]ti| este| e| sunt)?.{0,20}"
        r"|.{0,20}(sample size|how big is the sample|how many (maps|games|rounds) (is that|was that|is it) based on|e[șs]antion).{0,20}")
CARRY = r"(and|what about|how about|same (for|on|with|against)|și|si|dar|iar|ce zici de|ce-?ar fi)\b"
CARRY_MAX_WORDS = 6


def kind(q: Query) -> str | None:
    """'why', 'sure', 'carry' (same question, other entity), 'role' (a role of the team asked about before)
    or None for a new question."""
    bare = not (q.teams or q.player or q.map_named or q.round_n is not None)
    if bare and re.fullmatch(WHY, q.low):
        return "why"
    if bare and re.fullmatch(SURE, q.low):
        return "sure"
    if roles.role_in(q) and not intents.role_team(q) and not glossary.is_general(q):
        return "role"
    if not bare and re.match(CARRY, q.low) and len(q.low.split()) <= CARRY_MAX_WORDS:
        return "carry"
    return None


def previous_question(history, ctx: dict, catalog: Catalog) -> Query | None:
    """The last question of the user that was not itself a follow-up ("and on Haven?" applied to it)."""
    asked = [h["content"] for h in (history or []) if isinstance(h, dict) and h.get("role") == "user" and isinstance(h.get("content"), str)]
    carries = []
    for text in reversed(asked):
        q = nlu.parse(text, ctx, catalog)
        k = kind(q)
        if k in ("carry", "role"):
            carries.append((k, q))
        elif k is None:
            for k, c in reversed(carries):         # oldest change first
                q = carry(q, c) if k == "carry" else with_team(q, c)
            return q
    return None


def carry(prev: Query, q: Query) -> Query:
    """`prev` with the map, team, player or round of the follow-up `q`, in the follow-up's language."""
    changes = {"lang": q.lang}
    if q.map_named:
        changes.update(map=q.map, map_named=True)
    if q.teams:
        new = next((t for t in q.teams if t != prev.us), q.teams[0])
        if prev.them in prev.teams:
            changes["teams"] = [new if t == prev.them else t for t in prev.teams]
        else:
            changes["teams"] = [*([prev.us] if prev.us and prev.us in prev.teams else []), new]
        changes["them"] = new
    if q.player:
        changes["player"] = q.player
    if q.round_n is not None:
        changes["round_n"] = q.round_n
    return replace(prev, **changes)


def with_team(prev: Query, q: Query) -> Query:
    """The role question `q` about the teams (and map, unless `q` names one) of the earlier question `prev`."""
    them = prev.them or (prev.teams[0] if prev.teams else None)
    return replace(q, teams=list(prev.teams), us=q.us or prev.us, them=them,
                   map=q.map if q.map_named else prev.map, map_named=q.map_named or prev.map_named)


def _confidence(ev: intents.Evidence, t: dict) -> list:
    if ev.n is None:
        return []
    level = tools.confidence(ev.n)
    lines = [t["conf"].format(c=t["levels"][level]) + t[f"conf_{level}"]]
    if ev.calls:
        lines.append(t["conf_calls"].format(x=", ".join(f"{ev.calls[k]} {t['levels'][k]}" for k in ("high", "medium", "low") if ev.calls.get(k))))
    return lines


def _no_previous(q: Query) -> Reply:
    t = L(q.lang)
    return Reply("followup_none", t["no_previous"] + "\n" + "\n".join("• " + s for s in intents.suggestions(q.ctx, q.lang)))


def respond(q: Query, history, catalog: Catalog) -> Reply | None:
    """The reply to a follow-up, or None when `q` is a new question."""
    k = kind(q)
    if k is None:
        return None
    prev = previous_question(history, q.ctx, catalog)
    if k == "carry":
        return intents.respond(carry(prev, q)) if prev else None
    if k == "role":
        return intents.respond(with_team(prev, q)) if prev else None
    if prev is None:
        return _no_previous(q)
    ev = intents.evidence_for(replace(prev, lang=q.lang))
    if ev is None:
        return _no_previous(q)
    t = L(q.lang)
    if k == "why":
        lines = [t["why_head"]] + ["• " + w for w in ev.why or [t["none"]]] + [f"\n_{ev.sample}_"]
        return Reply("followup_why", "\n".join(lines))
    return Reply("followup_sure", "\n".join([t["sure_head"], ev.sample, *_confidence(ev, t), t["sure_tail"]]))
