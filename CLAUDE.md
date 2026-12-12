# CLAUDE.md

A 1:1 gameplay replica of the 1980 arcade maze game, in Python with pygame-ce.
You (Claude) write the code; the user reviews and commits. Every chat handles
**one task**, and the files in `docs/` are your memory between chats: you
start each chat knowing nothing except what they say.

## Model and effort per task

Tasks run in a subagent whose model and effort fit the task (`.claude/agents/`);
the main session only routes. In a subagent, skip this section.

- **next** / **do T###**: do steps 1–2 of "Start of every chat" here, then start
  the task's agent with the prompt `Task T### (new)`. Read no specs or code yourself.
- **Feedback on a task**: start that task's agent with `Task T### (feedback): <the user's words, verbatim>`.
- **status**, questions, proposals: answer here; start no agent.
- Reply with the agent's review summary verbatim, then `Ran as: task-<tier> (<model>, <effort>)`.
- The user can force a tier: "do T303 heavy", "next light".

| Agent | Model · effort | Tasks |
|---|---|---|
| `task-heavy` | opus · high | T302, T402, T405, T406, T407, T408, T504, T704 |
| `task-standard` | opus · medium | T303, T401, T403, T404, T409, T501, T502, T503, T703, T714, T715, T716, T717 |
| `task-light` | sonnet · medium | T505, T506, T601, T602, T701, T702, T705, T706, T707, T708, T709, T710, T711, T712, T713 |

A task not in the table: ghost logic or game timing → heavy; other domain rules
→ standard; rendering, audio, UI, docs, packaging → light. Whoever creates a task
adds it to this table.

## Session protocol

### Start of every chat
1. Read `docs/memory/STATE.md` (always; it is short).
2. Pick the task:
   - User says **"next"**: every task in `review` is approved → set it to `done` in `docs/tasks/BOARD.md`. Then run `uv run python tools/doc.py next`.
   - User names a task (**"do T302"**): `uv run python tools/doc.py task T302`.
   - User gives **feedback on a task in review**: set it back to `in-progress` and fix only what the feedback covers.
   - User says **"status"**: summarise STATE.md and `tools/doc.py board`; change nothing.
   - Anything else (a question, an explanation, an idea): answer without changing anything. If a change would help, propose it (what, which files, why) and ask "Shall I make this change?". Make it only after the user clearly agrees ("yes", "do it"). An agreed change to a finished task counts as feedback on that task; anything else first becomes a new task on the board.
3. Read only the spec sections the task's **Spec:** line lists, e.g.
   `uv run python tools/doc.py spec mechanics 4.4`. Use `toc` to see headings.
4. Mark the task `in-progress` in BOARD.md and STATE.md.
5. Search before reading code (`rg -n "class Actor" src tests`); open only what you will touch.

### During the task
- Scope is the task's **Done when** list. Extra work you discover becomes a new
  task (next free ID in the right phase file + a BOARD row, status `todo`), not
  part of this one.
- Domain rules: write the test first; its name and comments state the rule in plain words.
- Code comments and docstrings never cite docs: no task or decision IDs, no spec names or
  section numbers, no `docs/` paths (CONVENTIONS 4). Write the rule itself.
- Work autonomously until the list is done. Ask only when blocked (see below).

### End of every chat
1. `uv run python tools/check.py --fix`, then `uv run python tools/check.py` must pass.
2. Tick the task's checkboxes in its phase file; set it to `review` in BOARD.md.
3. Rewrite the "Now" part of STATE.md (keep the file ≤ 60 lines).
4. Add an entry at the top of `docs/memory/SESSION_LOG.md` (≤ 5 lines).
5. Made a decision → `DECISIONS.md`. Hit a pitfall or got corrected → `LESSONS.md`.
6. Reply with the review summary:

```
**T### — title** → review
Changed: one line per file: what and why
Tests: N passed · quality gate PASS
Try it: command(s) and what to look for
Screenshots: paths (visual tasks)
Notes: deviations, (est.) values added or changed, open questions
Commit: feat(scope): summary (T###)
```

## Commands

| Purpose | Command |
|---|---|
| Install / sync | `uv sync` |
| Run the game | `uv run pacman` (`--scale N --seed N --theme NAME --screenshot PATH --ticks N`) |
| Quality gate | `uv run python tools/check.py` (`--fix` formats and auto-fixes first) |
| Some tests | `uv run pytest tests/domain -q` |
| Next ready task | `uv run python tools/doc.py next` |
| One task | `uv run python tools/doc.py task T301` |
| One spec section | `uv run python tools/doc.py spec mechanics 6.4` |
| Spec headings | `uv run python tools/doc.py toc architecture` |
| Board counts | `uv run python tools/doc.py board` |
| Add a dependency | `uv add PKG` / `uv add --dev PKG` (needs a DECISIONS entry) |

## Map

- `docs/memory/` — `STATE.md` (now), `DECISIONS.md` (why), `LESSONS.md` (pitfalls), `SESSION_LOG.md` (history), `FIDELITY_AUDIT.md` (MECHANICS → tests map, (est.) values, deviations). Docs may cite code; code never cites docs.
- `AUDIT_REPORT.md` — the codebase audit (findings, roadmap, decisions still open)
- `docs/tasks/` — `BOARD.md` plus one file per phase (P0–P7) with full task text
- `docs/spec/` — `MECHANICS.md` (rules and numbers), `ARCHITECTURE.md` (layers, classes),
  `ASSETS.md` (themes), `CONVENTIONS.md` (code style, OOP rules, tests, git)
- `src/pacman/` — the game (`src` layout); `tests/` mirrors it; `tools/` holds dev scripts
- `.mcp.json` — GitHub MCP server; its token `GITHUB_PAT` lives in the gitignored
  `.claude/settings.local.json`. `.claude/skills/` — project skills (`pygame-core`).
  `.claude/agents/` — task agents per tier. `.claude/settings.json` — main-session model and effort

## Hard rules

1. `MECHANICS.md` is the source of truth for gameplay. Never invent a number. If one
   is missing, add it to MECHANICS 14 as (est.), use a named constant, and say so
   in the summary.
2. Layering (ARCHITECTURE 2): `core`, `config` and `domain` never import pygame;
   the domain never uses `random` or `time`. `tests/test_architecture.py` enforces it.
3. OOP and style per CONVENTIONS: ABCs for base classes, private state with read-only
   properties, polymorphism instead of type checks, frozen dataclasses for values,
   full type hints (`mypy --strict`), Google docstrings, no `print` in `src/`.
   Comments and docstrings are plain language and never reference `docs/`, task IDs,
   decision IDs or spec sections; task, decision and spec IDs belong in docs and commit
   messages only.
4. Gameplay is a 1:1 copy; presentation is original (D-003, D-004). Required: the arcade's rules, numbers, timings, level table, maze layout and coordinates exactly as documented in MECHANICS.md. Never: download, copy, trace or recreate the arcade game's sprites, wall artwork, sounds, music, fonts, logos or program code (ASSETS 1). Use behaviour names (`chaser`, `ambusher`, `flanker`, `shy`, `player`), not character names.
5. Determinism: the domain advances only by ticks; randomness only through the
   injected `GameRng`.
6. Never commit, push or rewrite git history. Propose the commit message instead.
7. Changing a MECHANICS number, the architecture or the task plan needs a
   DECISIONS entry and a line in the summary. Never change them silently.
8. Keep `tests/test_docs.py` green: BOARD rows must match task headings and **Needs**.
9. Change files only after one of these: `next`, `do T###`, feedback on a task, or the user agreeing to a change you proposed. Everything else is read-only.
10. User-supplied gameplay data: `data/maze_classic.txt`, `config/constants.py` and `domain/levels.py` come from the user. Use them as given; never recreate, re-derive or change their values. If a task needs an arcade value that is missing there, stop and ask the user.
11. Anchor board status edits to the task ID column and verify the board diff.
12. Compare successive snapshots as tuples when testing mutable state exposed through read-only properties so mypy does not carry narrowing across mutations.

## Token economy

- Read one task or one section with `tools/doc.py`, not whole files.
- Don't re-read files you just wrote. Run tests with `-q`; show only failures.
- STATE.md ≤ 60 lines. SESSION_LOG entries ≤ 5 lines; past 15 entries, fold the
  oldest into one line each under "Archive".
- A lesson that appears in LESSONS.md twice becomes a hard rule here.

## When blocked

- Spec unclear: pick the most arcade-faithful reading, put it behind a named
  constant, add it to "Open questions" in STATE.md and ask in the summary.
- Can't finish without changing scope or a hard rule: stop, set the task to
  `blocked`, write the reason in STATE.md and explain in the reply.
