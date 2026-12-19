# ClutchIQ — AI match analyst for pro VALORANT teams

[![tests](https://github.com/Ninjutzu24/ClutchIQ/actions/workflows/tests.yml/badge.svg)](https://github.com/Ninjutzu24/ClutchIQ/actions/workflows/tests.yml)

**Category 1 (VAL/GC): VALORANT Tactical Scouting** · Cloud9 × JetBrains *Sky's The Limit* Hackathon 2026

ClutchIQ helps pro VALORANT players and coaches turn match data into clear next steps. Players see where rounds were won or lost and why each death happened, with a concrete tip to try next time. Coaches get a round-by-round review and a game plan against any opponent, backed by match data and expected odds. It is built from official GRID match data.

- **Player review ("what did I do wrong?").** Each player gets their costliest moments and best plays. Every moment is rebuilt on the map: where you died, who killed you, how far your nearest teammate was, the numbers (4v3, spike down) and how much the round's win chance dropped. Each comes with one concrete *try next time* tip, and the patterns across the map are summarised ("8 of your 16 deaths happened with no teammate within 15 m").
- **Engine evaluation.** A win-probability model trained on 327k in-round moments from 857 pro series scores every moment of every round. Kills, deaths, plants and defuses are graded by the swing they caused. Rounds thrown from ≥85% and comebacks are flagged.
- **Real map floor plans and round replay.** Map layouts are reconstructed from millions of player positions in the GRID data, with no game art. Rounds replay with a play/scrub bar showing all ten players' last known positions, kills and the spike.
- **Round replay with moment loops.** Play a round at 1×/2×/4× with a HUD (clock, players alive, spike). Click any moment to loop just the 5 seconds before it, slowly, with the distance to the nearest teammate drawn on the map and a plain-language explanation plus a coaching note.
- **Strategy Lab.** What works for your team on a map, measured on your real rounds: round win by plant site, retake win by site, value of the first kill, best first-kill spots, win rate by buy. Pick an opponent and you get a **phase-by-phase game plan** (pistol, round 2, gun rounds on attack and defense, key players), each call with its reason and a confidence level, plus expected odds per site on the map ("Attack A: you convert 76% of A plants and NRG retake A only 30% → ≈74%").
- **Players & careers.** Every player gets a career page: form map by map, best and worst maps, how and where they usually die.
- **Scouting.** An opponent's site preferences, post-plant and retake conversion, first-duel zones, eco habits, Operator threat and entry player, turned into counter-strategy.
- **Ask ClutchIQ (chat).** "Where did I make mistakes?", "Explain round 16", "How do we beat NRG on Lotus?". With an `ANTHROPIC_API_KEY` set, an LLM answers through ClutchIQ's own analysis functions (tool use), so every number comes from the engine. Without a key, an offline intent engine answers the same core questions, in English or Romanian.

![Round replay: all ten players on the map, every kill graded by its win-chance swing](docs/screenshots/round-replay.jpg)

### Screenshots

| | |
|---|---|
| ![Match review](docs/screenshots/match-review.jpg) **Match review:** score, win-chance curve and the story of the map | ![Moment loop](docs/screenshots/moment-loop.jpg) **Moment loop:** replay just those seconds, with an explanation and a coaching note |
| ![Player review](docs/screenshots/player-review.jpg) **Player review:** what to work on and the costliest moments, drawn on the map | ![Strategy Lab](docs/screenshots/strategy-lab.jpg) **Strategy Lab:** a phase-by-phase game plan with reasons and confidence |
| ![Strategy Lab map](docs/screenshots/strategy-lab-map.jpg) **On the map:** expected round win by site, and where the opponent plants | ![Compositions](docs/screenshots/compositions.jpg) **Scouting:** the opponent's comps and each player's agent pool |
| ![Assistant](docs/screenshots/assistant.jpg) **Clutch, the assistant:** follow-ups like "are you sure?" and "what about their duelist?" | |

All screenshots show real pro matches from the GRID data (here Cloud9 vs NRG, VCT Americas Stage 2 2025).

## Quick start for judges

You need Python 3.11+ and Git. The GRID data is licensed, so it is not in this repo: clone it next to ClutchIQ.

```
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git   # ~3 GB, a few minutes
git clone https://github.com/Ninjutzu24/ClutchIQ.git
cd ClutchIQ
```

Then one command builds everything and starts the app:

| | Windows (PowerShell) | macOS / Linux |
|---|---|---|
| Quick build (150 most recent series) | `powershell -ExecutionPolicy Bypass -File .\setup.ps1` | `./setup.sh` |
| Full build (all 857 series) | `powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Full` | `./setup.sh --full` |
| Another port | add `-Port 8010` | `PORT=8010 ./setup.sh` |

Open http://localhost:8000. Timings on a fresh clone: installing requirements about 1-3 minutes, quick build about 1.5-3 minutes, full build about 5-15 minutes. A good first page: **Matches → Cloud9 vs NRG (2025-08-30) → Haven**, then **Round replay → round 14**.

The scripts create `.venv`, install `requirements.txt`, check that the GRID data is where they expect it (or in `STL_DATA_DIR`), build the local cache and start the server. On Windows they use the `py` launcher, because on a fresh machine `python` can open the Microsoft Store instead.

## Run it (step by step)

Requirements: Python 3.11+ and about 3 GB of disk for the data clone.

```bash
# 1. data: clone the official GRID starter NEXT TO this project (never inside it)
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
#    (or only VALORANT: git clone --filter=blob:none --sparse ... && git sparse-checkout set val meta)

# 2. ClutchIQ
git clone https://github.com/Ninjutzu24/ClutchIQ.git
cd ClutchIQ
python -m venv .venv && .venv\Scripts\activate      # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt

# 3. build the local cache, map floor plans and the engine (~5-15 min; --limit 150 for a quick start)
python -m clutchiq.build

# 4. start
python -m clutchiq          # open http://localhost:8000
```

If the data lives elsewhere, set `STL_DATA_DIR=/path/to/stl-hackathon-2026-grid-starter`. Run the tests with `pytest`. GitHub Actions runs them on every push without the GRID data (the tests that need it are skipped).

**Data license:** the GRID data and everything derived from it (`.cache/`) are git-ignored and never committed. Judges use their own copy of the starter repo.

## The assistant (Ask ClutchIQ)

The assistant uses the first engine it finds:

| Engine | How to turn it on | Notes |
|---|---|---|
| Claude (Anthropic API) | set `ANTHROPIC_API_KEY` | best answers, any language, paid API |
| **Local model via [Ollama](https://ollama.com)** | install Ollama, run `ollama pull qwen2.5:7b`, keep Ollama running | free, private, offline, any language; change model with `CLUTCHIQ_LLM_MODEL` |
| Any OpenAI-compatible server | `CLUTCHIQ_LLM_URL`, `CLUTCHIQ_LLM_MODEL`, `CLUTCHIQ_LLM_KEY` | |
| Built-in offline engine | always on | understands the common questions in English and Romanian |

**Facts first, model last.** The offline engine reads every question first. When it can answer (a known question, a follow-up, "who is their duelist?" or a glossary concept), its own text is shown as it is, with no AI model: a 7B model rewording it attached real numbers to the wrong facts. "Their duelist" is answered from the comps data with a small agent-to-role table (`clutchiq/v2/roles.py`, same table as the web app). Ten common concepts (trades, economy and buy types, roles, retakes, post-plant, lurking, entry, utility, Operator, pistol rounds) have short English and Romanian explanations in `clutchiq/v2/glossary.py`, marked "General VALORANT knowledge, not from the match data:" and listed for review in [docs/ai/glossary-review.md](docs/ai/glossary-review.md) (regenerate with `python -m clutchiq.v2.glossary`). Only the rest goes to the model: other general questions get the same label, and anything else goes with **ClutchIQ's analysis functions** (tool calling: match summary, player moments, round explanation, scouting, game plan, map pool, player profile). Game plans and scouting notes are written in the language of the question, with the same numbers.

**Number guard** (`clutchiq/v2/guard.py`). Every number in a model reply must appear in the tool results or the question (rounding and 0.42 ↔ 42% are allowed). Otherwise the reply is discarded, the offline answer is shown, and the rejection is logged (`clutchiq.chat` logger). The guard checks that numbers are real, not that they are attached to the right fact. Ollama gets 60 s for the whole answer (`CLUTCHIQ_LLM_TIMEOUT`); the chat shows "Thinking with Ollama… 12 s" and then falls back to the offline engine.

**Conversation memory.** The chat sends its last 10 messages with every question, so follow-ups work: "why?" / "de ce?" gives the reasons behind the last plan or explanation, "are you sure?" / "ești sigur?" gives the sample size and a confidence level, "and on Haven?" / "și pe Haven?" repeats the last question on another map, team or player, and "what about their duelist?" uses the team of the last question. The offline engine handles these (`clutchiq/v2/followup.py`). Questions it cannot answer get one honest sentence and three suggestions for the page you are on. Under each answer the chat shows who wrote it (ClutchIQ from the match data, the glossary, Claude, Ollama, or the offline engine after a model failed). To replay 10 sample conversations on whichever engine is running: `python scripts/try_conversations.py`.

## How it works

```
GRID feed (.jsonl.zst) ──► parse_val.py ──► per-round timelines (.cache/val/*.json)
                                              │  economy, kills + positions → callouts, plants → site,
                                              │  player tracks, ability casts, position density → mapimg.py floor plans
                                              ▼
                                  winprob.py  HistGradientBoosting, monotonic constraints
                                              │  P(attackers win | alive, spike, time, loadout, map)
                                              ▼
  review.py (WPA, grades, trades, thrown rounds)   playerreview.py (moments explained + tips)
  scouting.py (tendencies → plan)   strategy.py (what works, matchup odds)   chat.py (LLM tools / offline)
                                              ▼
                              api.py (FastAPI)  ──►  web/ (vanilla JS, SVG + canvas)
```

**Engine quality** (held-out 1/8 of series): AUC **0.895**, log-loss **0.399** (constant baseline 0.690), Brier 0.132. Calibration is close to perfect: in states where it predicts 70–80%, attackers win 75.0%. The full table is on the "How it works" page.

**Why WPA and not K/D?** A kill while 1v3 with the spike down and a kill on a full eco are both "1 kill" on a scoreboard. To the engine they are worth very different amounts. Coaches care about the decisions that moved the round, and that is what we grade.

## JetBrains tools

The project is developed in PyCharm / IntelliJ IDEA with the Python plugin, using Junie for agent-driven tasks. `.idea/` and `.junie/` are committed as evidence. See [AI_SHOWCASE.md](AI_SHOWCASE.md) for the full workflow story.

## Attribution

Match data provided by GRID. Map callout coordinates from the community [valorant-api.com](https://valorant-api.com). VALORANT is a trademark of Riot Games, Inc. This project is not endorsed by Riot Games and uses no Riot artwork.

## Team

ClutchIQ was built by **Andrei Roman** ([@Ninjutzu24](https://github.com/Ninjutzu24)) and **Bianca Andreica** ([@bianca-andreica](https://github.com/bianca-andreica)), students at Politehnica University of Timișoara.

## License

MIT, see [LICENSE](LICENSE).
