"""ClutchIQ v2: a clean rewrite of the review, player review and assistant modules.

Layout
- model.py         Round (read-only view over a parsed round) and Moment (one kill seen from one team)
- explain.py       rule-based explanations: one small function per death rule / kill rule
- review.py        win-probability swings, grades, trades, clutches, round tags, insights
- playerreview.py  a player's costliest moments, best plays and repeated patterns
- nlu.py           language detection and entity parsing (teams, players, maps, rounds)
- intents.py       the intent registry of the offline assistant
- tools.py         analysis functions shared by the LLM engines and the offline intents
- texts.py         English / Romanian answer templates
- chat.py          answer(): Claude, an OpenAI-compatible local model, or the offline intents

Every public function returns the same JSON shapes as v1, so the web front-end works with either
version (select it with CLUTCHIQ_ENGINE=v1|v2, see clutchiq/engine.py).
"""
