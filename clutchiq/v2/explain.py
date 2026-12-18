"""Rule-based explanations for deaths and kills.

Each rule is a small function `Moment -> Advice | None`. The rules are tried in order and the first
one that answers gives the tag and the "try next time" tip, so a new rule is one function plus
one entry in DEATH_RULES (and a label in TAG_LABELS for the career page).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ..parse_val import WEAPON_PRICE
from .model import ISOLATED_M, TRADE_WINDOW, Moment, Round

CHEAP_GUN = 2000       # credits: below this a gun counts as a light buy
LONG_RANGE_M = 15.0


@dataclass(frozen=True)
class Advice:
    tag: str
    tip: str


Rule = Callable[[Moment], "Advice | None"]

TAG_LABELS = {
    "dry_entry": "First fight with no trade partner",
    "isolated": "Isolated, no teammate in trade range",
    "postplant_peek": "Taking duels after the plant while ahead",
    "advantage_wasted": "Dying alone with the numbers advantage",
    "outnumbered": "Fighting 2+ enemies at once",
    "range_eco": "Long-range duels on a light buy",
    "clutch_lost": "Lost clutch situations",
    "duel": "Clean duels lost",
    "traded": "Traded deaths (fine)",
}


def _cheap(weapon) -> bool:
    return WEAPON_PRICE.get(weapon, 0) < CHEAP_GUN


def _with_article(word: str) -> str:
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


# ------------------------------------------------------------------ death rules (first match wins)

def traded(m: Moment):
    if m.traded:
        return Advice("traded", "Good spacing: you were traded. Keep playing this close to your partner.")


def clutch_lost(m: Moment):
    if m.last_alive and m.them >= 2:
        return Advice("clutch_lost", f"Last alive vs {m.them}: take fights one at a time — use the spike/time to force "
                                     "them to come to you, and reposition after every kill.")


def dry_entry(m: Moment):
    if m.opening and m.isolated:
        return Advice("dry_entry", "First fight of the round with no trade partner. Peek together (teammate within ~10 m) "
                                   "or use utility before taking the duel.")


def postplant_peek(m: Moment):
    if m.planted and m.side == "attacker" and m.us >= m.them:
        return Advice("postplant_peek", "Post-plant with the advantage: the clock works for you. Hold a safe angle and "
                                        "let them come to you instead of taking the duel.")


def advantage_wasted(m: Moment):
    if m.us > m.them and m.isolated:
        return Advice("advantage_wasted", "You were a player up but fought alone. With the numbers advantage, group up "
                                          "and trade together.")


def outnumbered(m: Moment):
    if m.foes_near >= 2:
        return Advice("outnumbered", f"You were fighting {m.foes_near} enemies at once in {m.zone or 'this area'}. "
                                     "Fall back to a teammate or isolate one duel with utility.")


def isolated(m: Moment):
    if m.isolated:
        return Advice("isolated", f"You were isolated in {m.zone or 'this area'}. Stay within trade distance or rotate earlier.")


def range_eco(m: Moment):
    vw, kw, d = m.victim_weapon, m.killer_weapon, m.killer_dist_m
    if vw and kw and _cheap(vw) and not _cheap(kw) and d is not None and d > LONG_RANGE_M:
        return Advice("range_eco", f"{vw.title()} vs {kw.title()} at {d:.0f} m: on a light buy, play close angles "
                                   "where your gun can win.")


def duel(m: Moment):
    return Advice("duel", "Clean duel lost. Check the crosshair placement and the angle you held in the VOD.")


DEATH_RULES: tuple[Rule, ...] = (traded, clutch_lost, dry_entry, postplant_peek, advantage_wasted,
                                 outnumbered, isolated, range_eco, duel)


# ------------------------------------------------------------------ kill rules (first match wins)

def clutch_kill(m: Moment):
    if m.last_alive:
        return Advice("clutch_kill", f"Clutch situation (1v{m.them}): you isolated a single duel instead of fighting everyone at once.")


def opening_kill(m: Moment):
    if m.opening:
        return Advice("opening_kill", "Strong first contact: the round started 5v4 for your team. This is the duel to keep taking.")


def turned_disadvantage(m: Moment):
    if m.us < m.them:
        return Advice("turned_disadvantage", "You turned a disadvantage around by winning this duel. It was a high-value fight.")


def postplant_hold(m: Moment):
    if m.planted and m.side == "attacker":
        return Advice("postplant_hold", "Good post-plant: you held a position and let them come into your crosshair.")


def retake_kill(m: Moment):
    if m.planted and m.side == "defender":
        return Advice("retake_kill", "Retake kill: you opened the site for your team to reach the spike.")


def converted(m: Moment):
    return Advice("converted", "You converted the advantage by winning this duel.")


KILL_RULES: tuple[Rule, ...] = (clutch_kill, opening_kill, turned_disadvantage, postplant_hold, retake_kill, converted)


def _first(rules, m: Moment) -> Advice:
    for rule in rules:
        advice = rule(m)
        if advice is not None:
            return advice
    raise LookupError("rule list must end with a catch-all")


def advise_death(m: Moment) -> Advice:
    return _first(DEATH_RULES, m)


def advise_kill(m: Moment) -> Advice:
    return _first(KILL_RULES, m)


# ------------------------------------------------------------------ facts (what happened, in plain words)

def death_facts(m: Moment, second_person: bool = True, team_name: str | None = None) -> str:
    if second_person:
        you, your, Your, owner = "you", "your", "Your", "Your team"
    else:
        you, your, Your, owner = m.victim_name, f"{m.victim_name}'s", f"{m.victim_name}'s", team_name or "The team"
    facts = [f"It was {m.us}v{m.them}" + (" with the spike planted" if m.planted else "") + "."]
    if m.killer:
        gun = m.weapon or m.killer_weapon or "weapon"
        facts.append(f"{m.killer_name} killed {you} with {_with_article(gun)}"
                     + (f" from {m.killer_dist_m:.0f} m" if m.killer_dist_m is not None else "") + ".")
    if m.nearest_mate_m is not None:
        too_far = m.nearest_mate_m > ISOLATED_M
        facts.append(f"{Your} closest teammate was {m.nearest_mate_m:.0f} m away" + (f" — too far to trade {you}." if too_far else "."))
    elif m.us > 1:
        facts.append(f"None of {your} teammates had been seen nearby in the last few seconds.")
    if m.traded:
        facts.append(f"A teammate traded {you} within {TRADE_WINDOW:.0f} seconds.")
    facts.append(f"{owner}'s chance to win the round went {m.win_before:.0%} → {m.win_after:.0%}.")
    return " ".join(facts)


def kill_facts(m: Moment) -> str:
    what = "Opening kill" if m.opening else ("Clutch kill" if m.last_alive else "Kill")
    return (f"{what} on {m.victim_name} in {m.zone or 'the site'} while {m.us}v{m.them}"
            f"{' after the plant' if m.planted else ''}. Your team's win chance went {m.win_before:.0%} → {m.win_after:.0%}.")


# ------------------------------------------------------------------ public API (same shapes as v1)

def explain_death(rnd: dict, idx: int, ev: dict, second_person: bool = True, team_names: dict | None = None) -> dict:
    """Plain-language explanation + tip for one death (`ev` is the reviewed event)."""
    m = Moment.for_victim(Round(rnd), idx, ev)
    advice = advise_death(m)
    return {"facts": death_facts(m, second_person, (team_names or {}).get(m.team)), "tip": advice.tip, "tag": advice.tag,
            "nearest_m": m.nearest_mate_m, "us": m.us, "them": m.them, "planted": m.planted, "isolated": m.isolated}


def explain_kill(rnd: dict, idx: int, ev: dict) -> dict:
    m = Moment.for_killer(Round(rnd), idx, ev)
    return {"facts": kill_facts(m), "tip": advise_kill(m).tip}
