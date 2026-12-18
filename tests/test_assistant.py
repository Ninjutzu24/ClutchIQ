"""Tests for the v2 assistant: language detection, entity parsing and intent routing run on a
synthetic catalog (no GRID data needed); the last tests replay docs/ai/assistant-test-cases.md
on the real cache and are skipped when it is not built."""
import pytest

from clutchiq.v2 import intents, nlu, texts

TEAMS = {
    "79": {"id": "79", "name": "Cloud9", "games": 45},
    "3429": {"id": "3429", "name": "Cloud9 GC", "games": 21},
    "97": {"id": "97", "name": "NRG", "games": 49},
    "3412": {"id": "3412", "name": "LOUD (1)", "games": 36},
    "337": {"id": "337", "name": "100 Thieves", "games": 45},
    "55259": {"id": "55259", "name": "100 Thieves GC", "games": 55},
    "1079": {"id": "1079", "name": "Sentinels", "games": 73},
    "96": {"id": "96", "name": "G2 Esports", "games": 72},
    "500": {"id": "500", "name": "Fusion", "games": 10},
}
PLAYERS = {
    "1195": {"id": "1195", "name": "mitch", "team": "79", "team_name": "Cloud9", "games": [["s", "g", "haven", "d"]] * 45},
    "1193": {"id": "1193", "name": "Xeppaa", "team": "79", "team_name": "Cloud9", "games": [["s", "g", "haven", "d"]] * 45},
    "900": {"id": "900", "name": "star", "team": "97", "team_name": "NRG", "games": [["s", "g", "haven", "d"]] * 5},
}
CAT = nlu.Catalog(TEAMS, PLAYERS)

MATCH = {"series_id": "s1", "game_id": "g1", "team_id": "79", "opponent_id": "97", "map": "haven", "team": "Cloud9", "opponent": "NRG"}
PLAYER = dict(MATCH, player_id="1195", player="mitch")
LAB = {"team_id": "79", "opponent_id": "97", "map": "lotus", "team": "Cloud9", "opponent": "NRG"}


def q(text, ctx=None):
    return nlu.parse(text, ctx or {}, CAT)


@pytest.mark.parametrize("text,lang", [
    ("Salut", "ro"), ("mersi!", "ro"), ("Unde am greșit?", "ro"), ("explică runda 17", "ro"),
    ("spune o gluma", "ro"), ("Ce hartă să alegem contra 100 Thieves?", "ro"),
    ("can you help me beat LOUD?", "en"), ("Tell me a joke", "en"), ("what can you do?", "en"),
    ("Why did we lose this map?", "en"), ("asdf", "en"),
])
def test_language(text, lang):
    assert nlu.detect_lang(text) == lang


def test_teams_are_ordered_by_position_and_we_are_sets_us():
    x = q("We are NRG, how do we beat Cloud9?")
    assert x.teams == ["97", "79"] and x.us == "97" and x.them == "79"
    x = q("We are Cloud9, how do we beat NRG on Lotus?")
    assert x.us == "79" and x.them == "97" and x.map == "lotus"


def test_team_names_suffixes_and_longest_match():
    assert q("can you help me beat LOUD?").teams == ["3412"]
    assert q("Ce hartă să alegem contra 100 Thieves?").teams == ["337"]
    assert q("scout Cloud9 GC").teams == ["3429"]
    assert CAT.team_id("loud") == "3412" and CAT.team_id("97") == "97" and CAT.team_id("nobody") is None


def test_common_word_names_need_a_capital():
    assert q("who is the star of NRG?").player is None
    assert q("how do we beat Fusion?").teams == ["500"]
    assert q("the fusion of utility and aim").teams == []


def test_round_numbers_need_a_round_word():
    assert q("Explain round 15").round_n == 15
    assert q("explică runda 17").round_n == 17
    assert q("what happened in r16?").round_n == 16
    assert q("where did your 3 deaths happen?").round_n is None
    assert q("Ce hartă să alegem contra 100 Thieves?").round_n is None
    assert q("how do we beat Cloud9").round_n is None


def test_maps_need_whole_words():
    assert q("how do we beat NRG on Lotus?").map == "lotus"
    assert q("binding agreements").map is None


def test_context_map_only_applies_to_the_context_matchup():
    assert q("What should we do on pistol vs NRG?", LAB).map == "lotus"
    x = q("how do we beat Sentinels", LAB)
    assert x.them == "1079" and x.map is None
    assert q("What works for us on Lotus?", LAB).us == "79"


@pytest.mark.parametrize("text,ctx,intent", [
    ("Salut", {}, "greeting"),
    ("can you help me beat LOUD?", {}, "scout"),
    ("Salut, cum îi putem bate pe Sentinels?", {}, "scout"),
    ("We are Cloud9, how do we beat NRG on Lotus?", {}, "game_plan"),
    ("Which map should we pick against G2 Esports?", {}, "map_pick"),
    ("Ce hartă să alegem contra 100 Thieves?", {}, "map_pick"),
    ("How does Xeppaa usually die?", {}, "player_profile"),
    ("who is the best player of NRG?", {}, "best_players"),
    ("Tell me a joke", {}, "joke"),
    ("spune o glumă", {}, "joke"),
    ("mersi!", {}, "thanks"),
    ("what can you do?", {}, "capabilities"),
    ("Why did we lose this map?", MATCH, "match_summary"),
    ("Explain round 15", MATCH, "explain_round"),
    ("explică runda 17", MATCH, "explain_round"),
    ("Explain the most important round", MATCH, "explain_round"),
    ("Where did I make mistakes?", PLAYER, "my_mistakes"),
    ("Unde am greșit?", PLAYER, "my_mistakes"),
    ("What should we do on pistol vs NRG?", LAB, "game_plan"),
    ("What works for us on Lotus?", LAB, "what_works"),
    ("how do we beat Sentinels", LAB, "game_plan"),
    ("What should we do in round 2 vs NRG?", LAB, "game_plan"),
    ("Tell me about NRG", {}, "team_overview"),
    ("asdf", {}, "help"),
])
def test_intent_routing(text, ctx, intent):
    assert intents.classify(q(text, ctx)) == intent


def test_registry_has_one_handler_per_intent():
    names = [i.name for i in intents.INTENTS]
    assert len(names) == len(set(names)) and names[-1] == "help"


def test_small_talk_answers_in_the_language_of_the_question():
    assert intents.respond(q("Salut")).text in texts.T["ro"]["hello"]
    assert intents.respond(q("mersi!")).text in texts.T["ro"]["thanks"]
    assert intents.respond(q("Tell me a joke")).text in texts.T["en"]["joke"]
    assert intents.respond(q("spune o glumă")).text in texts.T["ro"]["joke"]
    assert intents.respond(q("asdf")).text.startswith(texts.T["en"]["help"])
    assert intents.respond(q("what can you do?")).text.startswith(texts.T["en"]["help"])


def test_round_questions_without_a_match_ask_to_open_one():
    r = intents.respond(q("Explain round 4"))
    assert r.intent == "explain_round" and r.text == texts.T["en"]["nomatch"]


# ------------------------------------------------------------------ real data (skipped without cache)
def _real():
    from clutchiq import store, winprob
    try:
        winprob.load()
        idx = store.index()
    except (SystemExit, FileNotFoundError):
        pytest.skip("cache not built")
    if "79" not in idx["teams"] or "97" not in idx["teams"]:
        pytest.skip("Cloud9 / NRG not in this cache")
    game = next(((s["series_id"], m["game_id"]) for s in idx["series"] for m in s["maps"]
                 if m["map"] == "haven" and {"79", "97"} <= set(m["teams"])), None)
    if game is None:
        pytest.skip("no Cloud9 vs NRG on Haven in this cache")
    return game


def test_assistant_test_cases_on_real_data():
    from clutchiq.v2 import chat
    sid, gid = _real()
    match = {"series_id": sid, "game_id": gid, "team_id": "79", "opponent_id": "97", "map": "haven", "team": "Cloud9", "opponent": "NRG"}
    player = dict(match, player_id="1195", player="mitch")
    cases = [
        ("can you help me beat LOUD?", {}, ["How to beat LOUD", "Which team are you?"]),
        ("Salut, cum îi putem bate pe Sentinels?", {}, ["Cum îi bați pe Sentinels"]),
        ("We are Cloud9, how do we beat NRG on Lotus?", {}, ["Cloud9 vs NRG on Lotus", "Pistol round", "why:"]),
        ("Which map should we pick against G2 Esports?", {}, ["Ban **", "Pick **"]),
        ("Ce hartă să alegem contra 100 Thieves?", {}, ["Banează **"]),
        ("How does Xeppaa usually die?", {}, ["Xeppaa", "Best maps"]),
        ("who is the best player of NRG?", {}, ["NRG", "Operator kills"]),
        ("Why did we lose this map?", match, ["Cloud9 won 13–10 on Haven"]),
        ("Explain round 15", match, ["Round 15"]),
        ("explică runda 17", match, ["Runda 17"]),
        ("Explain the most important round", match, ["Round "]),
        ("Where did I make mistakes?", player, ["mitch", "→ "]),
        ("Unde am greșit?", player, ["mitch", "→ "]),
        ("What should we do on pistol vs NRG?", LAB, ["Pistol round"]),
        ("What works for us on Lotus?", LAB, ["What works", "What doesn't"]),
        ("how do we beat Sentinels", LAB, ["most played map"]),
    ]
    for text, ctx, needles in cases:
        out = chat.offline_answer(text, ctx)
        for n in needles:
            assert n in out, (text, n, out[:300])
    plan = chat.offline_answer("What should we do on pistol vs NRG?", LAB)
    assert "Gun rounds" not in plan
