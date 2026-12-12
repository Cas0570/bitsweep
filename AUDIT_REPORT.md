# Codebase audit — pacman-replica

Branch `chore/codebase-audit`, audited 2026-12-12 against `main` (25 commits, see §11).
Scope: `src/`, `tests/`, `tools/`, pyproject tool configuration, README, and the comment
convention in CLAUDE.md, CONVENTIONS.md and DECISIONS.md (D-066).

Gameplay was held fixed throughout. Every commit was checked against a recorded baseline:
- a fingerprint of seeds 1–3 with scripted input;
- two invincible runs and two bot runs that reach level 15, plus two mortal bot runs;
- replay round trips;
- byte-for-byte CLI screenshots;
- a dump of every evaluated public constant.

All of them are identical at HEAD. An independent verifier, which had not seen the work, re-ran
those checks plus test-count, coverage and diff reviews. All eight checks passed; its findings
are fixed in `f0adbc9` and `7d0dabd` (§4).

Every agent was given the same rulebook as a file it had to read first, rather than having the
rules pasted into its prompt.

## 1. Executive summary

| Dimension | Grade | Why |
|---|---|---|
| Correctness | **A−** | No gameplay defect found. The tick order, timers, fright, house release, Elroy and bonus all match the rules, and every run in the deterministic fingerprint is unchanged. Two rule readings are open (§10), and the replay state hash does not cover all state (DOM-01). |
| Security | **A−** | A local single-player game whose untrusted inputs are its own files: settings, replays, high score, theme zips and manifests. Every loader now fails cleanly on corrupt, hostile, oversized or deeply nested input. There is no eval, pickle or shell, and no secrets in the repo. |
| Reliability | **B+** | All three stores now write atomically, a broken theme falls back, and CLI errors exit cleanly. Open: a high-score read error can lead to the real file being overwritten (§10); corrupt replays are never pruned; a window close does not save the replay. |
| Performance | **A** | 0.31 ms per gameplay tick including drawing, about 2% of the 16.67 ms budget. Frame pacing causes slight judder (PERF-02); game speed is unaffected. |
| Maintainability | **B** | Every function radon rated C or worse in `src` is split, and duplication is removed. Left: `App` is a ~330-line god class, scenes duplicate list navigation and the presentation stack, name-mangled `__x` state is used against the convention, and `World` exposes mutable collaborators. |
| Tests | **A−** | 1042 tests, 98.5% line and 94.0% branch coverage, domain at 100% branch, zero warnings, stable in random order. Left: about 70 accesses to private `App` internals from tests. |
| Dependencies | **A−** | No known vulnerabilities, deptry is clean, and the version floors are corrected. There is no CI or pre-commit, and the sdist ships `.claude/` and `docs/memory`. |

**Top five risks (open)**
1. **High score overwrite after a read error (Medium).** If the high-score file can't be read, the
   session starts with high score 0, so the first game's save replaces the real (unread) value.
   Needs a decision on the intended behaviour (§10).
2. **Replay verification can pass on games that differ (DOM-01, Medium).** `world_state_hash`
   leaves out the player's buffered turn, ghost reversal flags, the fright timer and others. A
   replay that diverged in those can still "match". Fixing it invalidates every saved replay, so
   it needs a format-version bump.
3. **No automated gate (Info → Medium).** `tools/check.py` runs only when someone remembers to
   run it. There is no CI and no pre-commit hook (§9).
4. **`App` is a god class, and tests reach into its private state (APP-08, TST-12, Medium).**
   Navigation, window management, high-score persistence and theme fallback live in one class,
   and about 70 test lines read `app._scenes` and similar. Every change to the app ripples into
   five test modules. `tests/support/app_state.py` now concentrates the access in one place.
5. **The sdist leaks local tooling (TT-16, Low).** `uv build` ships `.claude/` (settings, agents,
   skills, a lock file), `.mcp.json` and `docs/memory/`. There are no secrets today, since the
   token lives in the gitignored `settings.local.json`, but it is one careless edit away.

## 2. Metrics before → after

| Metric | Before (`main`) | After (HEAD) |
|---|---|---|
| Lint (ruff), format, types (mypy --strict) | pass | pass |
| Tests | 878 passed | 1042 passed |
| Pytest warnings | 31 (count depended on test order) | **0**, also in random order |
| Coverage, line / branch | 97.5% / 91.4% | 98.5% / 94.0% |
| Coverage `domain/`, line / branch | 99.8% / 98.5% | 100% / 100% |
| Functions radon C or worse, `src` | 12 | **0** |
| Functions radon C or worse, `tools` | 4 (`cut_font` D21, …) | 1 (`extract_walls` C13) |
| ruff C901/PLR0911/0912/0915 hits | 5 | 0 |
| Doc, task and decision references in code | 627 | 0 in comments and docstrings (39 functional hits remain: doc paths that `tools/doc.py` reads, its printed usage text, assertion strings, one hex colour) |
| ruff `S` in src and tools / bandit | 7 / 5 Low | 3 / 1 Low (all justified, §7) |
| Gameplay time per tick (update + draw, 6000 ticks) | 0.30–0.32 ms | 0.31–0.32 ms (same machine, interleaved runs: no measurable change) |
| Dependency vulnerabilities (pip-audit) | 0 | 0 |
| deptry, `uv lock --check` | clean | clean |
| `src/` Python lines | 8802 | 9269 (+ validation, atomic writes, helpers, docstrings) |

The prescribed profile (`--seed 1 --ticks 6000 --screenshot`) only ticks the menu scene and
mostly measures imports (0.08 s). Gameplay was profiled with a PlayScene harness instead. The top
cumulative entries per 6000 ticks are:

| Function | Time |
|---|---|
| `PlayScene.draw` | 2.03 s |
| `GameViews.draw` | 2.02 s |
| `Surface.blit`, 845k calls | 1.43 s |
| `PelletView.draw` | 1.10 s |
| `PlayScene.update` | 1.09 s |
| `GameFlow.tick` | 0.85 s |
| `World.step` | 0.83 s |
| `HudView.draw` | 0.53 s |
| `World.__move_ghosts` | 0.49 s |
| `Actor.tick`, 24k calls | 0.40 s |
| `HudView._draw_scores` | 0.36 s |
| `TextRenderer.draw`, 21k calls | 0.33 s |

These times are inflated by the profiler. Unprofiled, a tick takes 0.31 ms.

## 3. Changes made

| Category | Count | Commit(s) |
|---|---|---|
| Comments and docstrings rewritten in plain language (R1, R5) | 114 files, 627 references. AST-verified: only comments, docstrings and 4 test names changed | `3533bf8` |
| Constants centralised or derived (R2) | ~25 literals moved to named constants. 9 values re-expressed as derivations with identical values. 2 duplicate definitions merged (`TICK_RATE`, `MAX_SCALE`) | `1d80c2a`, `370b46c` |
| Dead code deleted (R3) | 21 items, 8 tests that only exercised them | `3c6c55b` |
| Bug, security and reliability fixes, each test-first | 15 fix commits | §11 |
| Complexity splits and tidy-ups (R4, R11) | 12 C-rated functions in src and 3 in tools split. Duplicated neighbour lookup, sprite anchoring, record/replay tick path, fixed keys, sound keys and 7 test builders unified | `64d5f85`, `49b0aaa`, `7d0dabd` |
| New tests (R12) | +164 net (878 → 1042) | `007b523` and the fix commits |
| Warnings (R6) | 31 → 0 | `3c6fa71` |
| Docs and convention | CLAUDE.md, CONVENTIONS.md, DECISIONS D-066, README | `743010d`, `92b31ac` |

**Deleted code and the proof that each was unused.** Every proof was an `rg` over `src`, `tests`
and `tools`, plus a check for `getattr`/string dispatch, `__all__`, the entry point, manifest and
JSON keys, and pytest fixtures.

| Symbol | Proof |
|---|---|
| `core.timer.TickTimer` (and 3 tests) | Referenced only by `tests/core/test_timer.py`. |
| `EventBus.unsubscribe` (and 1 test) | No caller; `SoundManager` only subscribes. |
| `domain.events.GhostRevived` (1 parametrize case) | Never emitted or subscribed. |
| `scenes/coming_soon_scene.py` (`ComingSoonScene`, `COMING_SOON_TEXT`, `BACK_HINT`) | Built only by a test. Settings and replays have real scenes now. |
| `App.set_screen_factory`, `MenuScreen`, `_screen_factories`, `_open` (1 test) | The factory hook was used only by that test. It was replaced by `_show_settings` / `_show_replay_list`. |
| `resources.theme.DEFAULT_THEME` (1 test) | Never read in `src`. It was an alias of `config.settings.DEFAULT_THEME_NAME`. |
| `GhostState.can_use_door` and 3 overrides | No reader. Door passability is decided by the maze and the fixed house paths. |
| `_InsideHouse.mode_changed` property | No reader; the code uses the field. |
| `InputReplayer.recording`, `.replay`, `.feed` | `ReplayScene` uses only `new_game` and `step`. |
| `Maze.is_door`, `Maze.is_house` | Test-only. Tests now compare `tile_type(...)`. |
| `App(settings=)`, `HighScoreStore(salt_source=)` parameters | Never passed. |
| `DOOR_TILES`, `DOT_COUNT`, `ENERGIZER_COUNT`, `MAZE_ROWS` constants | Unused in `src` and `tools`. Tests keep the literal counts (240, 4, 31). See §10. |
| `PlayScene` without `on_exit` and its new-game-after-GAME-OVER branch, `GameFlow.new_game` (1 test) | The app always passes `on_exit`, so the branch was unreachable. |
| `HudView.draw(tick=0)` default | The only caller passes the tick. |
| `core.intent.NO_INTENT` | Test-only. Moved to `tests/support/intents.py`. |
| `Ghost.revive` | No caller after the state refactor (ACT-06). |
| `World.score` | Duplicated `World.scores.score` (DOM-18). |
| pytest marker `display`, unused test parameters | `rg mark.display` finds 0 hits; ruff ARG. |
| Test `test_scatter_target_values` | Exact duplicate of `tests/config/test_constants.py::test_scatter_targets`. |

## 4. Findings

The review produced 259 findings: 8 High, 62 Medium, 160 Low and 29 Info (no Critical). The table
lists every High and Medium finding, plus the Low findings that were fixed as bugs. All other Low
and Info findings are folded into §6 and §8. The full per-layer lists, with evidence, are in the
audit scratch folder and are summarised here.

| id | sev | file:line (at `main`) | rule | finding | status |
|---|---|---|---|---|---|
| CFG-01 / APP-01 / SEC-01 | High | config/settings.py:134 | R9 | A settings file that is not valid UTF-8 crashed startup. | fixed `823cdcd` |
| SEC-02 | Medium | settings.py, replay_store.py, theme.py | R8 | Deeply nested JSON raised `RecursionError` out of all three loaders. | fixed `823cdcd`, `e50864b` |
| APP-02 / SEC-05 | High | data/replay_store.py:267 | R9 | One replay without a UTC offset made sorting raise and broke the replay list. | fixed `5cc7d7d` |
| SEC-03 / APP-36 / DOM-04 | High | domain/replay.py:82 | R8 | Unbounded run counts in a replay exhausted memory. | fixed `ec566f5` (`MAX_REPLAY_TICKS`) |
| SEC-04 / DOM-03 | High | domain/replay.py:76 | R8 | Out-of-range lives, level and scores loaded and crashed later. | fixed `ec566f5` |
| APP-03 | Medium | data/replay_store.py:250 | R9 | The replay format version was never checked on load. | fixed `ec566f5`, `f0adbc9` |
| TT-01 | High | pyproject.toml:8 | R13 | The `pygame-ce>=2.5` floor was too low (`pygame.typing` arrived in 2.5.2). | fixed `c339490` |
| TT-02 | Medium | pyproject.toml:16 | R13 | The `ruff>=0.8` floor fails the gate. | fixed `c339490` (`>=0.13`) |
| APP-06 | Medium | data/high_score_store.py:141 | R9 | A read error (lock, permission) moved a good high-score file to `.bad`. | fixed `a314e94`; follow-up in §10 |
| CFG-02 / SEC-07 / APP-04 | Medium | settings.py:152, replay_store.py | R9 | Settings and replays were written in place; a crash mid-write left a truncated file. | fixed `945df2e` (`core/files.atomic_write_text`) |
| APP-07 / SEC-06 | Medium | app.py:205 | R9 | A broken saved theme (bad manifest, `../..`) crashed startup instead of falling back. | fixed `109d777` |
| TLS-01 / TLS-02 / SEC-09 | Medium | tools/make_theme.py:89, 119 | R8 | Zip bombs, encrypted members and bad build values ended in tracebacks or exhausted memory. | fixed `04c75ea` |
| APP-12 (CLI part) | Low | app.py:437 | R9 | An unwritable `--screenshot` path ended in a traceback. | fixed `5adc83e` |
| SCN-17 | Low | scenes/settings_scene.py:139 | R7 | Centring and right-aligning measured the raw text, not the upper-cased drawn text ("ß" → "SS"). | fixed `7f3b573` |
| SCN-19 (menu part) | Low | scenes/menu_scene.py:59 | R9 | A menu without buttons failed on the first key press. | fixed `1961adb`; theme choice part in §10 |
| TLS-15 | Low | tools/check.py:35 | R9 | Unknown gate arguments (`--fxi`) were silently ignored. | fixed `ee43501` |
| ACT-01 | Medium | ghosts/states.py:117 | R3 | `can_use_door` was a misleading unused API. | fixed `3c6c55b` |
| ACT-04 | Medium | actors/player.py:66 | R4 | The tunnel-wrapping neighbour lookup was duplicated. | fixed `64d5f85` |
| APP-24 / TT-05 / TT-03 / TLS-17 / TT-14 | Medium | tests | R12 | Test gaps: theme error paths, zero-fright house ghosts, a "hides the player" test without that assertion, tools untested. | fixed `007b523` |
| APP-25 / CFG-03 / REN-01 | Medium | rendering/screen.py:5 | R2 | `MAX_SCALE` was defined twice. | fixed `1d80c2a` |
| CFG-04 / CORE-01 | Medium | core/timer.py:1 | R2 | The tick rate had two names. | fixed `1d80c2a` |
| CFG-05 / CORE-02 | Medium | core/geometry.py:7 | R2 | Tile size and centre offsets were private copies. | fixed `1d80c2a` |
| CFG-08 / REN-02 / REN-03 / REN-04 | Medium | hud_view.py, maze_view.py | R2 | Rendering re-hard-coded the message row, HUD icon count and flash count. | fixed `1d80c2a` |
| CORE-06 / SCN-11 | Medium | controls/keyboard.py:22 | R4 | The fixed keys were spread over three modules. | fixed `64d5f85`, `49b0aaa` |
| DOM-05 | Medium | domain/events.py:72 | R3 | `GhostRevived` was never emitted. | fixed (deleted) `3c6c55b` |
| SCN-01 / SCN-02 / TT-14 | Medium | scenes | R3 | Stale `ComingSoonScene` and an unreachable PlayScene branch. | fixed `3c6c55b` |
| SCN-03 | Medium | scenes/play_scene.py:141 | R4 | Recording and replay were two copies of one tick rule. | fixed `64d5f85` |
| SCN-04 / SCN-05 / SCN-06, APP-09 to APP-12, CFG-22, TLS-06 to TLS-08 | Medium | scenes, app, settings, tools | R11 | Functions rated radon C or D. | fixed `64d5f85`, `49b0aaa` |
| SCN-16 | Medium | scenes/settings_scene.py:117 | R11 | `Painter` exposed mutable public attributes. | fixed (privacy) `64d5f85` |
| TST-01 / TT-09 / TST-03 | Medium | tests/conftest.py | R6 | 31 warnings whose count depended on test order. | fixed `3c6fa71` |
| TST-04 | Medium | tests/core | R3 | Tests only exercised dead code. | fixed `3c6c55b` |
| TST-08 / TST-11 | Medium | tests | R4 | 7 `TickContext` builders and 4 copies of the sound-key list. | fixed `49b0aaa` |
| TT-17 | Medium | README.md | R13 | The README was stale ("scaffold only", `git init`, planned controls). | fixed `92b31ac` |
| DOM-01 | Medium | domain/replay.py:219 | R7 | `world_state_hash` misses state that changes how the game plays on. | reported (roadmap R-1); docstring corrected |
| DOM-17 / ACT-13 / CORE-14 | Medium | 8 domain modules, actors, keyboard | R4 | Name-mangled `self.__x` everywhere, against CONVENTIONS 2.3. | reported (roadmap R-6) |
| DOM-21 | Medium | domain/world.py:103 | R11 | `World` hands views the live mutable collaborators. | reported (roadmap R-5) |
| APP-08 | Medium | app.py:65 | R11 | `App` is a god class. | reported (roadmap R-3) |
| TST-12 / TT-08 | Medium | tests (≈70 SLF001) | R12 | App tests use private state. | reported (roadmap R-3) |
| SCN-08 / SCN-09 / REN-11 | Medium | menu, replay list, settings scenes | R4 | List navigation and centred text are written three times. | reported (roadmap R-4) |
| SCN-12 | Medium | play_scene.py, replay_scene.py | R4 | The presentation stack is duplicated. | reported (roadmap R-4) |
| SCN-13 | Medium | scenes/title_scene.py:312 | R4 | Re-implements the HUD score drawing. | reported (roadmap R-4) |
| REN-09 | Medium | 6 rendering modules | R4 | SpriteSheet and Animation construction is repeated 8 times. | reported (roadmap R-4) |
| PERF-02 | Medium | app.py:335 | R10 | `Clock.tick(60)` gives about 62.3 FPS, so about 2.5 frames per second repeat (judder). There is no vsync. Game speed stays at 60 ticks/s. | reported (roadmap R-7, T705) |
| TT-15 / TT-16 | Medium/Low | pyproject.toml | R13 | The wheel has no theme (by design); the sdist ships `.claude/` and `docs/memory`. | reported (roadmap R-8) |

**Remaining Low and Info findings with a concrete proposal:**
- APP-05: corrupt replays are never pruned.
- APP-30 and APP-31: sound and sprite keys are bare strings.
- APP-32: three "int but not bool" helpers.
- APP-35: the mixer is never quit.
- APP-37: closing the window does not save the replay.
- CORE-07: the tap-latching docstring is wrong while another key is held.
- DOM-02: two level-start paths release ghosts differently.
- DOM-19: `GameOver` names both a phase and an event.
- DOM-25: release before `suspend_elroy` is order-fragile.
- ACT-12: `Player` overrides a template method.
- ACT-17: wide `Ghost` API.
- REN-18: DebugOverlay builds its own font.
- REN-19: HUD layout constants are public.
- REN-20: the attract-chase clock is not reset.
- PERF-01: `present()` allocates per frame (−0.3 ms measured).
- PERF-03: unconverted theme surfaces (draw −55% measured).
- PERF-04: pellet layer cache.
- CFG-16: x = 111 is repeated in four positions.
- CFG-28: the catch-up cap of 5 is hidden in core.
- TLS-05, TLS-09, TLS-13 and TLS-14: make_theme door offset, duplicated scans, `--force` deleting the old theme for good, and `pygame.init` without quit.
- TT-12: one 2.6 s title test.
- TT-18: the pygame banner on every CLI call.

## 5. Kept despite looking unused

| Symbol | Reason |
|---|---|
| `GhostHouse.waiting`, `.personal_counters`, `.global_counter`, `.idle_ticks`; `ModeController.is_paused`; `CollisionResolver.eaten_since_energizer`; `FrightController.duration_ticks`; `PelletField.has_pellet`; `ChaserGhost.elroy_suspended`; `World.level`; `InputRecorder.tick_count`; `Animation.is_finished` | Read-only observer seams: the only public way for tests to check a game rule (CONVENTIONS 2.3: "If a test needs it, add a public read-only property"). Deleting them would push the tests into private state. |
| `AttractChase.player_x/ghost_xs/energizer_eaten/popup_points`, `DebugOverlay.visible`, `PlayScene.is_paused/debug_overlay/flow/bus`, `ReplayScene.flow/hash_matches`, `SceneManager.active_scene`, `TitleScene.stage`, `MenuScene.buttons`, `SettingsScene.message`, `KeyEntry.action` | Presentation observer seams, for the same reason. |
| `SoundManager.muted/volume`, `ReplayStore.directory`, `HighScoreStore.path`, `App.settings/theme`, `Theme.sound_paths` | Accessors used by tests and by the settings flow. |
| `ThemeLoader.use_root`, make_theme `--themes-dir` (hidden) | Test injection points: they keep tests off the user's real theme folder. |
| `TileType.HOUSE` | Reached by value lookup `TileType("H")` while parsing the maze file. |
| `pacman.__version__` | Packaging. Named by todo task T705 (version 1.0.0). |
| levels.py CHASER personal dot limit (always 0) | User-supplied arcade data (hard rule 10). |

## 6. Minor inconsistencies worth listing

- **Name-mangled `__x` versus `_x` (DOM-17, ACT-13, CORE-14).** It recurs in 10+ modules, and new
  code copies whatever is nearby. The convention needs either changing or applying.
- **"Int but not bool" checks written three ways (APP-32).** Each new loader adds its own; one
  helper in `core` would stop it.
- **`GameOver` is both a phase class and an event (DOM-19).** It is imported as `GameOverEvent` in
  one module. Easy to mix up when adding phases.
- **Sound, sprite and bonus keys built with `kind.name.lower()` and bare strings (APP-30,
  APP-31).** A renamed enum member silently breaks a theme lookup. This is the pattern most
  likely to be copied.
- **Docstrings that overstate behaviour (ACT-08, CORE-07).** ACT-08 was corrected. In CORE-07,
  the keyboard docstring promises tap latching that fails while another key is held.

## 7. Suppressions added

The audit added no `# type: ignore` and no pyproject ignore rule. It removed several `noqa`
(TLS-10) and the narrowing asserts (SCN-07, APP-13, APP-14). The three remaining ruff `S` hits
were there before the audit and are deliberate:
- `S311` in `core/rng.py`: a seeded game RNG, not cryptography.
- `S603` in `tools/check.py` and `tools/make_theme.py`: list argv, no shell, binaries from
  `sys.executable` and `shutil.which`.

| Location | Suppression | Justification |
|---|---|---|
| `tests/conftest.py`, the `_pygame_video` fixture | `# noqa: PLC0415` (import inside a function) | pygame must be imported after the SDL dummy-driver environment is set at the top of conftest, like the other hooks in that file. The reason is in a comment above the import. |

## 8. Improvement roadmap

These are ready to copy onto the board. Effort: S < ½ day, M 1–2 days, L 3+ days.

| # | Proposed task | Findings | Effort | Impact |
|---|---|---|---|---|
| R-1 | Replay hash v2: include the buffered turn, reversal flags, fright and mode timers, and house counters in `world_state_hash`; bump `REPLAY_FORMAT_VERSION`; keep reading v1 replays as "unverified". | DOM-01 | M | High: replay verification becomes trustworthy |
| R-2 | High-score safety: a session whose high score could not be read never overwrites the file (or merges with it on save). | §10, APP-06 follow-up | S | High: prevents losing the user's record |
| R-3 | Split `App` into a navigator, a window/display manager and the persistence wiring. Give tests a small public test API instead of `app._scenes`. | APP-08, TST-12, TT-08 | L | Medium: lower change cost and safer tests |
| R-4 | Presentation dedup: one list-menu widget (menu, replay list, settings), one centred-text helper, one PlayScene/ReplayScene presentation builder, one HUD score renderer used by the title, one `SpriteSheet`/`Animation` factory. | SCN-08/09/12/13, REN-09/11 | M | Medium |
| R-5 | Read-only views: `World` exposes `Protocol` views (pellets, fright, house) to rendering and audio instead of mutable collaborators. | DOM-21, ACT-17 | M | Medium: enforces the layer contract |
| R-6 | Decide `__x` versus `_x`, then apply it mechanically (or relax CONVENTIONS 2.3). | DOM-17, ACT-13, CORE-14 | M | Low to Medium: consistency |
| R-7 | Frame pacing and drawing (T705): vsync or `tick_busy_loop`, a reused scale buffer in `present()`, and `convert_alpha()` of theme surfaces after `set_mode`, with a pixel-identity check. | PERF-01/02/03/04 | M | Medium: removes judder; draw time −55% |
| R-8 | Packaging: exclude `.claude/`, `.mcp.json`, `docs/memory`, `skills-lock.json` from the sdist; hide the pygame banner (`PYGAME_HIDE_SUPPORT_PROMPT`). | TT-16, TT-18 | S | Low |
| R-9 | Replay store hygiene: prune corrupt files past the cap, save the replay on window close, quit the mixer on shutdown. | APP-05, APP-37, APP-35 | S | Low to Medium |
| R-10 | Typed keys: derive sound, ghost and bonus keys from the enums in one place; a single "int not bool" helper. | APP-30/31/32 | S | Low |
| R-11 | make_theme tidy: one pixel-scan and flood-fill helper, split `extract_walls` (C13), `--force` keeps a backup, `pygame.quit()` after building. | TLS-05/09/13/14 | M | Low |
| R-12 | Input semantics: decide tap latching while another key is held, then fix the code or the docstring. | CORE-07 | S | Low (feel) |
| R-13 | Speed up the 2.6 s title test (sample frames instead of scanning 900). | TT-12 | S | Low |

## 9. Tooling recommendations

- **CI (GitHub Actions):**
  - `uv sync --locked`, then `uv run python tools/check.py` on Linux with the SDL dummy drivers;
  - `uv lock --check`;
  - `uv build`;
  - weekly `uv run --with pip-audit pip-audit`.
- **pre-commit:** ruff format, ruff check and mypy on the staged files; the full tests stay in CI.
- **Coverage threshold:** `--cov-fail-under=97` overall and 100% branch on `src/pacman/domain`.
  Add `tools` to the coverage `source`; it was invisible before.
- **Extra ruff rules:**
  - `S` (bandit), with per-file ignores for tests;
  - `PL` complexity caps: `max-branches=10`, `max-statements=40`;
  - `C901` with `max-complexity = 10` to lock in the radon cleanup;
  - `SLF001` in tests once R-3 lands.
- **Ad hoc, worth keeping:**
  - radon (complexity), vulture (`--min-confidence 60`), deptry;
  - pytest-randomly in CI, to keep tests independent of order;
  - mutmut on `domain/` before releases.

## 10. Needs a human decision

1. **High score after a read error.** Moving the file aside on a read error is fixed, but the
   session then starts at 0 and its first save overwrites the unread file. Should a session that
   could not read the file skip saving, or save only when it beats a value read again first (R-2)?
2. **Test-only observer properties (§5).** CONVENTIONS 2.3 asks for them; the audit rule "used
   only by tests = unused" says delete them. They were kept. Confirm, or name the ones to remove.
3. **Removed user-supplied constants.** `DOT_COUNT`, `ENERGIZER_COUNT`, `MAZE_ROWS` and `DOOR_TILES`
   were unused and deleted. Nine values in `constants.py` are now written as derivations with
   identical values; the verifier compared every value and type. The audit brief allowed both,
   but hard rule 10 says the user's file is used as given. Restore the four names, or keep the
   tidied file?
4. **Gameplay reading: a second energizer during fright.** Ghosts that are already frightened do
   not reverse when another energizer is eaten (pinned by `test_states.py`). The spec lists only
   scatter/chase → frightened. Is that the intended arcade behaviour?
5. **Gameplay reading: eyes and reversals.** Eyes reverse on scatter/chase changes ("every ghost
   outside the house"), and a pending reversal survives being eaten. Should eyes count?
6. **Tap latching (CORE-07).** Should a direction tapped between two ticks win while another
   direction key is held?
7. **Theme choice with an empty theme list (SCN-19, second half).** The settings `ChoiceEntry`
   assumes at least one theme. The app always has one when settings open, but the widget does not
   enforce it.
8. **Window caption.** `WINDOW_TITLE = "Pac-Man"` names the original game in the presentation
   layer, while CLAUDE.md rule 4 asks for behaviour names. Keep it or rename it?
9. **Frame pacing (PERF-02).** Should vsync or busy-loop timing (more CPU) be accepted to remove
   the about 2.5 repeated frames per second?
10. **Doc follow-ups (out of scope for this audit).** The docs still name removed or renamed code:
    - ARCHITECTURE.md:49, 160, 224 (`TickTimer`, `can_use_door`, `GhostRevived`);
    - CONVENTIONS.md:63;
    - DECISIONS.md:144, 180, 193, 294, 309, 321 and D-038 (`Ghost.revive`);
    - STATE.md;
    - P0/P1 task text;
    - FIDELITY_AUDIT.md (four renamed tests, `TICK_RATE`).

## 11. Commit list (`git log --oneline main..HEAD`)

`20d0a25` is the user's own settings change, made during the audit. The audit's own commits follow
it.

```
(this commit) docs: add audit report
92b31ac docs(readme): describe the playable game, theme setup and current controls
e50864b fix(data): skip replay files and theme manifests nested too deeply to parse
7d0dabd refactor(data): keep the replay version check in its own helper
f0adbc9 fix: address audit verification findings
743010d docs: retire spec-section citations in code
3c6fa71 chore: zero lint and test warnings
49b0aaa refactor: share fixed keys, sound keys and test helpers across layers
64d5f85 refactor: simplify and tidy per audit
1961adb fix(scenes): refuse a menu without buttons instead of failing on the first key
7f3b573 fix(scenes): place settings text by the string actually drawn
ee43501 fix(tools): warn about unknown arguments to the quality gate
007b523 test: cover phase flags, zero-fright house ghosts, theme error paths, replay toggles and dev tools
945df2e fix(data): write settings and replay files atomically
109d777 fix(app): fall back to another theme when the saved theme is broken
5adc83e fix(app): report an unwritable --screenshot path as a CLI error
04c75ea fix(tools): report unreadable or oversized theme zips and malformed build options cleanly
ec566f5 fix(replay): reject replay files with unbounded run counts or out-of-range values
5cc7d7d fix(data): skip replay files whose created time has no UTC offset
a314e94 fix(data): keep the high-score file when it cannot be read
c339490 fix(deps): raise pygame-ce and ruff floors to the first versions that work
823cdcd fix(config): fall back to default settings on undecodable or too-deep settings files
370b46c refactor(config): add a replay length limit for loading replays
3c6c55b refactor: remove unused and dead code
1d80c2a refactor(config): centralise and derive game constants
3533bf8 docs(comments): replace doc and task references with plain-language comments
20d0a25 chore(settings): update settings for audit
```
