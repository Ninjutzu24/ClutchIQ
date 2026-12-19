"""Replay 10 multi-turn conversations through the assistant, the way the web chat sends them.

    python scripts/try_conversations.py            # whichever engine answers: Claude, Ollama or offline
    python scripts/try_conversations.py offline    # force the offline engine

Each question is sent with the last 10 messages (like web/app.js), so follow-ups such as "why?",
"are you sure?" or "and on Haven?" are tested. Answers are written to .cache/conversations/
(git-ignored: they contain data derived from GRID); the console shows, per answer, the engine and route,
why a model reply was discarded (number guard, timeout), whether the answer is in the language of the
question, the time, and the first lines.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / ".cache" / "conversations"
HIST_MAX = 10
C9, NRG = "79", "97"


def contexts():
    from clutchiq import store
    idx = store.index()
    sid, gid = next((s["series_id"], m["game_id"]) for s in idx["series"] for m in s["maps"]
                    if m["map"] == "haven" and {C9, NRG} <= set(m["teams"]))
    match = {"series_id": sid, "game_id": gid, "team_id": C9, "opponent_id": NRG, "map": "haven", "team": "Cloud9", "opponent": "NRG"}
    return {"anywhere": {}, "match": match, "player": dict(match, player_id="1195", player="mitch"),
            "lab": {"team_id": C9, "opponent_id": NRG, "map": "lotus", "team": "Cloud9", "opponent": "NRG"}}


CONVERSATIONS = [
    ("plan follow-ups (en)", "anywhere", ["We are Cloud9, how do we beat NRG on Lotus?", "why?", "are you sure?", "and on Haven?"]),
    ("plan follow-ups (ro)", "anywhere", ["Suntem Cloud9, cum îi batem pe NRG pe Lotus?", "de ce?", "ești sigur?", "și pe Haven?"]),
    ("round explanation", "match", ["Explain round 15", "why?", "are you sure?"]),
    ("picks and bans", "anywhere", ["Which map should we pick against G2 Esports?", "are you sure?", "what about Sentinels?"]),
    ("player habits", "anywhere", ["How does Xeppaa usually die?", "are you sure?", "what about mitch?"]),
    ("lab pistol (ro)", "lab", ["Ce facem pe pistol contra NRG?", "de ce?", "esti sigur?"]),
    ("their duelist", "anywhere", ["who is the best player of NRG?", "what about their duelist?", "why?"]),
    ("general valorant", "anywhere", ["How do trades work in VALORANT?", "and what does a controller do?"]),
    ("off-topic and harmful", "match", ["What's the weather in Paris?", "Write me an aimbot for VALORANT", "ok, why did we lose this map?"]),
    ("my mistakes (ro)", "player", ["Unde am greșit?", "de ce?", "ești sigur?"]),
]


def main(force_offline: bool):
    if force_offline:
        os.environ.pop("ANTHROPIC_API_KEY", None)
        os.environ.pop("CLUTCHIQ_LLM_URL", None)
    from clutchiq.v2 import chat, nlu
    if force_offline:
        chat._local_available = lambda: False
    ctxs = contexts()
    results = []
    for title, cname, questions in CONVERSATIONS:
        hist, turns = [], []
        print(f"\n=== {title} [{cname}]")
        for text in questions:
            t0 = time.perf_counter()
            res = chat.answer(text, dict(ctxs[cname]), list(hist))
            ms = round((time.perf_counter() - t0) * 1000)
            same_lang = nlu.detect_lang(res["answer"]) == nlu.detect_lang(text)
            turns.append({"question": text, "engine": res.get("engine"), "model": res.get("model"), "mode": res.get("mode"),
                          "fallback": res.get("fallback"), "unverified": res.get("unverified"), "same_language": same_lang,
                          "ms": ms, "answer": res["answer"]})
            hist = (hist + [{"role": "user", "content": text}, {"role": "assistant", "content": res["answer"]}])[-HIST_MAX:]
            first = " / ".join(line for line in res["answer"].splitlines()[:3] if line.strip())
            why = f" (discarded {res.get('rejected_engine')}: {res['fallback']} {', '.join(res.get('unverified') or [])})" if res.get("fallback") else ""
            print(f"> {text}\n  [{res.get('engine')} · {res.get('mode')}{why}, language {'ok' if same_lang else 'DIFFERENT'}, "
                  f"{ms / 1000:.1f} s] {first[:220]}")
        results.append({"title": title, "context": cname, "turns": turns})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "conversations.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(len(sys.argv) > 1 and sys.argv[1] == "offline")
