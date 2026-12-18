# AI-Powered Workflow Story: how ClutchIQ was built

ClutchIQ turns raw GRID VALORANT match feeds into a chess-engine-style review:
a win-probability model, a grade for every kill, an explanation for every death,
a round replay, scouting reports and a game plan against a chosen opponent.

We built it with several AI tools. This page shows which tool did what, in which
order, and how JetBrains tools tied the work together. Everything here is
backed by the commit history and by the screenshots in `docs/ai/`.

> TEAM: replace every `TODO` with what really happened, and add the screenshot
> it names. Keep it honest: the judges can read the git history.

## The tools and their jobs

| Tool | What it did in this project |
|---|---|
| **PyCharm** (JetBrains All Products Pack) | Main IDE: project setup, virtual environment, run configurations (`build`, `server`, `pytest`), debugger, Git, terminal |
| **Junie** (JetBrains AI coding agent, AI Ultimate) | Bug fixes, new features and tests on the working codebase; see the task log below |
| **JetBrains AI Assistant** | Commit messages, code explanations, TODO |
| **Claude** (general-purpose AI assistant, outside the IDE) | First prototype: data parser, win-probability model, first version of the web UI |

## Timeline

### Phase 1: prototype (Claude, outside the IDE)
We described the idea ("a chess engine for VALORANT") to Claude together with the
hackathon rules and the GRID starter repo's `AGENTS.md`. It produced the first
version of the pipeline:
- the streaming parser for `.jsonl.zst` feeds (`clutchiq/parse_val.py`)
- the win-probability model (`clutchiq/winprob.py`, AUC 0.895, calibrated)
- the review engine with kill grades (`clutchiq/review.py`)
- a vanilla JS front-end (`web/`)

We then ran it on the full data set, tested the pages and sent back many rounds
of feedback: the replay was jumping between positions, the Strategy Lab crashed for
teams without common maps, and the assistant answered in English to Romanian questions.

### Phase 2: bringing it into PyCharm
- Opened the project in PyCharm, created the `.venv` (Python 3.14) and installed `requirements.txt`.
- Added run configurations for the data build, the server and the tests (committed in `.idea/`).
- Wrote `.junie/guidelines.md` so Junie knows the hard rules: never commit GRID data, stream
  the feeds, add a test for every engine change, run `pytest` before finishing.
- TODO: screenshot of the run configurations and of a green `pytest` run (`docs/ai/pycharm-run.png`).

### Phase 3: improving it with Junie
Each task was one Junie session. We read the diff before accepting it, ran the tests and
checked the page in the browser.

| # | Prompt (short) | What Junie changed | What we had to correct | Evidence |
|---|---|---|---|---|
| 1 | Scouting table empty for teams with one short map (e.g. 1UP Esports on Bind) | TODO | TODO | `docs/ai/junie-01.png`, commit TODO |
| 2 | Tests for the offline assistant (EN/RO) | TODO | TODO | `docs/ai/junie-02.png` |
| 3 | Full Romanian answers in the assistant | TODO | TODO | `docs/ai/junie-03.png` |
| 4 | Overlapping name labels in the replay | TODO | TODO | `docs/ai/junie-04.png` |
| 5 | "Copy VOD notes" button | TODO | TODO | `docs/ai/junie-05.png` |
| 6 | "Small sample" badges in the Strategy Lab | TODO | TODO | `docs/ai/junie-06.png` |
| TODO | | | | |

TODO: for the most interesting task, write 5–8 lines: the full prompt, what Junie
planned, what it ran (tests, commands), and one thing it got wrong or did better than expected.

### Phase 4: everyday work with AI Assistant
- Commit messages generated from the diff in the Commit window. TODO: screenshot.
- TODO: "Explain code" on `clutchiq/playerreview.py::explain_death` while learning the codebase.

## How the tools worked together
- **The prototype was the fast part. The real work was review.** Every AI output was checked
  against real matches: we opened rounds in the replay and compared them with the data.
- **Guidelines file = shared memory.** `.junie/guidelines.md` stopped Junie from touching the
  licensed data and made it write tests without being asked each time.
- **Small tasks beat big ones.** One bug or one feature per session gave diffs we could review
  in a few minutes.
- TODO: one honest thing that did not work (for example a task Junie had to redo).

## Evidence
- `.idea/` run configurations and `.junie/guidelines.md` are committed.
- Screenshots: `docs/ai/`.
- Commit history: TODO link to the repository's commits page. Junie's changes have
  commit messages starting with `Junie:`.
