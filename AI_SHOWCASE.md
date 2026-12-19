# AI-Powered Workflow Story: how ClutchIQ was built

ClutchIQ turns raw GRID VALORANT match feeds into a match review for players and coaches:
a win-probability model, a grade for every kill, an explanation for every death,
a round replay, scouting reports, team compositions and a game plan against a chosen opponent.

We built it with several AI tools. This page shows which tool did what, in which
order, and how JetBrains tools tied the work together. Everything here is
backed by the commit history, the pull requests and the screenshots in `docs/ai/`.

## The tools and their jobs

| Tool | What it did in this project |
|---|---|
| **PyCharm** (JetBrains All Products Pack) | Main IDE: project setup, virtual environment, terminal, Git (branches, commits, push), code review of every Junie diff |
| **Junie** (JetBrains AI coding agent, JetBrains AI Ultimate) | All work after the prototype: the v2 engine, team compositions, the conversational assistant, UI fixes, tests. Model: Claude Opus 5.5 for big tasks, Eco mode for small ones |
| **JetBrains AI Assistant** | Commit message generation (it failed once with "Could not generate the commit message"; we then wrote messages by hand) |
| **Claude** (general-purpose AI assistant, outside the IDE) | First prototype: data parser, win-probability model, first version of the web UI |
| **Ollama** (local model, qwen2.5:7b) | Free local LLM for the in-app assistant's open questions |

## Timeline

### Phase 1: prototype (Claude, outside the IDE)
We described the idea to Claude together with the hackathon rules and the GRID starter
repo's `AGENTS.md`. It produced the first version of the pipeline:
- the streaming parser for `.jsonl.zst` feeds (`clutchiq/parse_val.py`)
- the win-probability model (`clutchiq/winprob.py`, AUC 0.895, calibrated)
- the review engine with kill grades (`clutchiq/review.py`)
- a vanilla JS front-end (`web/`)

We ran it on the full data set, tested the pages and sent back many rounds of feedback
(the replay was jumping between positions, the Strategy Lab crashed for teams without
common maps, the assistant answered in English to Romanian questions).

### Phase 2: bringing it into PyCharm
- Opened the project in PyCharm, created the `.venv` (Python 3.14), installed `requirements.txt`
  and pushed the prototype as the first commit ("Initial prototype, imported into PyCharm").
- Wrote `.junie/guidelines.md` so Junie knows the hard rules: never commit GRID data, stream
  the feeds, add a test for every engine change, run `pytest` before finishing. Junie later
  added the right test command for the virtual environment (`.venv\Scripts\python.exe -m pytest -q`).
- TODO: screenshot of a green `pytest` run in PyCharm (`docs/ai/pycharm-pytest.png`).

### Phase 3: building it with Junie
Each task was one Junie session. Big tasks ran on their own branch and were merged through a
pull request. We read every diff, ran the tests and checked the page in the browser ourselves.

| # | Prompt (short) | What Junie changed | What we had to check or correct | Evidence |
|---|---|---|---|---|
| 1 | Rewrite the README and Devpost intro without the chess comparison | New title and intro in README.md and docs/DEVPOST.md | It also renamed the heading of the Devpost helper file; we caught it in code review and Junie restored it | commit "Junie: rewrite README…" |
| 2 | Rebuild review, player review and the assistant from scratch as v2, tests first | New `clutchiq/v2/` package, 61 new tests (71 total), v1/v2 comparison over 42,500 rounds and 300,212 deaths | It reported a jump in clutches (2,964 → 7,114). We asked for the definition and 3 example rounds, then checked Haven round 14 (Cloud9 vs NRG) in the replay: it was a real v1 bug | `docs/ai/v2-comparison.md`, `docs/ai/junie-v2-clutch-check.webp`, Pull Request #1 |
| 3 | Labels overlap in the replay when players stand close | Label placement that moves colliding labels and hides weapons in crowds | First version only avoided other labels, not player circles; we sent a screenshot of Haven round 14 at 1:33 and asked for circles and site letters to count as obstacles | TODO: before/after screenshots, commit |
| 4 | Team compositions from the data only (no outside game knowledge, no agent images) | `clutchiq/comps.py`, Compositions card in Scouting, Expected comp in the Strategy Lab, a new assistant intent in EN/RO; 16 new tests (87 total) | We checked NRG on Lotus against the agents shown in a real match replay | TODO: screenshots, commit |
| 5 | Make the assistant a real conversation (memory, follow-ups, rules) | Chat memory (last 10 messages), "why?" / "are you sure?" / "and on Haven?" follow-ups in EN/RO, system prompt, engine label | See the three measured iterations below | Pull Request #2 |
| 6 | Hide the back arrow on top-level pages; make the chat window resizable | Back arrow fixed at once; drag handles, saved size, gap between robot and chat | Resize did not work with a real mouse while Junie's headless tests passed (5 px hit zones over the shadow). We reported it twice with screenshots and dropped the maximize button we had asked for; Junie diagnosed it and made a 32 px grip | commit "Junie: drag-to-resize chat window…" |
| 7 | Quick start for judges, run in parallel in **JetBrains Air** (two agent sessions, each in its own git worktree) | Before the credits ran out, Junie tested a fresh clone like a judge would and found real problems: on a fresh Windows `python` opens the Microsoft Store (use the `py` launcher), the README said `cd clutchiq`, tests pass without the GRID data (199 pass, 7 skip), a 150-series build takes about 92 s, and a real-data test failed on the smaller cache (fixed in `tests/test_assistant.py`) | Both sessions stopped with "Insufficient account balance": our JetBrains AI credits were used up. The setup scripts, README section and CI workflow were then finished with Claude (outside the IDE), using its findings, and tested on a fresh clone | `setup.ps1`, `setup.sh`, `.github/workflows/tests.yml` |
| 8 | Empty Players table in Scouting for teams with one short map | Done with Claude, outside the IDE (no Junie credits left): threshold made relative to the rounds analysed, plus a "small sample" warning and a test | Checked on 1UP Esports on Bind: the table now lists their 5 players | commit "Scouting: player threshold scales with small samples" |

### The most interesting task: making the assistant trustworthy (task 5)
We wanted the in-app assistant to feel like a real AI, not a menu, without inventing statistics.
Junie built it in three measured iterations, each tested on the same 10 conversations:

1. **LLM with memory.** Ollama (qwen2.5:7b) answered follow-ups, but invented stats and
   sometimes answered in the wrong language.
2. **LLM rewrites ClutchIQ's facts + a number guard** (`clutchiq/v2/guard.py`: every number in a
   reply must exist in the data). No invented number reached the chat, but in 6 of 31 answers the
   model attached real numbers to the wrong fact (for example swapping killer and victim).
3. **Fact-first.** ClutchIQ answers every question it understands with its own text; the LLM only
   handles open questions, behind the number guard. Result: 28 of 30 answers came from ClutchIQ,
   all correct, in 0–3 s; 30 of 30 in the right language. A role table and a glossary of 10 concepts
   (`docs/ai/glossary-review.md`, for human review) answer "their duelist" and "how do trades work" offline.

Junie reported every failure itself, with numbers, which is how we chose the final design.
206 tests pass.

## How the tools worked together
- **The prototype was the fast part. The real work was review.** Every AI result was checked against
  real matches: we opened rounds in the replay and compared them with the data.
- **Measure, don't trust.** For the clutch fix and the assistant we asked Junie for numbers and
  examples before accepting a change.
- **Guidelines file = shared memory.** `.junie/guidelines.md` stopped Junie from touching the
  licensed data and made it write tests without being asked each time.
- **Branches for big tasks, one session per task.** Diffs stayed small enough to review.
- **Credits are a real budget.** We used Claude Opus 5.5 on High for every task and ran out of JetBrains AI credits three weeks before the deadline (they renew every 30 days). Next time: big models only for big tasks, Eco mode and a smaller model for the small ones.
- **What did not work:** a local 7B model is not reliable enough to reword statistics, and
  Junie's headless browser tests passed while the real mouse resize failed. Both were found by
  testing ourselves, and both changed the design.

## Evidence
- `.junie/guidelines.md` and `.idea/` are committed.
- Pull requests: #1 (v2 engine), #2 (assistant).
- Comparisons and reviews: `docs/ai/v2-comparison.md`, `docs/ai/glossary-review.md`.
- Screenshots: `docs/ai/`.
- Commit history: https://github.com/Ninjutzu24/ClutchIQ/commits/main. Junie's changes have
  commit messages starting with `Junie:`.
