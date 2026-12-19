"""Understanding a question: language, teams, players, map and round number.

`parse(message, ctx, catalog)` turns the raw text plus the screen context sent by the web app into
a `Query`. The intents (intents.py) only look at a Query, never at the raw string, so the matching
rules stay small and every entity is resolved once, with the same rules everywhere:
- names match whole words only; longer names win ("Cloud9 GC" before "Cloud9");
- teams keep the order in which they appear in the message;
- names that are also common words ("Fusion", "star") only match when written with a capital;
- the screen's map only applies while the question is about the screen's matchup.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAPS = ("abyss", "ascent", "bind", "breeze", "corrode", "fracture", "haven", "icebox", "lotus", "pearl", "split", "sunset")

COMMON_WORDS = {
    "none", "star", "fire", "heat", "wire", "leaf", "bang", "fate", "bell", "yay", "icy", "aura", "nova", "chip",
    "lay", "ash", "boo", "bob", "mix", "kiss", "fusion", "evolution", "meteor", "overkill", "ascend", "divine",
    "ret", "peep", "poly", "zap", "gray", "viva", "prix", "lily", "ivy", "may", "best", "map",
}

_RO_CHARS = re.compile(r"[ăâîșțşţ]")
_RO_STRONG = re.compile(r"\b(salut|bun[aă]|mersi|merci|mul[țt]umesc|mul[țt]umim|cum|unde|hart[aă]|h[aă]r[țt]i|rund[aă]|explic[aă]|"
                        r"gre[șs]it|batem|bate[mț]i?|[îi]mpotriva|alegem|ban[aă]m|glum[aă]|spune|juc[aă]tor(ul)?|echipa|echipei|"
                        r"meciul|strategie|suntem|putem|po[țt]i|vreau|ajut[aă]?|sigur[aă]?|e[șs]ti|dece|cine|"
                        r"ce (?:face|fac|este|sunt)|func[țt]ioneaz[aă]|[îi]nseamn[aă])\b")
_RO_WEAK = re.compile(r"\b(ce|si|și|sa|să|eu|noi|pe|de|cu|la|ne|ni|lor|contra)\b")
_ROUND = re.compile(r"\b(?:round|runda|rundă|r)\s*#?(\d{1,2})\b")
_WE_ARE = re.compile(r"\b(?:we are|we're|suntem|noi suntem|as)\s+$")


def detect_lang(text: str) -> str:
    """'ro' for Romanian, otherwise 'en'."""
    low = text.lower()
    if _RO_CHARS.search(low) or _RO_STRONG.search(low) or len(_RO_WEAK.findall(low)) >= 2:
        return "ro"
    return "en"


def display_name(name: str) -> str:
    """Team name without the data feed's duplicate marker: "LOUD (1)" -> "LOUD"."""
    return re.sub(r"\s*\(\d+\)$", "", name or "").strip()


def _clean_team_name(name: str) -> str:
    return display_name(name).lower()


def _find_spans(text_low: str, text_orig: str, name: str):
    """Whole-word occurrences of `name`; common words must be capitalised in the original text."""
    same_length = len(text_low) == len(text_orig)
    for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text_low):
        if name in COMMON_WORDS and not (same_length and text_orig[m.start()].isupper()):
            continue
        yield m.start(), m.end()


@dataclass(frozen=True)
class Catalog:
    """The teams and players the assistant knows (store.index() in the app, synthetic in tests)."""

    teams: dict
    players: dict

    @classmethod
    def from_index(cls, idx: dict) -> "Catalog":
        return cls(idx["teams"], idx["players"])

    def team_name(self, tid) -> str:
        return self.teams.get(tid, {}).get("name", str(tid))

    def _teams_by_name(self) -> list:
        """(clean name, team id), longest names first; duplicates resolved to the team with most games."""
        best = {}
        for t in self.teams.values():
            nm = _clean_team_name(t["name"])
            if len(nm) >= 2 and nm != "gc" and (nm not in best or t["games"] > self.teams[best[nm]]["games"]):
                best[nm] = t["id"]
        return sorted(best.items(), key=lambda kv: -len(kv[0]))

    def team_id(self, name_or_id):
        if not name_or_id:
            return None
        if name_or_id in self.teams:
            return name_or_id
        q = _clean_team_name(str(name_or_id))
        exact = [tid for nm, tid in self._teams_by_name() if nm == q]
        if exact:
            return exact[0]
        partial = sorted((t for t in self.teams.values() if q in t["name"].lower()), key=lambda t: -t["games"])
        return partial[0]["id"] if partial else None

    def find_teams(self, text: str) -> list:
        """Team mentions as (start, end, team id), in order of appearance, without overlaps."""
        low, found = text.lower(), []
        for nm, tid in self._teams_by_name():
            for s, e in _find_spans(low, text, nm):
                if not any(s < fe and fs < e for fs, fe, _ in found):
                    found.append((s, e, tid))
        return sorted(found)

    def find_player(self, text: str, blocked=()):
        """The player named in the text (most games wins a tie), ignoring spans already used by teams."""
        low, best = text.lower(), None
        for pid, p in self.players.items():
            nm = p["name"].lower()
            if len(nm) < 3:
                continue
            for s, e in _find_spans(low, text, nm):
                if any(s < be and bs < e for bs, be in blocked):
                    continue
                if best is None or len(p["games"]) > len(self.players[best]["games"]):
                    best = pid
                break
        return best

    def player_id(self, name_or_id):
        if name_or_id in self.players:
            return name_or_id
        return self.find_player(str(name_or_id))


@dataclass
class Query:
    text: str
    low: str
    lang: str
    ctx: dict
    teams: list = field(default_factory=list)
    us: str | None = None
    them: str | None = None
    player: str | None = None       # player named in the message
    map: str | None = None
    map_named: bool = False
    round_n: int | None = None

    def has(self, pattern) -> bool:
        return re.search(pattern, self.low) is not None

    @property
    def player_or_ctx(self):
        return self.player or self.ctx.get("player_id")

    @property
    def series(self):
        return (self.ctx["series_id"], self.ctx["game_id"]) if self.ctx.get("series_id") and self.ctx.get("game_id") else None


def _blank(text: str, spans) -> str:
    out = list(text)
    for s, e in spans:
        out[s:e] = " " * (e - s)
    return "".join(out)


def _us_from_we_are(text_low: str, teams_at: list):
    """The team written right after 'we are' / 'suntem' / 'as'."""
    for start, tid in teams_at:
        if _WE_ARE.search(text_low[:start]):
            return tid
    return None


def parse(message: str, ctx: dict, catalog: Catalog) -> Query:
    text = (message or "").strip()
    low = text.lower()
    ctx = {k: v for k, v in (ctx or {}).items() if v}
    mentions = catalog.find_teams(text)
    spans = [(s, e) for s, e, _ in mentions]
    teams = list(dict.fromkeys(tid for _, _, tid in mentions))
    rest = _blank(low, spans)                      # team names may contain digits ("100 Thieves")
    player = catalog.find_player(text, blocked=spans)
    us = _us_from_we_are(low, [(s, tid) for s, _, tid in mentions]) or ctx.get("team_id")
    them = next((t for t in teams if t != us), None)
    if them is None and not teams:
        them = ctx.get("opponent_id")
    named_map = next((m for m in MAPS if re.search(rf"\b{m}\b", rest)), None)
    on_screen = not teams or set(teams) <= {ctx.get("team_id"), ctx.get("opponent_id")}
    rn = _ROUND.search(rest)
    return Query(text=text, low=low, lang=detect_lang(text), ctx=ctx, teams=teams, us=us, them=them, player=player,
                 map=named_map or (ctx.get("map") if on_screen else None), map_named=named_map is not None,
                 round_n=int(rn.group(1)) if rn else None)
