# Devpost submission texts (copy-paste)

**Category:** Category 1 (VAL/GC): VALORANT Tactical Scouting, Utility Placement & Operator Profiler

**Elevator pitch (≤200 chars):**
ClutchIQ shows pro VALORANT players and coaches where rounds were won or lost, why each death happened, and the game plan to beat any opponent.

---

## Inspiration
Pro VALORANT players and coaches need more than K/D, ACS and hours of VOD to understand a match. We built ClutchIQ to show which rounds were won or lost, explain why each death happened, and turn opponent tendencies into a game plan.

## What it does
ClutchIQ replays every round of a professional match from official GRID data through a win-probability engine, then explains it to the people who play.
- **Player review.** Each player gets their 5 costliest moments and 3 best plays. Each moment is drawn on the map (you, the killer, your nearest teammate) and explained in one sentence ("It was 2v2 with the spike planted. s0m killed you from 14 m. No teammate was near you. Win chance 61% → 19%."), followed by one *try next time* tip. Repeated patterns are summarised at the top.
- **Engine evaluation.** A win-probability model shows the team's win chance through the whole map, round by round. Thrown rounds and comebacks are flagged.
- **Round replay.** A map floor plan reconstructed from millions of real player positions (no game art), with play/scrub, all ten players, kills and the spike.
- **Strategy Lab.** What works and what doesn't for your team on a map, counted on your real rounds. Against a chosen opponent it builds a game plan with expected round-win odds per site.
- **Scouting.** Opponent tendencies (sites, retakes, first duels, eco habits, Operator threat, entry player) become counter-strategy.
- **Ask ClutchIQ.** A chat assistant. With an LLM key it answers through the engine's own functions (tool use); without one, an offline engine answers the core questions in English or Romanian.

## How we built it
- **Parser.** Streams GRID `.jsonl.zst` feeds and rebuilds each round: buy-phase economy, every kill with both positions, plants, defuses and the round winner. It handles rolled-back maps and multi-session feeds. World coordinates are mapped to human callouts ("B Main", "A Site") with community map metadata.
- **Engine.** A gradient-boosted classifier with monotonic constraints, trained on 327k in-round states from 857 pro series: players alive, spike state, time left, loadout value and map attack bias. On held-out series it scores AUC 0.895 and log-loss 0.399 (baseline 0.690), and it is well calibrated.
- **Analysis.** WPA (win probability added) per event, trade detection, clutch detection, thrown-round tagging and zone cost aggregation. Tendencies feed a rules engine that writes counter-strategy.
- **App.** A FastAPI backend and a dependency-free JS front-end (SVG graphs, canvas maps).
- **JetBrains.** Developed in PyCharm / IntelliJ IDEA with Junie for agent tasks (tests, refactors, UI iterations). TODO: add what you did. `.idea/` and `.junie/` are committed.

## Challenges
- Partial `seriesState` snapshots and rolled-back maps: we rebuild each round only from full states at freeze-time end plus explicit events.
- Positions are raw world units. We turned them into callouts so coaches read "C Site", not (−2378, −9010).
- Making grades fair: a raw probability swing over-punishes the last player alive, so traded deaths are discounted and the thresholds were tuned until about 1 in 10 plays gets a strong grade.

## Accomplishments
A model that is *calibrated*, not only accurate (when it says 75%, attackers win 75%), and a review that names round numbers, players and zones instead of generic advice.

## What we learned
TODO (team).

## What's next
Utility placement analysis from the GRID ability supplement, live in-match mode, League of Legends support (same engine idea for gold and objectives), and a VOD timestamp export.

---

## Methodology (separate field)
1. **State model.** Each round is a sequence of states after every kill, plant or defuse. Features: attackers and defenders alive, alive difference, spike planted, seconds left (round timer or spike timer), alive loadout value per side and their ratio, and map attack bias. Label: did the attackers win the round?
2. **Training.** HistGradientBoostingClassifier with monotonic constraints, so that more attackers alive can never lower the attackers' chance. The test set is held out by series to avoid leakage.
3. **Evaluation.** AUC 0.895, log-loss 0.399 (vs 0.690), Brier 0.132, and a 10-bin calibration table (shown in the app).
4. **Attribution.** The probability swing of a kill goes to the killer (+) and the victim (−). Deaths avenged within 5 s count half. Plants and defuses go to the actor.
5. **Grades.** ≥35/20/10 percentage points = Brilliant / Great / Good; losses of ≥10/20/35pp = Inaccuracy / Mistake / Blunder.
6. **Clutches.** A clutch is a round won after your team was down to its last player (1vX, including 1v1).
7. **Scouting.** Per team and map, over their last N maps: site shares, post-plant and retake conversion, first-duel zones, buy behaviour after pistol losses, and player roles. Rules convert these into counter-strategy, ranked by priority.

This solves the Category 1 problem (scouting for pro VALORANT coaches) in two ways. It automates the "how do they play this map" sheet, and it points to the exact rounds and decisions to review instead of whole VODs.

---

## Video script (≤ 3:00)
| Time | Show | Say |
|---|---|---|
| 0:00–0:15 | Title, then a match review screen | "ClutchIQ shows VALORANT players and coaches where rounds were won or lost, why each death happened, and how to prepare for the next opponent." |
| 0:15–0:45 | Matches list → open Cloud9 vs NRG Lotus | "ClutchIQ replays every round of official GRID data through a win-probability model…" |
| 0:45–1:20 | Eval graph, then the player table with grades | "Every kill, death and plant is graded by how much it swung the round." |
| 1:20–1:50 | Click a thrown round, step through events on the map | "Round 5: 98% to win, lost. Here is the exact death that threw it." |
| 1:50–2:30 | Scouting NRG on Lotus → game plan → coach briefing | "Before the next match: their retake on A wins 30%, so we hit A." |
| 2:30–2:50 | PyCharm with Junie doing a task, tests passing | "Built in PyCharm with Junie…" |
| 2:50–3:00 | Calibration table | "Calibrated on 857 pro series. ClutchIQ." |

No Riot logos, no game footage, no copyrighted music.
