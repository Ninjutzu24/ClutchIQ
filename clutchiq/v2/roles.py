"""Agent roles: which agent is a duelist, initiator, controller or sentinel.

This is general game knowledge (the role Riot gives each agent), not match data; it is the same table as
AGENT_ROLE in web/app.js. Who played which agent always comes from the parsed games (comps.py), so
"who is their duelist?" is answered from the data with this table only naming the role.
"""
from __future__ import annotations

import re

ROLES = ("duelist", "initiator", "controller", "sentinel")

ROLE = {
    "jett": "duelist", "raze": "duelist", "reyna": "duelist", "phoenix": "duelist", "neon": "duelist", "yoru": "duelist",
    "iso": "duelist", "waylay": "duelist",
    "sova": "initiator", "breach": "initiator", "skye": "initiator", "kayo": "initiator", "fade": "initiator",
    "gekko": "initiator", "tejo": "initiator",
    "omen": "controller", "brimstone": "controller", "viper": "controller", "astra": "controller", "harbor": "controller",
    "clove": "controller",
    "sage": "sentinel", "cypher": "sentinel", "killjoy": "sentinel", "chamber": "sentinel", "deadlock": "sentinel",
    "vyse": "sentinel", "veto": "sentinel",
}

AGENT_NAMES = {"kayo": "KAY/O"}

# role words in English and Romanian; "Sentinels" (the team) is not the role "sentinel"
WORDS = {
    "duelist": r"duel[iș]st\w*",
    "initiator": r"ini[țţt]iator\w*",
    "controller": r"controller\w*|smoker\w*",
    "sentinel": r"sentinel(?!s\b)\w*|santinel\w*",
}


def agent_name(agent: str) -> str:
    return AGENT_NAMES.get(agent, agent.title())


def agents_of(role: str) -> list:
    """The agents of a role, in table order."""
    return [a for a, r in ROLE.items() if r == role]


def role_in(q) -> str | None:
    """The role a question asks about ("their duelist", "duelistul lor"), or None."""
    for role, pattern in WORDS.items():
        if re.search(r"\b(?:" + pattern + r")", q.low):
            return role
    return None
