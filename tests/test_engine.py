"""Unit tests that run without the GRID data (synthetic rounds) plus one
integration test that runs only when the local cache exists."""
import pytest

from clutchiq import review, winprob
from clutchiq.parse_val import MapGeo, _primary


def _round(events, winner="A"):
    players = {f"a{i}": {"name": f"a{i}", "team": "A", "agent": "x", "loadout": 4000, "weapon": "vandal", "armor": "heavy"} for i in range(5)}
    players.update({f"d{i}": {"name": f"d{i}", "team": "D", "agent": "y", "loadout": 4000, "weapon": "vandal", "armor": "heavy"} for i in range(5)})
    return {"n": 5, "sides": {"A": "attacker", "D": "defender"}, "score": {"A": 2, "D": 2},
            "econ": {}, "players": players, "events": events, "winner": winner, "duration": 90}


def test_round_states_tracks_alive_and_plant():
    r = _round([
        {"t": 20, "type": "kill", "killer": "a0", "victim": "d0"},
        {"t": 40, "type": "plant", "player": "a1"},
        {"t": 60, "type": "kill", "killer": "d1", "victim": "a2"},
    ])
    states = list(winprob.round_states(r, "haven"))
    assert states[0][1]["att_alive"] == 5 and states[0][1]["def_alive"] == 5
    assert states[1][1]["def_alive"] == 4
    assert states[2][1]["planted"] == 1.0 and states[2][1]["time_left"] == winprob.SPIKE_TIME
    assert states[3][1]["att_alive"] == 4 and states[3][1]["time_left"] == pytest.approx(25.0)


def test_defuse_is_terminal():
    r = _round([{"t": 30, "type": "plant", "player": "a0"}, {"t": 60, "type": "defuse", "player": "d0"}], winner="D")
    states = list(winprob.round_states(r, "haven"))
    assert states[-1][1] is None


def test_buy_types():
    r = _round([])
    assert review.buy_type(r, "A") == "full"
    for p in r["players"].values():
        p["loadout"] = 900
    assert review.buy_type(r, "A") == "eco"
    r["n"] = 13
    assert review.buy_type(r, "A") == "pistol"


def test_grades_thresholds():
    assert review._grade(0.40) == "brilliant"
    assert review._grade(0.21) == "great"
    assert review._grade(-0.36, bad=True) == "blunder"
    assert review._grade(0.02) is None


def test_primary_weapon_and_armor():
    items = [{"id": "classic"}, {"id": "vandal"}, {"id": "heavyshield"}]
    assert _primary(items) == ("vandal", "heavy")


def test_callouts_haven_site():
    geo = MapGeo("haven")
    assert geo.site(6192.1, -9215.3) == "A"
    assert geo.callout(-2378.1, -9010.5) == "C Site"


def test_review_round_on_real_model():
    try:
        winprob.load()
    except SystemExit:
        pytest.skip("model not built")
    r = _round([
        {"t": 15, "type": "kill", "killer": "a0", "victim": "d0"},
        {"t": 16, "type": "kill", "killer": "d1", "victim": "a0"},
    ], winner="D")
    rv = review.review_round(r, "haven")
    ev = rv["events"]
    assert ev[0]["wp_att_after"] > ev[0]["wp_att_before"]   # attackers gain from the opening kill
    assert ev[0].get("opening")
    assert ev[1].get("wp_att_after") < ev[1]["wp_att_before"]
    assert rv["timeline"][-1]["wp_att"] == 0.0


def test_positions_and_death_explanation():
    from clutchiq import playerreview
    r = _round([
        {"t": 20, "type": "kill", "killer": "d0", "victim": "a0", "kpos": [0, 2000], "vpos": [0, 0], "vzone": "A Main"},
    ], winner="D")
    r["tracks"] = {"a0": [[18, 0, 0]], "a1": [[19, 3000, 0]], "d0": [[19, 0, 2000]], "d1": [[1, 9000, 9000]]}
    pos = playerreview.positions_at(r, 19.9)
    assert "a1" in pos and "d1" not in pos          # d1's last sample is too old
    ev = dict(r["events"][0], wp_att_before=0.5, wp_att_after=0.35, opening=True)
    ex = playerreview.explain_death(r, 0, ev)
    assert ex["isolated"] and ex["nearest_m"] == 30.0
    assert ex["tag"] == "dry_entry"
    assert "5v5" in ex["facts"]


def test_rating_letters():
    from clutchiq.playerreview import rating
    assert rating(7) == "A+" and rating(0) == "C" and rating(-9) == "F"


# ------------------------------------------------------------------ v2 engine
from collections import Counter

from clutchiq.v2 import explain as x2
from clutchiq.v2 import playerreview as pr2
from clutchiq.v2 import review as rv2
from clutchiq.v2.model import Moment, Round


def _moment(**kw):
    base = dict(idx=3, t=40.0, victim="a0", killer="d0", team="A", side="attacker", us=3, them=3,
                victim_name="a0", killer_name="d0", zone="B Main", nearest_mate_m=5.0)
    base.update(kw)
    return Moment(**base)


def test_v2_round_model_alive_counts_and_plant():
    r = Round(_round([
        {"t": 10, "type": "kill", "killer": "a0", "victim": "d0"},
        {"t": 30, "type": "plant", "player": "a1", "site": "A"},
        {"t": 50, "type": "kill", "killer": "d1", "victim": "a2"},
    ]))
    assert r.attacker == "A" and r.side_of("D") == "defender"
    assert r.headcount(r.alive_before(0), "A") == (5, 5)
    assert r.headcount(r.alive_before(3), "A") == (4, 4)
    assert r.headcount(r.alive_before(3), "D") == (4, 4)
    assert not r.planted_by(29.9) and r.planted_by(30)


def test_v2_positions_match_v1():
    raw = _round([{"t": 20, "type": "kill", "killer": "d0", "victim": "a0"}])
    raw["tracks"] = {"a0": [[18, 0, 0]], "a1": [[19, 3000, 0]], "d0": [[19, 0, 2000]], "d1": [[1, 9000, 9000]]}
    assert pr2.positions_at(raw, 19.9) == playerreview_v1().positions_at(raw, 19.9)
    assert "a0" not in pr2.positions_at(raw, 25)        # dead players have no position


def playerreview_v1():
    from clutchiq import playerreview
    return playerreview


def test_v2_moment_from_kill():
    raw = _round([{"t": 20, "type": "kill", "killer": "d0", "victim": "a0", "kpos": [0, 2000], "vpos": [0, 0],
                   "vzone": "A Main", "weapon": "operator"}])
    raw["tracks"] = {"a1": [[19, 3000, 0]], "d1": [[19, 0, 1500]], "d2": [[19, 500, 0]]}
    ev = dict(raw["events"][0], wp_att_before=0.5, wp_att_after=0.35, opening=True)
    m = Moment.for_victim(Round(raw), 0, ev)
    assert (m.us, m.them, m.side) == (5, 5, "attacker")
    assert m.nearest_mate_m == 30.0 and m.isolated
    assert m.killer_dist_m == 20.0 and m.foes_near == 2
    assert m.win_before == 0.5 and m.win_after == 0.35
    k = Moment.for_killer(Round(raw), 0, ev)
    assert k.team == "D" and k.win_before == 0.5 and k.win_after == pytest.approx(0.65)


def test_v2_each_death_rule_in_isolation():
    assert x2.traded(_moment(traded=True)).tag == "traded"
    assert x2.traded(_moment()) is None
    assert x2.clutch_lost(_moment(us=1, them=3)).tag == "clutch_lost"
    assert x2.clutch_lost(_moment(us=1, them=1)) is None
    assert x2.dry_entry(_moment(opening=True, nearest_mate_m=25.0)).tag == "dry_entry"
    assert x2.dry_entry(_moment(opening=True, nearest_mate_m=5.0)) is None
    assert x2.postplant_peek(_moment(planted=True, us=3, them=2)).tag == "postplant_peek"
    assert x2.postplant_peek(_moment(planted=True, side="defender", us=3, them=2)) is None
    assert x2.advantage_wasted(_moment(us=4, them=3, nearest_mate_m=30.0)).tag == "advantage_wasted"
    assert x2.advantage_wasted(_moment(us=4, them=3)) is None
    out = x2.outnumbered(_moment(foes_near=2))
    assert out.tag == "outnumbered" and "B Main" in out.tip
    assert x2.isolated(_moment(nearest_mate_m=None, us=3)).tag == "isolated"   # nobody seen nearby
    assert x2.isolated(_moment(nearest_mate_m=None, us=1)) is None             # last alive is not "isolated"
    eco = x2.range_eco(_moment(victim_weapon="sheriff", killer_weapon="vandal", killer_dist_m=25.0))
    assert eco.tag == "range_eco" and "Sheriff vs Vandal" in eco.tip
    assert x2.range_eco(_moment(victim_weapon="sheriff", killer_weapon="vandal", killer_dist_m=8.0)) is None
    assert x2.duel(_moment()).tag == "duel"


def test_v2_rules_priority_and_labels():
    assert [r.__name__ for r in x2.DEATH_RULES] == [
        "traded", "clutch_lost", "dry_entry", "postplant_peek", "advantage_wasted",
        "outnumbered", "isolated", "range_eco", "duel"]
    # traded wins over everything else, the catch-all always answers
    assert x2.advise_death(_moment(traded=True, us=1, them=4, opening=True)).tag == "traded"
    assert x2.advise_death(_moment(opening=True, us=4, them=3, nearest_mate_m=40.0)).tag == "dry_entry"
    assert x2.advise_death(_moment()).tag == "duel"
    for rule in x2.DEATH_RULES:
        a = rule(_moment(traded=True, opening=True, us=1, them=3, foes_near=3, nearest_mate_m=40.0,
                         victim_weapon="sheriff", killer_weapon="vandal", killer_dist_m=30.0, planted=True))
        assert a is None or a.tag in x2.TAG_LABELS


def test_v2_kill_rules():
    assert x2.advise_kill(_moment(us=1, them=3)).tag == "clutch_kill"
    assert x2.advise_kill(_moment(opening=True)).tag == "opening_kill"
    assert x2.advise_kill(_moment(us=2, them=3)).tag == "turned_disadvantage"
    assert x2.advise_kill(_moment(planted=True, side="attacker")).tag == "postplant_hold"
    assert x2.advise_kill(_moment(planted=True, side="defender")).tag == "retake_kill"
    assert x2.advise_kill(_moment()).tag == "converted"


def test_v2_explain_death_contract_and_text():
    raw = _round([{"t": 20, "type": "kill", "killer": "d0", "victim": "a0", "kpos": [0, 2000], "vpos": [0, 0],
                   "vzone": "A Main", "weapon": "operator"}], winner="D")
    raw["tracks"] = {"a0": [[18, 0, 0]], "a1": [[19, 3000, 0]], "d0": [[19, 0, 2000]], "d1": [[1, 9000, 9000]]}
    ev = dict(raw["events"][0], wp_att_before=0.5, wp_att_after=0.35, opening=True)
    ex = pr2.explain_death(raw, 0, ev)
    assert set(ex) == {"facts", "tip", "tag", "nearest_m", "us", "them", "planted", "isolated"}
    assert ex["isolated"] and ex["nearest_m"] == 30.0 and ex["tag"] == "dry_entry"
    assert "It was 5v5." in ex["facts"] and "with an operator from 20 m" in ex["facts"]
    assert "Your team's chance to win the round went 50% → 35%." in ex["facts"]
    third = pr2.explain_death(raw, 0, ev, second_person=False, team_names={"A": "Alpha"})
    assert "d0 killed a0 with" in third["facts"] and "Alpha's chance" in third["facts"]


def test_v2_buy_type_and_grades():
    r = _round([])
    assert rv2.buy_type(r, "A") == "full"
    for p in r["players"].values():
        p["loadout"] = 2500
    assert rv2.buy_type(r, "A") == "force"
    r["n"] = 1
    assert rv2.buy_type(r, "A") == "pistol"
    assert rv2.buy_type(r, "nobody") == "pistol"
    r["n"] = 4
    assert rv2.buy_type(r, "nobody") == "unknown"
    assert rv2.grade(0.40) == "brilliant" and rv2.grade(0.10) == "good" and rv2.grade(0.09) is None
    assert rv2.grade(-0.21, bad=True) == "mistake" and rv2.grade(-0.36, bad=True) == "blunder"


def test_v2_grade_thresholds_stay_in_sync_with_v1():
    assert rv2.GRADES_GOOD == review.GRADES_GOOD and rv2.GRADES_BAD == review.GRADES_BAD
    assert rv2.TRADE_WINDOW == review.TRADE_WINDOW


def test_v2_trades_and_opening():
    events = [
        {"t": 10, "type": "kill", "killer": "d0", "victim": "a0"},
        {"t": 13, "type": "kill", "killer": "a1", "victim": "d0"},   # a0 avenged after 3 s
        {"t": 30, "type": "kill", "killer": "d1", "victim": "a2"},
        {"t": 40, "type": "kill", "killer": "a3", "victim": "d1"},   # too late: not a trade
    ]
    team_of = {f"a{i}": "A" for i in range(5)} | {f"d{i}": "D" for i in range(5)}
    rv2.mark_trades(events, team_of)
    rv2.mark_opening(events)
    assert events[0].get("traded") and not events[2].get("traded")
    assert events[0].get("opening") and not any(e.get("opening") for e in events[1:])


def test_v2_clutch_is_found_even_if_the_loser_was_last_alive_first():
    kills = [("a0", "d0"), ("a0", "d1"), ("a0", "d2"), ("a0", "d3"),        # D down to 1 first (1v5)
             ("d4", "a0"), ("d4", "a1"), ("d4", "a2"), ("d4", "a3"),        # then A down to 1 (1v1)
             ("a4", "d4")]
    raw = _round([{"t": 5 + i, "type": "kill", "killer": k, "victim": v} for i, (k, v) in enumerate(kills)], winner="A")
    assert rv2.clutch_of(raw) == {"player": "a4", "team": "A", "vs": 1}
    assert review._clutch(raw, {"events": raw["events"]}) is None           # the v1 behaviour this fixes
    lost = _round(raw["events"][:8] + [{"t": 20, "type": "kill", "killer": "d4", "victim": "a4"}], winner="D")
    assert rv2.clutch_of(lost) == {"player": "d4", "team": "D", "vs": 5}


def test_v2_clutch_1v1_after_the_losers_1v2_failed():
    # Haven round 14 shape: 2v2, the loser is left alone in a 1v2, trades down to 1v1 and loses it
    kills = [("a0", "d0"), ("d1", "a0"), ("a1", "d1"), ("d2", "a1"), ("a2", "d2"), ("d3", "a2"),  # 2v2: a3,a4 vs d3,d4
             ("a4", "d3"),                                                                        # d4 alone, 1v2
             ("d4", "a4"),                                                                        # a3 vs d4, 1v1
             ("a3", "d4")]                                                                        # a3 wins it
    raw = _round([{"t": 10 + 3 * i, "type": "kill", "killer": k, "victim": v} for i, (k, v) in enumerate(kills)], winner="A")
    assert rv2.clutch_of(raw) == {"player": "a3", "team": "A", "vs": 1}
    assert review._clutch(raw, {"events": raw["events"]}) is None           # v1 stopped at the loser's 1v2
    # the loser's failed 1v2 is never a clutch, and a round the winner never got down to one has none
    assert rv2.clutch_of(_round(raw["events"][:7] + [{"t": 40, "type": "kill", "killer": "a4", "victim": "d4"}], winner="A")) is None


def test_v2_round_tags():
    assert rv2.round_tag(won=False, start=0.5, best=0.9, worst=0.3) == "thrown"
    assert rv2.round_tag(won=True, start=0.5, best=0.9, worst=0.1) == "comeback"
    assert rv2.round_tag(won=True, start=0.2, best=0.6, worst=0.2) == "upset"
    assert rv2.round_tag(won=True, start=0.5, best=0.8, worst=0.3) is None


def test_v2_patterns_do_not_crash_when_every_death_was_traded():
    st = pr2.DeathStats(deaths=4, isolated=0, opens_lost=0, tags=Counter(traded=4), untraded_zones=Counter())
    assert pr2.death_patterns(st) == [pr2.NO_PATTERN]
    st = pr2.DeathStats(deaths=10, isolated=6, opens_lost=3, tags=Counter(postplant_peek=2),
                        untraded_zones=Counter({"A Main": 3, "?": 5}))
    pats = pr2.death_patterns(st)
    assert len(pats) == 4 and "6 of your 10 deaths" in pats[0] and "A Main" in pats[1]
    assert pr2.rating(7) == "A+" and pr2.rating(0) == "C" and pr2.rating(-9) == "F"


def test_v2_review_round_on_real_model():
    try:
        winprob.load()
    except SystemExit:
        pytest.skip("model not built")
    raw = _round([
        {"t": 15, "type": "kill", "killer": "a0", "victim": "d0"},
        {"t": 16, "type": "kill", "killer": "d1", "victim": "a0"},
    ], winner="D")
    assert rv2.review_round(raw, "haven") == review.review_round(raw, "haven")


def _real_games(n):
    from clutchiq import store
    try:
        winprob.load()
        series = store.index()["series"]
    except (SystemExit, FileNotFoundError):
        pytest.skip("cache not built")
    if not series:
        pytest.skip("cache not built")
    out = []
    for s in series:
        for m in s["maps"]:
            out.append(store.get_game(s["series_id"], m["game_id"]))
            if len(out) >= n:
                return out
    return out


def _without(obj, keys):
    if isinstance(obj, dict):
        return {k: _without(v, keys) for k, v in obj.items() if k not in keys}
    if isinstance(obj, list):
        return [_without(v, keys) for v in obj]
    if isinstance(obj, set):
        return sorted(obj)
    return obj


def test_v2_review_game_matches_v1_on_real_data():
    """Same API response as v1; only the (fixed) clutch detection may differ."""
    for s, g in _real_games(4):
        a = review._review_game(s, g)
        b = rv2._review_game(s, g)
        assert _without(a, {"clutch", "clutches"}) == _without(b, {"clutch", "clutches"})


def test_v2_explanations_match_v1_on_real_data():
    from clutchiq import playerreview
    same = total = 0
    for s, g in _real_games(2):
        rv = rv2._review_game(s, g)
        for raw, r in zip(g["rounds"], rv["rounds"]):
            for i, e in enumerate(r["review"]["events"]):
                if e["type"] != "kill":
                    continue
                a = playerreview.explain_death(raw, i, e, second_person=False, team_names=g["teams"])
                b = pr2.explain_death(raw, i, e, second_person=False, team_names=g["teams"])
                assert set(a) == set(b)
                total += 1
                same += (a["tag"], a["tip"], a["nearest_m"]) == (b["tag"], b["tip"], b["nearest_m"])
    assert total and same / total >= 0.98


# ------------------------------------------------------------------ team compositions
from clutchiq import comps

CORE = {"p1": "omen", "p2": "sova", "p3": "jett", "p4": "killjoy", "p5": "kayo"}


def _comp_game(date, winner, agents=None, extra=None, map_name="lotus", gid="g"):
    """A synthetic (series, game) pair: team A plays `agents` (pid -> agent), team B mirrors with 'b' players."""
    agents = agents or CORE
    players = {pid: {"name": pid.upper(), "team": "A", "agent": ag} for pid, ag in agents.items()}
    players.update({f"b{i}": {"name": f"b{i}", "team": "B", "agent": "astra"} for i in range(5)})
    rounds = [{"n": n, "players": dict(players)} for n in range(1, 6)]
    if extra:                                  # a sub who only played one round
        rounds[-1]["players"] = {**{k: v for k, v in players.items() if k != "p5"},
                                 extra: {"name": extra.upper(), "team": "A", "agent": "neon"}}
    return {"series_id": f"s{date}", "date": date}, {"game_id": gid, "map": map_name, "teams": {"A": "Alpha", "B": "Beta"},
                                                      "winner": winner, "rounds": rounds}


def test_comps_lineup_keeps_the_five_who_played_most_rounds():
    _, g = _comp_game("2026-01-01", "A", extra="sub")
    lineup = comps.game_lineup(g, "A")
    assert set(lineup) == set(CORE) and lineup["p5"]["agent"] == "kayo"
    assert comps.comp_of(lineup) == ("jett", "kayo", "killjoy", "omen", "sova")   # sorted
    assert comps.comp_of({k: v for k, v in list(lineup.items())[:4]}) is None      # not a full comp
    assert comps.game_lineup(g, "nobody") == {}


def test_comps_summary_counts_games_wins_and_last_date():
    viper = dict(CORE, p4="viper")
    games = [_comp_game("2026-01-01", "A"), _comp_game("2026-02-01", "B"), _comp_game("2026-03-01", "A"),
             _comp_game("2026-03-05", "A", agents=viper)]
    s = comps.summarize(games, "A")
    assert s["games"] == 4
    top, second = s["comps"]
    assert top["agents"] == ["jett", "kayo", "killjoy", "omen", "sova"]
    assert (top["games"], top["won"], top["lost"], top["win_rate"], top["last"]) == (3, 2, 1, 0.667, "2026-03-01")
    assert top["share"] == 0.75 and not top["small_sample"]
    assert second["agents"] == ["jett", "kayo", "omen", "sova", "viper"] and second["small_sample"]


def test_comps_ties_go_to_the_most_recent_comp():
    viper = dict(CORE, p4="viper")
    s = comps.summarize([_comp_game("2026-01-01", "A"), _comp_game("2026-02-01", "B", agents=viper)], "A")
    assert s["comps"][0]["agents"][-1] == "viper"


def test_comps_player_agent_pools():
    games = [_comp_game("2026-01-01", "A"), _comp_game("2026-02-01", "B"),
             _comp_game("2026-03-01", "A", agents=dict(CORE, p4="viper"))]
    s = comps.summarize(games, "A")
    p4 = next(p for p in s["players"] if p["id"] == "p4")
    assert p4["name"] == "P4" and p4["games"] == 3
    assert p4["agents"] == [
        {"agent": "killjoy", "maps": 2, "won": 1, "win_rate": 0.5, "small_sample": True},
        {"agent": "viper", "maps": 1, "won": 1, "win_rate": 1.0, "small_sample": True},
    ]
    assert len(s["players"]) == 5 and all(p["agents"] for p in s["players"])


def test_comps_by_map_and_empty_input():
    games = [_comp_game("2026-01-01", "A"), _comp_game("2026-02-01", "A", map_name="haven"),
             _comp_game("2026-03-01", "B", map_name="haven")]
    by = comps.by_map(games, "A")
    assert [m["map"] for m in by] == ["haven", "lotus"]
    assert by[0]["games"] == 2 and by[0]["comps"][0]["won"] == 1
    assert comps.summarize([], "A") == {"games": 0, "comps": [], "players": []}


def test_comps_expected_picks_the_most_played_comp(monkeypatch):
    theirs = {"team": "B", "name": "Beta", "map": "lotus", "games": 4, "players": [],
              "comps": [{"agents": ["a"], "games": 3, "small_sample": False}, {"agents": ["b"], "games": 1, "small_sample": True}]}
    ours = {"team": "A", "name": "Alpha", "map": "lotus", "games": 2, "players": [],
            "comps": [{"agents": ["c"], "games": 2, "small_sample": True}]}
    monkeypatch.setattr(comps, "team_comps", lambda t, m, limit=40: theirs if t == "B" else ours)
    e = comps.expected_comp("A", "B", "lotus")
    assert e["them"]["comp"]["agents"] == ["a"] and e["them"]["alternatives"][0]["agents"] == ["b"]
    assert e["us"]["comps"] == ours["comps"] and e["map"] == "lotus"
    monkeypatch.setattr(comps, "team_comps", lambda t, m, limit=40: dict(theirs, comps=[], games=0))
    assert comps.expected_comp("A", "B", "lotus")["them"]["comp"] is None


# ------------------------------------------------------------------ assistant tools: sample sizes for "are you sure?"
def test_confidence_levels_follow_the_plan_rule():
    from clutchiq.v2 import tools
    assert [tools.confidence(n) for n in (0, 5, 6, 14, 15, 40)] == ["low", "low", "medium", "medium", "high", "high"]


def test_tool_game_plan_reports_its_sample(monkeypatch):
    from clutchiq.v2 import nlu, tools
    cat = nlu.Catalog({"1": {"id": "1", "name": "Alpha", "games": 9}, "2": {"id": "2", "name": "Beta", "games": 3}}, {})
    plan = {"us": {"id": "1", "name": "Alpha", "games": 9}, "them": {"id": "2", "name": "Beta", "games": 3}, "map": "lotus",
            "phases": [{"phase": "Pistol round", "side": "defense", "call": "c", "why": "w", "confidence": "low"}],
            "attack_plan": [], "defense_plan": [], "works": [], "fails": []}
    monkeypatch.setattr(tools, "catalog", lambda: cat)
    monkeypatch.setattr(tools.strategy, "game_plan", lambda a, b, m: plan)
    out = tools.tool_game_plan("Alpha", "Beta", "lotus")
    assert out["sample"] == {"map": "lotus", "us_maps": 9, "them_maps": 3, "confidence": "low"}
    assert out["phases"][0]["why"] == "w" and out["phases"][0]["confidence"] == "low"


def test_number_guard_rejects_numbers_not_in_the_data():
    from clutchiq.v2 import guard
    facts = '{"won": 5, "played": 12, "win_rate": 0.41666}'
    assert guard.unverified("They won 5 of 12 maps (42%).", facts) == []
    assert guard.unverified("They won 5 of 12 maps (58%) and 9 pistols.", facts) == ["58%", "9"]


def test_plan_and_scouting_sentences_have_romanian_templates_with_the_same_numbers():
    import string
    from clutchiq import scouting, strategy
    from clutchiq.v2 import guard, texts
    fields = lambda s: sorted({f for _, f, _, _ in string.Formatter().parse(s) if f})
    for en_all, ro_all in ((strategy.PHASE_TEXT, texts.T["ro"]["phase_text"]), (scouting.NOTES, texts.T["ro"]["note_text"])):
        assert set(en_all) == set(ro_all)
        for key, en in en_all.items():
            ro = ro_all[key]
            assert fields(en) == fields(ro), key
            args = {f: f"{i + 11}%" for i, f in enumerate(fields(en))}
            assert sorted(guard.numbers(en.format(**args))) == sorted(guard.numbers(ro.format(**args))), key


def test_game_plan_phases_keep_their_template_keys():
    games = _real_games(1)
    from clutchiq import strategy
    plan = strategy.game_plan("79", "97", "lotus")
    if plan.get("error"):
        pytest.skip("no Cloud9 / NRG data on Lotus")
    for p in plan["phases"]:
        call, why = p["keys"]
        assert strategy.PHASE_TEXT[call].format(**p["args"]) == p["call"]
        assert strategy.PHASE_TEXT[why].format(**p["args"]) == p["why"]
    assert games


def test_comps_on_real_data():
    games = _real_games(1)
    s, g = games[0]
    team = next(iter(g["teams"]))
    rep = comps.team_comps(team, g["map"])
    assert rep["games"] >= 1 and rep["comps"]
    assert all(len(c["agents"]) == 5 and c["agents"] == sorted(c["agents"]) for c in rep["comps"])
    assert sum(c["games"] for c in rep["comps"]) <= rep["games"]
    assert comps.team_comps(team, None)["by_map"]


def test_scouting_player_threshold_scales_with_small_samples():
    from clutchiq.scouting import min_player_rounds
    # one short map (about 18 rounds): players who played it are listed, a 3-round sub is not
    one_map = {"a": {"rounds": 18}, "b": {"rounds": 17}, "sub": {"rounds": 3}}
    assert min_player_rounds(one_map) == 9
    assert [p for p, st in one_map.items() if st["rounds"] >= min_player_rounds(one_map)] == ["a", "b"]
    # many maps: the threshold stays capped at 20 rounds
    assert min_player_rounds({"a": {"rounds": 240}, "b": {"rounds": 25}, "c": {"rounds": 12}}) == 20
    assert min_player_rounds({}) == 1
