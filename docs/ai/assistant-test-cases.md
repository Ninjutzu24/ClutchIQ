# Test cases for the Clutch assistant

Open the assistant (the robot in the corner), type the question and compare the answer with the expected result.
Some questions need a specific page; this is noted in each section.
Romanian questions are intentional: the assistant must answer in the language of the question.

## A. Anywhere in the app
| # | Input | Expected |
|---|---|---|
| 1 | `Salut` | a short greeting, in Romanian |
| 2 | `can you help me beat LOUD?` | plan against LOUD (sites, zones, Operator, entry) + their weakest map + asks "which team are you?" |
| 3 | `Salut, cum îi putem bate pe Sentinels?` | the same kind of plan, with a Romanian heading |
| 4 | `We are Cloud9, how do we beat NRG on Lotus?` | phased plan: pistol, round 2, gun rounds, key players, each with a "why" |
| 5 | `Which map should we pick against G2 Esports?` | their best and weakest map, plus what to ban and what to pick |
| 6 | `Ce hartă să alegem contra 100 Thieves?` | the same answer, in Romanian |
| 7 | `How does Xeppaa usually die?` | how and where he usually dies, and his best maps |
| 8 | `who is the best player of NRG?` | top 3 players with impact, duels and Operator kills |
| 9 | `Tell me a joke` / `spune o glumă` | a VALORANT joke |
| 10 | `mersi!` | answer in Romanian |
| 11 | `what can you do?` | the list of things it can do |

## B. On a match page (e.g. Cloud9 vs NRG, Haven)
| # | Input | Expected |
|---|---|---|
| 12 | `Why did we lose this map?` | "Cloud9 won 13–10…" (corrects the question) + what decided the map |
| 13 | `Explain round 15` | the round step by step: who killed whom, where, when it was 4v3, etc. |
| 14 | `explică runda 17` | the same for round 17 |
| 15 | the "Explain the most important round" button | explanation of the thrown round or the closest round |

## C. On a player page (e.g. mitch)
| # | Input | Expected |
|---|---|---|
| 16 | `Where did I make mistakes?` | rating, patterns and 3 moments with a "→ …" tip |
| 17 | `Unde am greșit?` | the same answer |

## D. In the Strategy Lab (Cloud9 vs NRG, Lotus)
| # | Input | Expected |
|---|---|---|
| 18 | `What should we do on pistol vs NRG?` | only the pistol and round 2 phases |
| 19 | `What works for us on Lotus?` | what works and what does not, with numbers |
| 20 | `how do we beat Sentinels` (no map) | picks their most played map and says so |

## E. Edge cases
| # | Action | Expected |
|---|---|---|
| 21 | Strategy Lab: 2Game vs ALTERNATE aTTaX Ruby on Fracture | "Not enough data on Fracture" message, plus buttons for the maps both teams have data on (Haven, Lotus, Split…). No error. |
| 22 | A meaningless question, e.g. `asdf` | the list of things it can do, not an error |

Note: the offline engine understands Romanian questions, but part of the content is still in English.
For fully Romanian answers to any question, start Ollama (see README, section "The assistant").
