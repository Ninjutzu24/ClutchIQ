"""Post-match review for one VALORANT map.

Every kill, plant and defuse gets the win-probability swing it caused (WPA, "win probability
added"). Good swings are graded Brilliant / Great / Good; for the victims, losses are graded
Inaccuracy / Mistake / Blunder. A death that a teammate trades quickly only counts half.

Pipeline for one round:  win curve -> swings per event -> trades -> opening -> grades.
Pipeline for one map:    review every round -> tally players and zones -> tag rounds -> insights.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .. import winprob
from .model import TRADE_WINDOW, Round

GRADES_GOOD = [(0.35, "brilliant"), (0.20, "great"), (0.10, "good")]
GRADES_BAD = [(0.35, "blunder"), (0.20, "mistake"), (0.10, "inaccuracy")]
GRADE_NAMES = ("brilliant", "great", "good", "inaccuracy", "mistake", "blunder")
TRADED_BLAME = 0.5      # share of the swing a traded death still costs

THROWN_FROM = 0.85      # lost a round after being at least this likely to win it
COMEBACK_FROM = 0.15    # won a round after being at most this likely to win it
UPSET_FROM = 0.25       # won a round that started at most this likely


def buy_type(rnd: dict, team_id) -> str:
    if (rnd["n"] or 0) in (1, 13):
        return "pistol"
    loadouts = [p["loadout"] or 0 for p in rnd["players"].values() if p["team"] == team_id]
    if not loadouts:
        return "unknown"
    avg = sum(loadouts) / len(loadouts)
    return "eco" if avg < 1500 else "force" if avg < 3700 else "full"


def grade(delta: float, bad: bool = False):
    for threshold, name in (GRADES_BAD if bad else GRADES_GOOD):
        if abs(delta) >= threshold:
            return name
    return None


_grade = grade   # v1 name


# ------------------------------------------------------------------ one round

def win_curve(rnd: dict, map_name: str) -> tuple[float, dict]:
    """Attacker win probability at round start and after every event index."""
    states = list(winprob.round_states(rnd, map_name))
    feats = [f for _, f in states if f is not None]
    probs = iter(winprob.predict(feats)) if feats else iter(())
    after = {idx: (0.0 if f is None else float(next(probs))) for idx, f in states}
    for i, ev in enumerate(rnd["events"]):
        if ev["type"] == "explode":
            after[i] = 1.0
    return after.get(-1, 0.5), after


def swing_events(r: Round, start: float, after: dict) -> tuple[list, list]:
    """Copy every event with its before/after probability and the swing for each team involved."""
    att = r.attacker
    prev = start
    timeline = [{"t": 0.0, "wp_att": round(start, 4), "label": "Round start"}]
    events = []
    for i, ev in enumerate(r.events):
        cur = after.get(i, prev)
        d_att = cur - prev
        e = dict(ev, wp_att_before=round(prev, 4), wp_att_after=round(cur, 4))
        if ev["type"] == "kill":
            sign = 1 if r.team_of(ev["victim"]) != att else -1      # defender died -> attackers gain
            e["swing_victim_team"] = round(-sign * d_att, 4)
            e["swing_killer_team"] = round(sign * d_att, 4) if ev.get("killer") else None
        elif ev["type"] in ("plant", "defuse"):
            e["swing_actor_team"] = round(d_att if r.team_of(ev.get("player")) == att else -d_att, 4)
        events.append(e)
        timeline.append({"t": ev["t"], "wp_att": round(cur, 4), "label": ev["type"]})
        prev = cur
    return events, timeline


def mark_trades(events: list, team_of: dict) -> None:
    """A death is traded when a teammate kills the killer within TRADE_WINDOW seconds."""
    death = {e["victim"]: (e["t"], e.get("killer")) for e in events if e["type"] == "kill"}
    for e in events:
        if e["type"] != "kill" or not e.get("killer") or e["killer"] not in death:
            continue
        t_avenged, avenger = death[e["killer"]]
        if 0 <= t_avenged - e["t"] <= TRADE_WINDOW and avenger and team_of.get(avenger) == team_of.get(e["victim"]):
            e["traded"] = True


def mark_opening(events: list) -> None:
    first = next((e for e in events if e["type"] == "kill" and e.get("killer")), None)
    if first is not None:
        first["opening"] = True


def grade_events(events: list) -> None:
    for e in events:
        if e["type"] == "kill":
            blame = e["swing_victim_team"] * (TRADED_BLAME if e.get("traded") else 1.0)
            e["death_grade"] = grade(blame, bad=True) if blame < 0 else None
            if e.get("killer") and e.get("swing_killer_team") is not None:
                e["kill_grade"] = grade(e["swing_killer_team"]) if e["swing_killer_team"] > 0 else None
        elif e["type"] in ("plant", "defuse"):
            e["grade"] = grade(e["swing_actor_team"]) if e["swing_actor_team"] > 0 else None


def review_round(rnd: dict, map_name: str) -> dict:
    """Attacker win probability after every event plus per-event WPA, trades and grades."""
    r = Round(rnd)
    start, after = win_curve(rnd, map_name)
    events, timeline = swing_events(r, start, after)
    timeline.append({"t": rnd.get("duration") or (timeline[-1]["t"] + 1),
                     "wp_att": 1.0 if r.winner == r.attacker else 0.0, "label": "Round end"})
    mark_trades(events, {pid: p["team"] for pid, p in r.players.items()})
    mark_opening(events)
    grade_events(events)
    during = [x["wp_att"] for x in timeline[:-1]]
    swings = [abs(e["wp_att_after"] - e["wp_att_before"]) for e in events]
    return {
        "attacker": r.attacker, "start_wp_att": round(start, 4), "max_wp_att": round(max(during), 4),
        "min_wp_att": round(min(during), 4), "timeline": timeline, "events": events,
        "key_event": swings.index(max(swings)) if swings else None,
    }


def clutch_of(rnd: dict):
    """The round winner's 1vN: the first moment the winning team was down to one player."""
    r = Round(rnd)
    if r.winner not in r.teams:
        return None
    alive = set(r.players)
    for e in r.events:
        if e["type"] != "kill":
            continue
        alive.discard(e["victim"])
        mine, them = r.headcount(alive, r.winner)
        if mine == 1 and them >= 1:
            last = next(p for p in alive if r.team_of(p) == r.winner)
            return {"player": last, "team": r.winner, "vs": them}
    return None


def round_tag(won: bool, start: float, best: float, worst: float):
    """Story of the round for the focus team (probabilities from the focus team's side)."""
    if not won and best >= THROWN_FROM:
        return "thrown"
    if won and worst <= COMEBACK_FROM:
        return "comeback"
    if won and start <= UPSET_FROM:
        return "upset"
    return None


# ------------------------------------------------------------------ one map

@dataclass
class PlayerTally:
    rounds: int = 0
    kills: int = 0
    deaths: int = 0
    opening_kills: int = 0
    opening_deaths: int = 0
    clutches: int = 0
    wpa: float = 0.0
    grades: Counter = field(default_factory=Counter)

    def add_kill(self, e: dict) -> None:
        self.wpa += e["swing_killer_team"]
        self.kills += 1
        if e.get("kill_grade"):
            self.grades[e["kill_grade"]] += 1
        if e.get("opening"):
            self.opening_kills += 1

    def add_death(self, e: dict) -> None:
        self.wpa += e["swing_victim_team"] * (TRADED_BLAME if e.get("traded") else 1.0)
        self.deaths += 1
        if e.get("opening"):
            self.opening_deaths += 1
        if e.get("death_grade"):
            self.grades[e["death_grade"]] += 1

    def add_objective(self, e: dict) -> None:
        self.wpa += e["swing_actor_team"]
        if e.get("grade"):
            self.grades[e["grade"]] += 1

    def row(self, pid: str, info: dict) -> dict:
        r = max(self.rounds, 1)
        g = self.grades
        # 100 minus weighted mistakes per round, plus impact
        penalty = (g["blunder"] * 3 + g["mistake"] * 1.5 + g["inaccuracy"] * 0.5) / r * 100 / 3
        impact = self.wpa / r * 100
        return {
            "id": pid, "name": info["name"], "team": info["team"],
            "agents": sorted(a for a in info["agents"] if a),
            "rounds": self.rounds, "kills": self.kills, "deaths": self.deaths,
            "opening_kills": self.opening_kills, "opening_deaths": self.opening_deaths,
            "clutches": self.clutches, "wpa": round(self.wpa, 3), "impact": round(impact, 1),
            "accuracy": round(max(0.0, min(100.0, 100 - penalty + impact)), 1),
            "grades": {name: int(g[name]) for name in GRADE_NAMES},
        }


@dataclass
class ZoneTally:
    deaths: int = 0
    untraded: int = 0
    cost: float = 0.0

    def add(self, e: dict) -> None:
        self.deaths += 1
        self.untraded += 0 if e.get("traded") else 1
        self.cost += e["swing_victim_team"]


_RV_CACHE: dict = {}


def review_game(series: dict, game: dict, focus_team=None) -> dict:
    """Cached: reviewing a map is deterministic, so keep results for repeated views/scouting."""
    key = (series["series_id"], game["game_id"], focus_team if focus_team in game["teams"] else None)
    hit = _RV_CACHE.get(key)
    if hit is None:
        if len(_RV_CACHE) > 1500:
            _RV_CACHE.clear()
        hit = _RV_CACHE[key] = _review_game(series, game, focus_team)
    return hit


def _review_game(series: dict, game: dict, focus_team=None) -> dict:
    winprob.load()
    teams = game["teams"]
    if focus_team not in teams:
        focus_team = next(iter(teams))
    opp = next((t for t in teams if t != focus_team), None)
    info: dict = {}
    tally: dict = defaultdict(PlayerTally)
    zones: dict = defaultdict(ZoneTally)
    rounds = []
    for rnd in game["rounds"]:
        rv = review_round(rnd, game["map"])
        for pid, p in rnd["players"].items():
            info.setdefault(pid, {"name": p["name"], "team": p["team"], "agents": set()})["agents"].add(p["agent"])
            tally[pid].rounds += 1
        for e in rv["events"]:
            if e["type"] == "kill":
                if e.get("killer") and e.get("swing_killer_team") is not None:
                    tally[e["killer"]].add_kill(e)
                tally[e["victim"]].add_death(e)
                if rnd["players"].get(e["victim"], {}).get("team") == focus_team:
                    zones[e.get("vzone") or "Unknown"].add(e)
            elif e["type"] in ("plant", "defuse"):
                tally[e["player"]].add_objective(e)
        clutch = clutch_of(rnd)
        if clutch:
            tally[clutch["player"]].clutches += 1
        rounds.append(_round_summary(rnd, rv, focus_team, opp, clutch))

    players = [tally[pid].row(pid, i) for pid, i in info.items()]
    players.sort(key=lambda p: (p["team"] != focus_team, -p["wpa"]))
    return {
        "series_id": series["series_id"], "event": series["event"], "date": series["date"],
        "game_id": game["game_id"], "map": game["map"], "teams": teams, "focus": focus_team,
        "opponent": opp, "winner": game["winner"], "final_score": final_score(game),
        "rounds": rounds, "players": players,
        "insights": insights(rounds, players, zones, focus_team, teams),
        "zones": sorted([{"zone": z, "deaths": v.deaths, "untraded": v.untraded, "cost": round(v.cost, 3)}
                         for z, v in zones.items()], key=lambda z: z["cost"]),
    }


def _round_summary(rnd: dict, rv: dict, focus, opp, clutch) -> dict:
    to_focus = (lambda p: p) if rv["attacker"] == focus else (lambda p: 1 - p)
    hi, lo = to_focus(rv["max_wp_att"]), to_focus(rv["min_wp_att"])
    start, best, worst = to_focus(rv["start_wp_att"]), max(hi, lo), min(hi, lo)
    won = rnd["winner"] == focus
    plant = next((e for e in rnd["events"] if e["type"] == "plant"), None)
    return {
        "n": rnd["n"], "side": rnd["sides"].get(focus), "won": won,
        "win_type": rnd.get("win_type"), "score": rnd["score"],
        "buy": {focus: buy_type(rnd, focus), opp: buy_type(rnd, opp)},
        "econ": rnd["econ"], "start_wp": round(start, 3), "best_wp": round(best, 3),
        "worst_wp": round(worst, 3), "tag": round_tag(won, start, best, worst),
        "site": plant.get("site") if plant else None,
        "clutch": clutch, "attacker": rv["attacker"], "review": rv, "players": rnd["players"],
        "duration": rnd.get("duration"),
        "tracks": rnd.get("tracks", {}), "util": rnd.get("util", []), "spike": rnd.get("spike", []),
    }


def final_score(game: dict) -> dict:
    score = {t: 0 for t in game["teams"]}
    for r in game["rounds"]:
        if r["winner"] in score:
            score[r["winner"]] += 1
    return score


_final_score = final_score   # v1 name


# ------------------------------------------------------------------ insights (one small function each)

@dataclass
class MapFacts:
    rounds: list
    players: list
    zones: dict
    focus: str
    team_name: str

    @property
    def mine(self) -> list:
        return [p for p in self.players if p["team"] == self.focus]


def thrown_insight(f: MapFacts):
    thrown = [r for r in f.rounds if r["tag"] == "thrown"]
    if thrown:
        worst = max(thrown, key=lambda r: r["best_wp"])
        yield {"kind": "thrown", "severity": "high",
               "text": f"{f.team_name} lost {len(thrown)} round(s) from a winning position. Worst: round {worst['n']} "
                       f"({worst['side']}), peak win chance {worst['best_wp']:.0%}. Review the post-plant / retake discipline.",
               "rounds": [r["n"] for r in thrown]}


def comeback_insight(f: MapFacts):
    comebacks = [r for r in f.rounds if r["tag"] == "comeback"]
    if comebacks:
        yield {"kind": "comeback", "severity": "good",
               "text": f"{f.team_name} won {len(comebacks)} round(s) from a losing position (≤15%). Keep what worked there.",
               "rounds": [r["n"] for r in comebacks]}


def openings_insight(f: MapFacts):
    won = sum(p["opening_kills"] for p in f.mine)
    lost = sum(p["opening_deaths"] for p in f.mine)
    if won + lost < 6:
        return
    rate = won / (won + lost)
    worst = max(f.mine, key=lambda p: p["opening_deaths"] - p["opening_kills"])
    advice = (f"{worst['name']} died first {worst['opening_deaths']} times; give them a safer first contact or a trade partner."
              if worst["opening_deaths"] - worst["opening_kills"] >= 2 else "")
    yield {"kind": "openings", "severity": "high" if rate < 0.4 else ("good" if rate > 0.6 else "medium"),
           "text": f"Opening duels: {won} won / {lost} lost ({rate:.0%}). " + advice}


def zone_insights(f: MapFacts):
    costly = sorted(((z, v) for z, v in f.zones.items() if v.untraded >= 3), key=lambda kv: kv[1].cost)
    for z, v in costly[:2]:
        yield {"kind": "zone", "severity": "medium",
               "text": f"{v.untraded} untraded deaths in {z} (cost ≈ {abs(v.cost):.1f} rounds of win chance). "
                       f"Play it with a trade partner or utility first."}


def economy_insight(f: MapFacts):
    force = [r for r in f.rounds if r["buy"].get(f.focus) == "force"]
    if len(force) >= 3:
        w, n = sum(r["won"] for r in force), len(force)
        bad = w / n < 0.35
        yield {"kind": "economy", "severity": "medium" if bad else "good",
               "text": f"Force buys: won {w}/{n}. " + ("Consider full saves to fix the economy for the next round." if bad
                                                      else "Your force buys are paying off.")}


def side_insights(f: MapFacts):
    for side in ("attacker", "defender"):
        rs = [r for r in f.rounds if r["side"] == side]
        if not rs:
            continue
        w = sum(r["won"] for r in rs)
        diff = w - sum(r["start_wp"] for r in rs)
        if abs(diff) >= 1.5:
            yield {"kind": "side", "severity": "good" if diff > 0 else "high",
                   "text": f"On {side} you won {w}/{len(rs)} rounds, {'+' if diff > 0 else ''}{diff:.1f} vs what the economy predicted. "
                           + ("Execution beat the odds." if diff > 0 else "Rounds were lost in execution, not in the buy phase.")}


def player_insights(f: MapFacts):
    if not f.mine:
        return
    top = max(f.mine, key=lambda p: p["wpa"])
    low = min(f.mine, key=lambda p: p["wpa"])
    yield {"kind": "mvp", "severity": "good",
           "text": f"Highest impact: {top['name']} (+{top['wpa']:.2f} rounds of win chance, {top['grades']['brilliant']} brilliant plays)."}
    if low["wpa"] < -0.5:
        yield {"kind": "player", "severity": "medium",
               "text": f"Most costly: {low['name']} ({low['wpa']:.2f} rounds of win chance, "
                       f"{low['grades']['mistake'] + low['grades']['blunder']} mistakes/blunders). Watch their deaths in the round list."}


INSIGHTS = (thrown_insight, comeback_insight, openings_insight, zone_insights, economy_insight, side_insights, player_insights)


def insights(rounds: list, players: list, zones: dict, focus, names: dict) -> list:
    """Plain-language 'where it went wrong / what to improve' notes for the coach."""
    facts = MapFacts(rounds, players, zones, focus, names.get(focus, "Your team"))
    return [note for build in INSIGHTS for note in build(facts)]
