"""Run the assistant test cases (docs/ai/assistant-test-cases.md) and an engine sweep on v1 or v2.

    python scripts/compare_v1_v2.py run v1      # one process per engine, so every module uses that engine
    python scripts/compare_v1_v2.py run v2
    python scripts/compare_v1_v2.py sweep       # review / explanation / player-review parity over the cache
    python scripts/compare_v1_v2.py diff        # side-by-side summary of the two runs

Answers are written to .cache/compare/ (git-ignored: they contain data derived from GRID).
"""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / ".cache" / "compare"

C9, NRG, TWOGAME, ALT = "79", "97", "54888", "53956"


def contexts():
    from clutchiq import store
    idx = store.index()
    sid, gid = next((s["series_id"], m["game_id"]) for s in idx["series"] for m in s["maps"]
                    if m["map"] == "haven" and {C9, NRG} <= set(m["teams"]))
    match = {"series_id": sid, "game_id": gid, "team_id": C9, "opponent_id": NRG, "map": "haven", "team": "Cloud9", "opponent": "NRG"}
    return {
        "anywhere": {},
        "match": match,
        "player": dict(match, player_id="1195", player="mitch"),
        "lab": {"team_id": C9, "opponent_id": NRG, "map": "lotus", "team": "Cloud9", "opponent": "NRG"},
        "lab_2game": {"team_id": TWOGAME, "opponent_id": ALT, "map": "fracture"},
    }


CASES = [
    ("1", "anywhere", "Salut"),
    ("2", "anywhere", "can you help me beat LOUD?"),
    ("3", "anywhere", "Salut, cum îi putem bate pe Sentinels?"),
    ("4", "anywhere", "We are Cloud9, how do we beat NRG on Lotus?"),
    ("5", "anywhere", "Which map should we pick against G2 Esports?"),
    ("6", "anywhere", "Ce hartă să alegem contra 100 Thieves?"),
    ("7", "anywhere", "How does Xeppaa usually die?"),
    ("8", "anywhere", "who is the best player of NRG?"),
    ("9a", "anywhere", "Tell me a joke"),
    ("9b", "anywhere", "spune o glumă"),
    ("10", "anywhere", "mersi!"),
    ("11", "anywhere", "what can you do?"),
    ("12", "match", "Why did we lose this map?"),
    ("13", "match", "Explain round 15"),
    ("14", "match", "explică runda 17"),
    ("15", "match", "@button"),                      # the web app turns the button into "Explain round N"
    ("15b", "match", "Explain the most important round"),
    ("16", "player", "Where did I make mistakes?"),
    ("17", "player", "Unde am greșit?"),
    ("18", "lab", "What should we do on pistol vs NRG?"),
    ("19", "lab", "What works for us on Lotus?"),
    ("20", "lab", "how do we beat Sentinels"),
    ("21", "lab_2game", "How do we beat ALTERNATE aTTaX Ruby on Fracture?"),
    ("22", "anywhere", "asdf"),
    # extra edge cases found while reading the v1 code
    ("E1", "anywhere", "We are NRG, how do we beat Cloud9 on Haven?"),
    ("E2", "lab", "What should we do in round 2 vs NRG?"),
    ("E3", "match", "Where did your 3 deaths happen?"),
    ("E4", "anywhere", "how do we beat ALTERNATE aTTaX Ruby on Fracture?"),
    ("E5", "match", "Explain round 40"),
]


def button_question(ctx):
    """Same rule as web/app.js: first thrown round, else the round with the biggest swing."""
    from clutchiq import store
    from clutchiq.engine import review
    s, g = store.get_game(ctx["series_id"], ctx["game_id"])
    rv = review.review_game(s, g, ctx["team_id"])
    r = next((r for r in rv["rounds"] if r["tag"] == "thrown"), None) or max(rv["rounds"], key=lambda r: r["best_wp"] - r["worst_wp"])
    return f"Explain round {r['n']}"


def run(engine: str):
    os.environ["CLUTCHIQ_ENGINE"] = engine
    from clutchiq import engine as eng, strategy
    assert eng.VERSION == engine
    offline = eng.chat._offline if engine == "v1" else eng.chat.offline_answer
    ctxs = contexts()
    results = []
    for cid, cname, text in CASES:
        ctx = ctxs[cname]
        q = button_question(ctx) if text == "@button" else text
        t0 = time.perf_counter()
        try:
            out, err = offline(q, dict(ctx)), None
        except Exception as exc:
            out, err = None, f"{type(exc).__name__}: {exc}"
            traceback.print_exc(limit=2)
        results.append({"id": cid, "context": cname, "question": q, "answer": out, "error": err,
                        "ms": round((time.perf_counter() - t0) * 1000)})
    plan = strategy.game_plan(TWOGAME, ALT, "fracture")         # case 21 in the Strategy Lab UI
    results.append({"id": "21-ui", "context": "lab_2game", "question": "GET /api/plan 2Game vs ALTERNATE aTTaX Ruby, fracture",
                    "answer": json.dumps({"error": plan.get("error"), "common_maps": [m["map"] for m in plan.get("common_maps", [])][:6]}),
                    "error": None, "ms": 0})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"assistant_{engine}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in results:
        print(f"{r['id']:>5} {r['ms']:>6} ms  {'ERROR ' + r['error'] if r['error'] else (r['answer'] or '').splitlines()[0][:90]}")


def sweep(player_games: int = 120):
    from collections import Counter
    from clutchiq import playerreview as p1, review as r1, store, winprob
    from clutchiq.v2 import playerreview as p2, review as r2
    winprob.load()
    games = [(s["series_id"], m["game_id"]) for s in store.index()["series"] for m in s["maps"]]
    stats = Counter()
    t1 = t2 = 0.0
    for sid, gid in games:
        s, g = store.get_game(sid, gid)
        a0 = time.perf_counter(); a = r1._review_game(s, g); a1 = time.perf_counter()
        b = r2._review_game(s, g); b1 = time.perf_counter()
        t1 += a1 - a0; t2 += b1 - a1
        stats["games"] += 1
        for ra, rb in zip(a["rounds"], b["rounds"]):
            stats["rounds"] += 1
            stats["clutch_same"] += ra["clutch"] == rb["clutch"]
            stats["clutch_v1"] += ra["clutch"] is not None
            stats["clutch_v2"] += rb["clutch"] is not None
            stats["review_same"] += ra["review"] == rb["review"]
        strip = lambda rv: {k: v for k, v in rv.items() if k not in ("rounds", "players")}
        stats["insights_same"] += a["insights"] == b["insights"]
        stats["header_same"] += strip(a) == strip(b)
        pa = {p["id"]: {k: v for k, v in p.items() if k != "clutches"} for p in a["players"]}
        pb = {p["id"]: {k: v for k, v in p.items() if k != "clutches"} for p in b["players"]}
        stats["players_same"] += pa == pb
        for raw, rr in zip(g["rounds"], b["rounds"]):
            for i, e in enumerate(rr["review"]["events"]):
                if e["type"] != "kill":
                    continue
                x1 = p1.explain_death(raw, i, e, second_person=False, team_names=g["teams"])
                x2 = p2.explain_death(raw, i, e, second_person=False, team_names=g["teams"])
                stats["deaths"] += 1
                stats["tag_same"] += x1["tag"] == x2["tag"]
                stats["facts_same"] += x1["facts"] == x2["facts"]
                stats["facts_same_but_article"] += x1["facts"].replace(" a o", " an o").replace(" a a", " an a") == x2["facts"]
                if x1["tag"] != x2["tag"]:
                    stats[f"tag {x1['tag']}->{x2['tag']}"] += 1
    for sid, gid in games[:player_games]:
        s, g = store.get_game(sid, gid)
        pids = {pid for r in g["rounds"] for pid in r["players"]}
        for pid in sorted(pids):
            stats["player_reviews"] += 1
            for name, mod in (("v1", p1), ("v2", p2)):
                try:
                    mod.player_review(sid, gid, pid)
                except Exception as exc:
                    stats[f"player_review_crash_{name} {type(exc).__name__}"] += 1
    stats["review_ms_v1"] = round(t1 * 1000)
    stats["review_ms_v2"] = round(t2 * 1000)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sweep.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    for k, v in sorted(stats.items()):
        print(f"{k:45} {v}")


def diff():
    a = {r["id"]: r for r in json.loads((OUT / "assistant_v1.json").read_text(encoding="utf-8"))}
    b = {r["id"]: r for r in json.loads((OUT / "assistant_v2.json").read_text(encoding="utf-8"))}
    for cid in a:
        x, y = a[cid], b[cid]
        same = x["answer"] == y["answer"]
        print(f"=== {cid} [{x['context']}] {x['question']}  ({'same' if same else 'different'}; {x['ms']} ms vs {y['ms']} ms)")
        if not same:
            for label, r in (("v1", x), ("v2", y)):
                body = r["error"] and ("ERROR " + r["error"]) or (r["answer"] or "")
                print(f"--- {label}:\n" + "\n".join(body.splitlines()[:8]))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "diff"
    if cmd == "run":
        run(sys.argv[2])
    elif cmd == "sweep":
        sweep()
    else:
        diff()
