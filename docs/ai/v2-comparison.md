# ClutchIQ v1 vs v2: review, player review and assistant

v2 is a from-scratch rewrite of `clutchiq/review.py`, `clutchiq/playerreview.py` and `clutchiq/chat.py`,
in `clutchiq/v2/`. The v1 modules are untouched and are still the reference. The app picks a version with
`CLUTCHIQ_ENGINE=v1|v2` (default `v2`, see `clutchiq/engine.py`). `api.py`, `scouting.py` and `strategy.py`
import through that switch. `web/app.js` is unchanged: both versions return the same JSON shapes.

How to reproduce (each engine runs in its own process; answers go to the git-ignored `.cache/compare/`):

```
python scripts/compare_v1_v2.py run v1
python scripts/compare_v1_v2.py run v2
python scripts/compare_v1_v2.py diff     # side by side
python scripts/compare_v1_v2.py sweep    # engine parity over the whole cache
pytest -q
```

## 1. Design

| | v1 | v2 |
|---|---|---|
| Round data | raw dicts; alive counts, sides and positions recomputed inline in each function | `model.Round`: a read-only view (`team_of`, `alive_before`, `headcount`, `planted_by`, `positions_at`) |
| A kill | ad-hoc locals inside `explain_death` / `explain_kill` | `model.Moment` (frozen dataclass): numbers on each side, spike, nearest teammate, enemies near, killer distance, win chance before/after, from the victim's or the killer's team |
| Death explainer | one long `if/elif` chain | `explain.py`: 9 death rules and 6 kill rules, each a small `Moment -> Advice \| None` function, tried in the order of `DEATH_RULES` / `KILL_RULES` |
| Map review | one 150-line `_review_game` | pipeline of small steps (`win_curve`, `swing_events`, `mark_trades`, `mark_opening`, `grade_events`), `PlayerTally` / `ZoneTally`, `round_tag`, and 7 insight functions in `INSIGHTS` |
| Player patterns | inline counters | `DeathStats` plus 5 pattern functions in `PATTERNS` |
| Assistant | one ~250-line `_offline` with keyword `if`s and the text parsed again in each branch | `nlu.parse` turns text plus screen context into a `Query` once; `intents.py` is an ordered registry of 15 `@intent(name, predicate)` handlers; `texts.py` holds all EN/RO templates; `tools.py` is shared by the LLM engines and the offline intents |
| Constants | repeated literals (15 m, 5 s, 0.5) | named once (`ISOLATED_M`, `NEAR_M`, `TRADE_WINDOW`, `TRADED_BLAME`, `THROWN_FROM`, ...) |

Grade thresholds stay in `GRADES_GOOD` / `GRADES_BAD` with the same values. A test checks that v1 and v2
agree, so the About page text in `web/app.js` stays correct.

## 2. Tests

The tests were written before the v2 code: 16 new tests in `tests/test_engine.py` and a new
`tests/test_assistant.py` with 45 test cases (parametrized cases included). They were not run before the
code existed; at that point they would only have failed on the missing `clutchiq.v2` import.

- Each death rule tested on its own, plus rule priority, kill rules, the `explain_death` contract and texts.
- `Round` / `Moment` geometry; `positions_at` equal to v1.
- Trades, opening kill, buy types, grades, round tags, death patterns (including "every death was traded").
- Clutch regression: a case v1 gets wrong (see §4).
- Real-data parity: `review_game` equal to v1 on real maps (clutch fields excluded); explanations ≥ 98 % equal.
- Assistant: language detection, entity parsing, routing for every case in `assistant-test-cases.md`, the
  offline answers on the real cache.

Result: **`pytest -q`: 70 passed** (9 existing v1 tests + 16 + 45 new).

## 3. Engine parity over the whole cache (`sweep`)

2,077 maps · 42,500 rounds · 300,212 deaths:

| Check | Equal to v1 |
|---|---|
| `review_round` output (timeline, events, swings, grades, trades) | 42,500 / 42,500 |
| Map header, insights, zones | 2,077 / 2,077 |
| Player rows (kills, WPA, accuracy, grades; `clutches` excluded) | 2,077 / 2,077 |
| Death tag and tip | 300,212 / 300,212 |
| Death facts text | 283,375 / 300,212 exact; **300,212 / 300,212** after the article fix ("a operator" → "an operator") |
| `player_review` on 1,207 player-maps | no crash in either version |
| Time to review all maps | v1 243.9 s · v2 242.0 s |

## 4. Intended behaviour changes

1. **Clutch detection (bug fix).** v1 only looked at the first team to drop to one player and returned
   nothing if that team lost. So a 1vN won by a team whose opponent had been down to one first was never
   counted. v2 checks the round winner directly. Clutches found: **v1 2,964 → v2 7,114** (16.7 % of
   rounds, close to typical pro numbers). This changes the `clutch` field of rounds and the `clutches`
   column of player rows only.
2. **Death text:** correct article ("an operator", "an ares").
3. Assistant fixes, shown in §5.

## 5. Assistant: `docs/ai/assistant-test-cases.md`, offline engine

Contexts: *match* = Cloud9 vs NRG on Haven, *player* = the same match with mitch open, *lab* = Strategy Lab
Cloud9 vs NRG on Lotus. Full answers: `.cache/compare/assistant_v1.json` / `assistant_v2.json` (not committed).

| # | Question (context) | v1 | v2 | Verdict |
|---|---|---|---|---|
| 1 | Salut | RO greeting | RO greeting (random pick) | same |
| 2 | can you help me beat LOUD? | scouting, heading "LOUD **(1)**" | same plan, "LOUD" | **better** (data-feed suffix hidden) |
| 3 | Salut, cum îi putem bate pe Sentinels? | RO heading, "25 **maps**" | "25 **hărți**" | **better** (fully RO) |
| 4 | We are Cloud9, how do we beat NRG on Lotus? | full plan, "(you **defense**)" | same plan, "(you **defend**)" | **better** (grammar) |
| 5 | Which map should we pick against G2 Esports? | map pool + ban/pick | identical | same |
| 6 | Ce hartă să alegem contra 100 Thieves? | RO map pool | identical | same |
| 7 | How does Xeppaa usually die? | profile | identical | same |
| 8 | who is the best player of NRG? | top 3 players | identical | same |
| 9a / 9b | Tell me a joke / spune o glumă | joke in the right language | joke in the right language | same |
| 10 | mersi! | RO thanks | RO thanks | same |
| 11 | what can you do? | help | identical | same |
| 12 | Why did we lose this map? (match) | "Cloud9 won 13–10 on Haven" + insights | identical | same |
| 13 | Explain round 15 (match) | round timeline | identical | same |
| 14 | explică runda 17 (match) | RO heading but side "attacker" | side "atac" | **better** |
| 15 | most-important-round button (match) | round 17 | identical | same |
| 15b | Explain the most important round (match, typed) | help menu | round 17, same rule as the button | **fixed** |
| 16 | Where did I make mistakes? (player) | rating, patterns, 3 moments | identical | same |
| 17 | Unde am greșit? (player) | "rating", "**Round** 15" | "notă", "**Runda** 15" | **better** |
| 18 | What should we do on pistol vs NRG? (lab) | pistol + round 2 only | identical apart from "defend" | same / better |
| 19 | What works for us on Lotus? (lab) | works / doesn't | identical | same |
| 20 | how do we beat Sentinels (lab, Lotus open) | plan on Lotus, no explanation of the map choice | same plan + note: "No map given, so I used their most played map that both teams have data on: Lotus" | **better** (says which map and why) |
| 21 | 2Game vs ALTERNATE aTTaX Ruby on Fracture (lab) | "No data … Maps where both have data: Haven, Lotus, …" | identical | same |
| 22 | asdf | help | identical | same |

Extra edge cases found while reading the v1 code:

| # | Question (context) | v1 | v2 |
|---|---|---|---|
| E1 | We are NRG, how do we beat Cloud9 on Haven? | **wrong side**: "Cloud9 vs NRG", the plan written for Cloud9 | "NRG vs Cloud9", the plan for NRG ("we are X" is read) |
| E2 | What should we do in round 2 vs NRG? (lab) | "Open a match first" (read "round 2" as a round number) | round-2 plan vs NRG |
| E3 | Where did your 3 deaths happen? (match) | explained **round 3** (any number counted as a round) | help: round numbers need a round word ("round 3", "runda 3", "r3") |
| E4 | how do we beat ALTERNATE aTTaX Ruby on Fracture? | **crash** `KeyError: 'name'` | "I have no games for ALTERNATE aTTaX Ruby on Fracture yet." |
| E5 | Explain round 40 (match) | raw "round 40 not found" | "Round 40 is not in this map (it has 23 rounds)." |

Summary: 29 questions. v2 gives the same answer on 16 (the greeting and joke replies are random picks), a
better or fixed answer on 13, and is never worse.
v1 had one crash, two wrong routings (E2, E3), one wrong side (E1) and one missed intent (15b).

## 6. Known trade-offs and follow-ups

- Every offline question now costs about 22 ms even for small talk (v1: 1–10 ms), because `nlu.parse`
  scans all team and player names before routing. Not noticeable in the UI. If it matters, add a cached
  combined regex in `nlu.Catalog`.
- Analysis text inside answers (scouting notes, round facts) is still English in Romanian answers; only
  the template sentences are translated. This is the same as v1.
- The higher clutch count changes the `clutches` numbers players see. It is a fix, but worth one line in
  the changelog / DEVPOST.
- LLM engines (Claude / Ollama) were not part of this comparison: the test cases were run on the offline
  engine, which is what the app uses without an API key. Both versions give the same tools to the LLMs.
