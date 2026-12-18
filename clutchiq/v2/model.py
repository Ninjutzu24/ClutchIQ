"""Data model: a round and the moments inside it.

`Round` is a read-only view over one parsed round dict (as written by parse_val.py), with the
questions every analysis asks: who is on which team and side, who was alive before an event,
was the spike down, where was everybody.

`Moment` is one kill seen from one team: the numbers on each side, the spike, the geometry
around the victim and the team's win chance before and after. Explanation rules (explain.py)
only ever look at a Moment, which keeps each rule a one-line predicate.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property

ISOLATED_M = 15.0    # metres: no teammate closer than this means nobody could trade you
NEAR_M = 20.0        # metres: enemies this close are part of the same fight
KNOWN_WINDOW = 8.0   # seconds a "last known position" stays valid
TRADE_WINDOW = 5.0   # seconds: a death avenged within this window counts as traded


def dist_m(a, b) -> float:
    """Distance in metres between two world positions (world units are centimetres)."""
    return math.hypot(a[0] - b[0], a[1] - b[1]) / 100.0


class Round:
    """Read-only view over one parsed round."""

    def __init__(self, raw: dict):
        self.raw = raw

    @property
    def n(self):
        return self.raw["n"]

    @property
    def players(self) -> dict:
        return self.raw["players"]

    @property
    def events(self) -> list:
        return self.raw["events"]

    @property
    def sides(self) -> dict:
        return self.raw["sides"]

    @property
    def winner(self):
        return self.raw["winner"]

    @property
    def tracks(self) -> dict:
        return self.raw.get("tracks") or {}

    @cached_property
    def attacker(self):
        return next((tid for tid, side in self.sides.items() if side == "attacker"), None)

    @cached_property
    def teams(self) -> set:
        return {p["team"] for p in self.players.values()}

    def team_of(self, pid):
        return self.players.get(pid, {}).get("team")

    def side_of(self, team):
        return self.sides.get(team)

    def name_of(self, pid) -> str:
        return self.players.get(pid, {}).get("name", "?")

    @cached_property
    def death_time(self) -> dict:
        """First time each player died in the round."""
        out = {}
        for e in self.events:
            if e["type"] == "kill":
                out.setdefault(e["victim"], e["t"])
        return out

    def alive_before(self, idx: int) -> set:
        """Players still alive just before event `idx`."""
        dead = {e["victim"] for e in self.events[:idx] if e["type"] == "kill"}
        return {pid for pid in self.players if pid not in dead}

    def headcount(self, alive: set, team) -> tuple[int, int]:
        """(alive on `team`, alive on the other team)."""
        mine = sum(1 for pid in alive if self.team_of(pid) == team)
        return mine, len(alive) - mine

    def planted_by(self, t: float) -> bool:
        return any(e["type"] == "plant" and e["t"] <= t for e in self.events)

    def positions_at(self, T: float) -> dict:
        """Last known position of every player still alive at time T."""
        out = {}
        for pid, track in self.tracks.items():
            if self.death_time.get(pid, 1e9) < T:
                continue
            last = None
            for t, x, y in track:
                if t > T + 0.05:
                    break
                last = (t, x, y)
            if last and T - last[0] <= KNOWN_WINDOW:
                out[pid] = (last[1], last[2])
        return out


def _for_team(p_att: float, side) -> float:
    return p_att if side == "attacker" else 1 - p_att


@dataclass(frozen=True)
class Moment:
    """One kill seen from one team (the victim's team for a death, the killer's for a kill)."""

    idx: int
    t: float
    victim: str
    killer: str | None
    team: str | None
    side: str | None
    us: int
    them: int
    victim_name: str = ""
    killer_name: str = ""
    zone: str | None = None
    weapon: str | None = None           # weapon that made the kill
    victim_weapon: str | None = None    # primary weapon the victim bought
    killer_weapon: str | None = None
    planted: bool = False
    opening: bool = False
    traded: bool = False
    nearest_mate_m: float | None = None  # victim's closest teammate (deaths only)
    foes_near: int = 0                   # enemies within NEAR_M of the victim (deaths only)
    killer_dist_m: float | None = None
    win_before: float = 0.5              # this team's round win chance
    win_after: float = 0.5

    @property
    def isolated(self) -> bool:
        if self.nearest_mate_m is None:
            return self.us > 1           # teammates alive but none seen nearby
        return self.nearest_mate_m > ISOLATED_M

    @property
    def last_alive(self) -> bool:
        return self.us == 1

    @classmethod
    def _common(cls, rnd: Round, idx: int, ev: dict, team) -> dict:
        side = rnd.side_of(team)
        us, them = rnd.headcount(rnd.alive_before(idx), team)
        v, k = ev["victim"], ev.get("killer")
        return dict(
            idx=idx, t=ev["t"], victim=v, killer=k, team=team, side=side, us=us, them=them,
            victim_name=rnd.name_of(v), killer_name=rnd.name_of(k) if k else "",
            zone=ev.get("vzone"), weapon=ev.get("weapon"),
            victim_weapon=rnd.players.get(v, {}).get("weapon"),
            killer_weapon=rnd.players.get(k, {}).get("weapon") if k else None,
            planted=rnd.planted_by(ev["t"]), opening=bool(ev.get("opening")), traded=bool(ev.get("traded")),
            win_before=_for_team(ev["wp_att_before"], side), win_after=_for_team(ev["wp_att_after"], side),
        )

    @classmethod
    def for_victim(cls, rnd: Round, idx: int, ev: dict) -> "Moment":
        """A death, with the geometry around the victim."""
        team = rnd.team_of(ev["victim"])
        base = cls._common(rnd, idx, ev, team)
        pos = rnd.positions_at(ev["t"] - 0.01)
        vpos = tuple(ev["vpos"]) if ev.get("vpos") else pos.get(ev["victim"])
        nearest = foes = kdist = None
        if vpos:
            mates = [dist_m(vpos, xy) for p, xy in pos.items() if p != ev["victim"] and rnd.team_of(p) == team]
            nearest = min(mates) if mates else None
            foes = sum(1 for p, xy in pos.items()
                       if rnd.team_of(p) not in (None, team) and dist_m(vpos, xy) <= NEAR_M)
            kdist = dist_m(vpos, ev["kpos"]) if ev.get("kpos") else None
        return cls(**base, nearest_mate_m=nearest, foes_near=foes or 0, killer_dist_m=kdist)

    @classmethod
    def for_killer(cls, rnd: Round, idx: int, ev: dict) -> "Moment":
        """A kill, from the killer's team."""
        return cls(**cls._common(rnd, idx, ev, rnd.team_of(ev["killer"])))
