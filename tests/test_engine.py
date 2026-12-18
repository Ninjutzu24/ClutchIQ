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
