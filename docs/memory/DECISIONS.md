# DECISIONS — why things are the way they are

Append new decisions at the bottom with the next number. Never delete one;
if a decision changes, add a new entry that says which one it replaces.

## D-001 — Stack (2026-11-30)
- **Decision:** Python ≥ 3.12 (`.python-version` pins 3.13), pygame-ce, uv, ruff, mypy `--strict`, pytest, hatchling build, `src/` layout.
- **Why:** pygame-ce is the maintained pygame fork and ships type hints; uv gives reproducible environments with one tool; strict typing and lint keep AI-written code reviewable.

## D-002 — Working model (2026-11-30)
- **Decision:** Codex writes the code, one task per chat; the user reviews and commits. Codex never commits or pushes.
- **Why:** new chats keep context small; review per task keeps the user in control.

## D-003 — Fidelity level (2026-11-30)
- **Decision:** arcade mechanics 1:1, but the documented arcade bugs are fixed (MECHANICS 12). Intentional quirks (cornering, no-up tiles, tunnel slowdown, forced reversals, dot-eating pauses) stay.
- **Why:** the user chose "mechanics only, fix bugs".

## D-004 — Original assets, behaviour names (2026-11-30)
- **Decision:** all art, fonts and sounds are original (generated placeholder theme first); everything visual goes through a swappable theme. Ghosts are named by behaviour: chaser, ambusher, flanker, shy.
- **Why:** the arcade's audiovisual assets are copyrighted; the theme layer keeps game code independent of the look.

## D-005 — Tick rate and speed units (2026-11-30)
- **Decision:** fixed 60 Hz simulation. Speeds are % of 75.75757625 px/s, converted to px per tick (100 % = 1.2626 px/tick).
- **Why:** the arcade runs at about 60.6 Hz; converting from px/s keeps real-time speeds and every timer in seconds correct, at the cost of per-frame step counts differing by about 1 %.

## D-006 — Tile center point (3, 4) (2026-11-30)
- **Decision:** an actor's position is its tile-center point at pixel (8c + 3, 8r + 4); sprites draw at (x − 7, y − 8).
- **Why:** with this center, "turn anywhere inside the current tile" reproduces the Dossier's cornering numbers (3/4 and 4/3 pre/post-turn pixels) without special cases.

## D-007 — Dot-eating speed (2026-11-30)
- **Decision:** the player moves at the table's normal/fright speed and pauses 1 tick per dot, 3 per energizer. The table's "dot-eating" speeds are not applied.
- **Why:** those speeds are the effect of the pauses; applying both would slow him twice.

## D-008 — Random numbers (2026-11-30)
- **Decision:** frightened ghosts use a seeded `GameRng` (Python `random.Random`) re-seeded with a fixed seed at every level start and life lost, instead of the arcade's ROM-based generator.
- **Why:** same behaviour class (deterministic, pattern-friendly) without needing the arcade ROM.

## D-009 — Maze drawn from data (2026-11-30)
- **Decision:** the maze is drawn procedurally from `data/maze_classic.txt` using theme colours; there is no maze image.
- **Why:** one source of truth for layout and collision; themes only choose colours and line style.

## D-010 — Where rule tables live (2026-11-30)
- **Decision:** the level table, schedules and game enums (`GhostId`, `BonusKind`, …) live in `domain` (`domain/levels.py`, `domain/enums.py`); `config` holds plain constants and settings.
- **Why:** `config` may not import `domain`, and the level table needs the domain enums.

## D-011 — Scope (2026-11-30)
- **Decision:** attract/demo mode, intermissions, credits/2-player, cabinet settings and saving the high score are out of scope for now (MECHANICS 13).
- **Why:** the user chose "nothing for now"; they can become new tasks later.

## D-012 — Memory design for Codex (2026-11-30)
- **Decision:** one root `AGENTS.md`; memory in `docs/memory/`; targeted reads through `tools/doc.py`; `tests/test_docs.py` keeps board and specs consistent.
- **Why:** Codex loads AGENTS.md files only along the path from the repo root to where it starts, so nested files would usually be ignored; reading one section at a time saves tokens across many short chats.

## D-013 — Assets inside the package (2026-11-30)
- **Decision:** themes and maze data live in `src/pacman/` and load via `importlib.resources`.
- **Why:** the installed game (wheel) finds them without path guessing.

## D-014 — Maze data details (2026-11-30)
- **Decision:** unreachable areas outside the maze are `#`; tunnel tiles are `T`; house interior `H`; door `-`. The file is validated by `tests/domain/test_maze_data.py` (240 dots, 4 energizers, symmetry, reachability, door, tunnel, no-up tiles).
- **Why:** every tile has exactly one meaning, so the maze model and the view need no special cases.

## D-015 — Fixed-step remainder and timer restart (2026-11-30)
- **Decision:** A capped frame discards excess whole ticks and carries its fractional tick forward. A remainder within `1e-12` ticks of the next boundary counts as a whole tick. Restarting a countdown clears its pause state.
- **Why:** Discarding whole ticks prevents a long frame from creating a backlog. The tolerance keeps float roundoff from delaying a tick. Restart begins a fresh countdown from the requested duration.

## D-016 — Event dispatch and payloads (2026-11-30)
- **Decision:** Dispatch synchronously by concrete event type using a snapshot of subscribers. Unsubscribing removes one registration if present. Use pixel positions for visual cues, points for scoring events, and transition values such as mode, level, lives or score where relevant. `EnergizerEaten` carries a position as a dedicated cue, while `PelletEaten` includes the pellet kind and points.
- **Why:** Exact-type registration gives consumers one route per event and snapshots keep a callback's subscription edits from affecting the current delivery. Pixel positions let views place effects directly.

## D-017 — Gameplay data vs. assets (2026-11-30)
- **Decision:** the arcade's documented gameplay facts (rules, speeds, timers, level table, maze layout, start positions, target tiles) are used exactly as in MECHANICS.md. Only presentation (art, fonts, sound, music, character designs and names) and program code must be original.
- **Why:** a 1:1 gameplay replica is the project goal (D-003). These values are publicly documented game rules, not artwork, and no audiovisual assets or code from the arcade are copied. Clarifies AGENTS rule 4 and ASSETS 1 after T005 was blocked on this point.
- **Owner:** user decision.

## D-018 — App shell capture and undersized windows (2026-11-30)
- **Decision:** Headless capture renders directly to a surface and writes PNG bytes. The test pattern uses seed 0 by default and moves its marker one tile per tick. A window smaller than the native canvas on either axis displays black.
- **Why:** Direct capture avoids video initialization. The marker demonstrates seed and tick handling. A smaller window has no positive integer scale that fits.

## D-019 — Fit startup window after OS resize (2026-11-30)
- **Decision:** If pygame reports a smaller startup surface, request the largest positive whole scale that fits that surface. Suppress the specific forced-resize warning during startup sizing.
- **Why:** The window manager accounts for usable space and decorations. Its returned dimensions let the app choose a smaller pixel-perfect window without platform-specific size estimates.

## D-020 — Maximum display scale (2026-11-30)
- **Decision:** Cap the startup scale and the resized viewport at 5×. Requests above 5× use the cap.
- **Why:** The user chose 5× as the largest supported scale. A smaller window still uses the largest whole scale that fits.

## D-021 — Maze query conventions (2026-11-30)
- **Decision:** Parse errors report zero-based screen coordinates. Pellet iteration yields position and kind in row order. On the configured tunnel row, hidden tiles extend tunnel-marked edges of a screen-width layout.
- **Why:** Screen coordinates match the query API, and custom layouts only gain hidden tiles where they define a compatible tunnel entrance.

## D-022 — Theme selection before the default assets ship (2026-11-30)
- **Decision:** The app loads the selected theme on startup. It allows the diagnostic scene to start if the default theme folder is absent.
- **Why:** T201 introduces theme selection while T202 supplies the default files. A present theme must pass validation before startup.

## D-023 — Placeholder frightened and flashing silhouette (2026-11-30)
- **Decision:** Use one wobbling navy octagon for the shared frightened and flashing clips, with a white outline on alternate flashing frames.
- **Why:** The manifest exposes one animation key per state for all four ghosts.

## D-024 — Animation completion and bitmap text width (2026-11-30)
- **Decision:** A non-looping clip finishes after its last frame has held for the specified tick count and keeps displaying that frame until reset. Bitmap text measures in native pixels and advances one tile for every character, including characters absent from the charset, which render as blank cells.
- **Why:** Each clip frame receives its full display time, and text measurement matches tile placement.

## D-025 — Maze view cache and flash timing (2026-11-30)
- **Decision:** Cache both wall palettes and divide the documented 96 ticks into four 12-tick bright phases and four 12-tick normal phases. Expose a temporary opt-in CLI preview with an original sample maze.
- **Why:** The view can swap cached surfaces on simulation ticks, and the sample exercises the renderer independently of the diagnostic pattern.

## D-026 — Actor reset and tunnel steps (2026-12-01)
- **Decision:** Actor construction and reset take a pixel position. Reset clears the fractional movement remainder. Horizontal steps on the configured tunnel row use `Maze.wrap_x`.
- **Why:** Pixel positions support starts anywhere in a tile. Clearing the remainder makes motion after reset independent of earlier ticks. Subclasses decide passability, and the maze owns the wrap interval.

## D-027 — Player input and pause timing (2026-12-01)
- **Decision:** Apply a buffered reversal at the start of an unpaused tick. An eating pause preserves the fractional movement remainder and input buffer.
- **Why:** Reversal takes effect even on a tick with no whole-pixel step available. Eating pauses suspend movement and resume it with the latest input.

## D-028 — Claude Code replaces Codex (2026-12-08)
- **Decision:** Claude (Claude Code) takes over Codex's role in D-002 and D-012; everything else in those entries stands. Root `AGENTS.md` is renamed `CLAUDE.md` with unchanged rules and session protocol. GitHub access goes through the GitHub MCP server in `.mcp.json`; its token is read from the gitignored `.claude/settings.local.json`. The `pygame-core` skill lives in `.claude/skills/`.
- **Why:** Claude Code loads `CLAUDE.md` natively. Keeping the token out of the repo and out of shell profiles limits it to this project.

## D-029 — Model and effort per task (2026-12-08)
- **Decision:** The main session (Sonnet, medium; `.claude/settings.json`) only routes. Each task runs in `task-light` (Sonnet · medium), `task-standard` (Opus · medium) or `task-heavy` (Opus · high) per the table in CLAUDE.md "Model and effort per task". The session protocol, review summary and rules are unchanged.
- **Why:** A session cannot change its own model or effort, but a subagent's are fixed in its definition. A fresh subagent per task also matches the one-task-per-chat model (D-002).

## D-030 — Intent in core, default play scene (2026-12-08)
- **Decision:** `Intent` lives in `core/intent.py` (added to the ARCHITECTURE package map) because `controls` produces it and `domain` consumes it, and neither may import the other. `KeyboardController` reports the most recently pressed held direction key every tick (joystick-like), keeps a key tapped between two ticks for the next intent, and reports P / Escape / F1 once per press. `uv run pacman` opens `PlayScene`; the diagnostic pattern moved behind `--test-pattern`. Until ghosts exist, `World` builds its `TickContext` with SCATTER mode, no fright and the house exit as the chaser tile.
- **Why:** Respects the layering table without new import permissions; held-key semantics match the arcade joystick while the player's own buffer (T302) handles early turns.

## D-031 — Ghost look-ahead and reversal mechanics (2026-12-08)
- **Decision:** On entering tile T the ghost adopts its earlier plan as the turn for T's center and plans for `N = T + turn` (the direction it leaves T with; equal to MECHANICS 5.1's `d` whenever it does not turn at T). A forced reversal flips the direction immediately at the edge of the newly entered tile and re-plans for the tile it heads back into. `choose_direction` returns `current` when no direction qualifies (dead ends do not occur in the classic maze). Neighbours on the tunnel row wrap with `Maze.wrap_x`. Personalities provide `scatter_target` as an abstract property. `Ghost.speed_pct` returns the level's normal ghost speed until the state machine (T405) adds 5.5 priorities.
- **Why:** Keeps the one-tile-ahead decision consistent when the ghost turns at T; the immediate flip matches "takes effect when the ghost enters its next tile"; a non-reversing fallback honours 5.3.

## D-032 — Ghost factory and ghost ids (2026-12-08)
- **Decision:** `create_ghosts()` lives in `domain/actors/ghosts/factory.py` (added to the ARCHITECTURE package map) and returns a new `dict[GhostId, Ghost]` in `GhostId` order, each ghost at its MECHANICS 1.2 start pose. Ghosts do not store their id yet; the dict key identifies them. Personalities do not override `__init__`.
- **Why:** A separate module avoids the package `__init__` importing its own submodules. Keying by id gives views and events the id without changing the T401 `Ghost` constructor; T405 may move the id onto the ghost if its states need it.

## D-033 — Mode controller tick counting and pause (2026-12-08)
- **Decision:** `ModeController` starts in the first scatter phase; the Nth unpaused `tick()` of a phase lasting N ticks enters the next phase and returns `ModeChanged(new mode)` (level 1: ticks 420, 1620, ...). The 1-tick scatter therefore emits SCATTER and, one tick later, CHASE. Pause is a plain flag (not nested); paused ticks and ticks in the final `None` chase return `None`. `restart(level)` also clears the pause.
- **Why:** Matches the task's switch points exactly; each switch is a separate event so the world can order both forced reversals (5.4). One fright at a time needs no nesting; a new fright simply keeps the timer paused.

## D-034 — Ghosts in the world and the debug overlay (2026-12-08)
- **Decision:** `World` owns a `ModeController` and the `create_ghosts()` dict, temporarily resetting every ghost to `HOUSE_EXIT` facing LEFT. `step` ticks the mode timer first (step 2); a `ModeChanged` requests a reversal on every ghost and is the first event of the tick. Ghosts move after the player in `GhostId` order, each with a freshly built `TickContext` so the flanker sees the chaser's position after its move. World exposes `ghosts` (read-only mapping), `mode` and `ghost_targets()`. `PlayerView` and `GhostView` share a private `_MovementClips` helper (composition). `DebugOverlay` draws a translucent tile grid, a coloured X on each target tile and the mode name on row 35 from column 2; its colours are debug-only constants.
- **Why:** Follows MECHANICS 2.1 order; per-ghost contexts match arcade sequential processing; composition avoids a non-abstract view base class (CONVENTIONS 2.2).

## D-035 — Ghost state interface and start states (2026-12-08)
- **Decision:** `GhostState` (`domain/actors/ghosts/states.py`) has `speed_pct`, `step_pixel` (default: the ghost's maze navigation), `plan` (direction for the next tile, default target-based with no-up tiles unless the state opts out), `target_tile` (default scatter/chase), `release`, `on_mode_change` (default: forced reversal) and the flags `is_waiting`, `is_frightened`, `is_lethal`, `is_edible`, `can_use_door`. The center turn stays mechanical in `Ghost` (replaces ARCHITECTURE 4.3's `on_enter_tile`/`at_center`; diagram updated). `Ghost(start, facing, state=None)` defaults to `Roaming`; states call `change_state`, `navigate_pixel`, `walk_pixel`, `restart_navigation`, `request_reversal`. `WaitingInHouse`/`LeavingHouse`/`EnteringHouse` share a private `_InsideHouse` base: 50 % speed, and a scatter/chase change only sets a per-visit `mode_changed` flag that `LeavingHouse` turns into the exit facing (RIGHT if set, else LEFT). The bounce reverses at y = 140 ± `HOUSE_BOUNCE_PX`; any non-UP facing bounces as DOWN. The exit path moves sideways at the current bounce y, then up. `World` calls `ghost.on_mode_change()` on `ModeChanged` and, until T406, releases the first waiting ghost (GhostId order) every `4 * TICK_RATE` ticks in tick step 4. Frightened/Eyes/EnteringHouse are stubs with final speeds and flags.
- **Why:** Lets T407/T408 swap `plan`/`step_pixel` without touching the look-ahead machinery; per-visit memory lives where 9.6 scopes it (inside the house).

## D-036 — Ghost house owns the waiting set; pellet tick vs idle tick (2026-12-08)
- **Decision:** `GhostHouse(level)` (`domain/ghost_house.py`) keeps its own waiting list (release order ambusher, flanker, shy), personal counters, an optional global counter (`None` = off) and the idle timer; every call returns the ghost ids to release and the world calls `ghost.release()` on them. Per PLAYING tick the world calls `on_pellet_eaten()` if a pellet was eaten that tick, else `tick()`, so the idle timer equals the ticks since the last pellet. Limits already reached release at once and cascade to the next ghost; `GhostHouse(level)` releases them on its first call, `restart_level` returns them. `on_life_lost()` re-adds all three, starts the global counter at 0 and keeps the idle timer (9.5 lists only pellets as a reset). Added `admit(ghost)` for revived ghosts (9.1, used by T408); it raises for the chaser. The global counter releases on equality only for waiting ghosts and switches off at 32 regardless (12), after which personal counters resume at once.
- **Why:** A self-contained house is testable without ghosts and lets T408 return revived ghosts under the same rules; the either/or call keeps the idle count exact without a flag.

## D-037 — Fright controller, state hooks and the RNG in the tick context (2026-12-08)
- **Decision:** `FrightController(level)` (`domain/fright.py`) counts `fright_ticks` down from `start()` (the energizer tick's step 3); `tick()` in step 2 returns `FrightFlashing` when `flashes × 14` ticks remain and `FrightEnded` at 0, so the fright covers exactly `fright_ticks` following ticks. `start()` restarts with the full duration (`FrightStarted` again) and returns `None` on levels without a fright. `shows_alternate_look`: each 14-tick flash shows the alternate look for its first 7 ticks, then the normal look. `reset(level)` stops a fright (for P5's level/life flow). World step 2 ticks the mode timer (paused during a fright) and then the fright timer, so the mode timer resumes the tick after `FrightEnded`. On an energizer the world calls `ghost.on_energizer(frightens)` on every ghost: Roaming reverses and, if `frightens`, becomes `Frightened`; house states set a per-visit `frightened` flag (no reversal, not a 9.6 mode change; a ghost leaving while frightened exits as `Frightened`); `Frightened`, `Eyes` and `EnteringHouse` ignore it (spec: only scatter/chase ghosts reverse). `FrightEnded` calls `ghost.on_fright_end()` (Frightened → Roaming without reversal; house flag cleared) and `ModeController.resume()`. `TickContext` gains `rng: GameRng`; `World(maze, level, rng=None)` defaults to `GameRng(RNG_SEED)` and re-seeds it on construction. `navigation.choose_random_direction` draws once per decision. `GhostView(ghost_id, ghost, theme, fright)` draws `ghost.frightened` / `ghost.flashing` for frightened ghosts (inside the house too) and ticks those clips every tick.
- **Why:** Keeps the fright a self-contained, testable timer like `ModeController` and `GhostHouse`; the state hooks keep fright behaviour polymorphic; the shared RNG reaches `Frightened.plan` without the state holding a reference to `World`.

## D-038 — Eaten ghosts: eyes, house entry and revival (2026-12-08)
- **Decision:** `Ghost.eat()` (raises `ValueError` unless `is_edible`) switches to `Eyes` and keeps the turn already chosen for the current tile; the next tile is re-planned toward (13, 14) on the next pixel (the initial plan now starts from the stored turn, which equals the facing for new/reset ghosts). `Eyes` switch to `EnteringHouse` when on row 14 at x = 111 (checked before and after each pixel, so eyes eaten on that spot go straight down). `EnteringHouse` walks down to y = 140, then sideways to `ghost.house_slot`, and calls `ghost.revive(mode_changed)`, which always gives `WaitingInHouse` (not frightened). `house_slot` is a `Ghost` constructor argument (default center) set by the factory, so personalities still override only their targets (ARCHITECTURE 4.2). World step 5 records ghosts that become waiting during their move and passes them to `GhostHouse.admit`, releasing what it returns; `admit(CHASER)` now returns `(CHASER,)` instead of raising (amends D-036), so the chaser leaves at once (one tick after reviving). `EnteringHouse` moves at eyes speed: MECHANICS 5.5 picks the first matching rule and the ghost is still eyes until it revives (amends D-035's 50 % stub).
- **Why:** Keeps the revival rules in the house (9.1 refers to 9.3–9.5) and avoids personality checks; keeping the current turn avoids walking into a wall when eaten before a tile center.

## D-039 — Elroy as polymorphic ghost hooks (2026-12-08)
- **Decision:** `Ghost` gets default Elroy hooks: `elroy_level(ctx)` returns 0, `suspend_elroy()`/`resume_elroy()` do nothing, `mode_target` returns the scatter target only when the mode is scatter and `elroy_level` is 0, and `roaming_speed_pct(ctx)` maps stage 2/1/0 to the level's Elroy 2/Elroy 1/ghost speed. `Roaming.speed_pct` checks the tunnel first, then calls `roaming_speed_pct` (5.5 rules 3, 5, 6; frightened, house and eyes states never reach it). `ChaserGhost` overrides `elroy_level` (stage 2 at `pellets_remaining <= elroy2_dots`, 1 at `<= elroy1_dots`, 0 while suspended), `suspend_elroy`, `resume_elroy` and exposes `elroy_suspended`. `World.suspend_elroy()` calls the hook on every ghost; `World.__release` calls `resume_elroy()` on every ghost when the house releases the shy ghost (it then starts leaving). P5 calls `world.suspend_elroy()` on life lost; a new level must also resume (2.2).
- **Why:** ARCHITECTURE 4.2 lets the chaser override its Elroy hooks; default no-ops keep the world free of type checks, and the stage is derived each tick from the context, so it resumes "based on pellets remaining" without extra state.

## D-040 — Collision resolver and the ghost combo (2026-12-08)
- **Decision:** `domain/collision.py` has `touches(player_before, player_now, ghost_before, ghost_now)` (same tile after movement, or swapped tiles: MECHANICS 10, 12) and `CollisionResolver.resolve(player, player_before, ghosts, ghosts_before)`. World records the player's and ghosts' tiles after step 2 (start of movement) and resolves in step 6. In personality order: waiting ghosts are skipped; `state.is_edible` → `GhostEaten(ghost, points, position before eating)` then `ghost.eat()`; else `state.is_lethal` → `PlayerDied(player.position)` and stop; else (eyes, entering) nothing. `LeavingHouse` keeps its flags (lethal, or edible when frightened): MECHANICS 10 does not list it, and the arcade tests leaving ghosts like roaming ones. The resolver owns the per-energizer combo (`on_energizer()`, called by World when the fright starts; points from `GHOST_POINTS`, capped at the 4th value) so `GhostEaten.points` is right now; T502's `ScoreKeeper` adds those points to the score. World keeps stepping after `PlayerDied`; P5 `GameFlow` stops it.
- **Why:** The event needs its points at creation, and the combo is a count of collisions; keeping it next to the resolution avoids a second counter in T502.

## D-041 — Eyes look moved from T506 into T501 feedback (2026-12-08)
- **Decision:** `GhostState.is_eyes` (True for `Eyes` and `EnteringHouse`) exposed as `Ghost.is_eyes`; `GhostView` draws the per-direction `ghost.eyes.<dir>` clip before the fright and move clips. T506's "eyes animation for eaten ghosts" is therefore already done; T506 keeps the death, level-clear and fright-sync visuals.
- **Why:** With T501 eating ghosts in play, eaten ghosts were drawn with their normal sprite, which the user reported as a bug. A state flag keeps the view free of type checks.

## D-042 — ScoreKeeper scores events polymorphically (2026-12-08)
- **Decision:** `DomainEvent.awarded_points` returns 0; `PelletEaten`, `GhostEaten` and `BonusEaten` override it with their `points` field (a base property named `points` clashes with the dataclass field). `ScoreKeeper.award(events)` adds the sum, updates the session high score and returns `ExtraLifeAwarded(lives)` the first time a game's score reaches 10,000. `lives` counts the life in play (starts at 3); `lose_life()` returns the lives left and raises at 0; `new_game()` resets score, lives and the extra-life flag but keeps the high score; `ScoreKeeper(high_score)` seeds a session. `World(maze, level, rng, scores=None)` creates or receives the keeper (so GameFlow can carry it across levels) and awards all of the tick's events once, after collisions; `world.score` delegates to it.
- **Why:** No type switching on events (CONVENTIONS), and the bonus item (T503) scores just by emitting `BonusEaten`.

## D-043 — BonusItem owns spawn, lifetime, pickup and the points display (2026-12-08)
- **Decision:** `domain/bonus.py` `BonusItem(level)`: `on_pellets_eaten(eaten, rng)` returns `BonusSpawned` the first time the level's eaten count equals 70 or 170 (each once per level, so the 170 spawn still comes after a death) and draws the lifetime `540 + rng.randrange(60)` from the world's `GameRng`. `tick(player_tile)` returns `BonusEaten` when the player is on (13, 20), else counts down and returns `BonusExpired` at 0. After a pickup `shown_points` holds the points for `BONUS_POINTS_DISPLAY_TICKS` (120, est.). `remove()` clears item and points silently (death, level end); `reset(level)` also re-arms both spawns. World step 7 (MECHANICS 2.1) runs `tick` first, then the spawn check on pellet ticks, so the lifetime counts from the tick after the spawn; events go before scoring so `BonusEaten` scores itself (D-042). `world.bonus` exposes it for GameFlow (T504) and `BonusView`.
- **Why:** The points display is tick-timed gameplay presentation; keeping its timer in the domain keeps it deterministic and lets the view only read state.

## D-044 — Game flow phases as states; World restarts in place (2026-12-08)
- **Decision:** `GamePhase` (ABC) and its states `Ready`, `Playing`, `GhostEatenFreeze`, `Dying`, `LevelClear`, `GameOver` live in `domain/game_phases.py`; `GameFlow` (`domain/game_flow.py`) only owns the `World` and the active phase (ARCHITECTURE 1 tree updated: keeps both modules under ~300 lines). `phase.tick(world, intent, events)` returns the next tick's phase; timed phases count ticks and switch on their last one, so each lasts exactly its MECHANICS 2.2 ticks. Phases expose `kind` (`GamePhaseKind`) and view flags `player_visible`, `ghosts_visible`, `moves_actors`, `is_player_dying`, `is_maze_flashing`, `eaten_ghosts`, `is_finished`. Ready (new game) hides the actors for its first 120 ticks; LevelClear hides the ghosts while the maze flashes (arcade presentation). Playing checks, in order: maze cleared → `LevelCleared(level)` + LevelClear; player caught → Dying; ghosts eaten → GhostEatenFreeze. The bonus item is removed when Dying or LevelClear starts. Dying calls `scores.lose_life()` at its end: 0 left → `GameOver(score)` event + GameOver phase, else `world.restart_life()` + Ready(120). LevelClear ends with `world.start_level(n + 1)` + Ready(120). `GameFlow.new_game()` resets the score keeper and starts level 1.
- **World:** `restart_life()` and `start_level(level)` reset in place (views keep their references): player and ghosts to their start poses (`factory.reset_ghosts`, spawn table shared with `create_ghosts`), mode schedule restart, fright reset, RNG re-seed; life → `house.on_life_lost()`, `suspend_elroy()`, `bonus.remove()`; level → pellets refilled, level spec, `resume_elroy()`, `house.restart_level()` (released ghosts leave at once), `bonus.reset()`. `level_number` is unbounded. `CollisionResolver` exposes `last_eaten`/`caught_player` so World offers typed `eaten_ghosts`/`is_player_caught` without isinstance checks. Eating the last pellet scores and ends the tick (steps 4–7 skipped: no ghost move, no collision); a caught player skips step 7 (no bonus pickup or timer).
- **Why:** State pattern per ARCHITECTURE 4.4; in-place resets keep PlayScene's views valid; ending the tick on the last pellet follows "everything freezes" and avoids publishing a `PlayerDied` for a level that is already cleared (open question in STATE).

## D-045 — SoundManager polls state for loops, listens to events for one-shots (2026-12-08)
- **Decision:** `SoundManager` (audio/) subscribes to `PelletEaten` (dots only: alternating `munch_a`/`munch_b`), `EnergizerEaten`, `GhostEaten`, `BonusEaten`, `ExtraLifeAwarded`, `PlayerDied`. `update()` (once per tick) plays `game_start` when a new-game READY phase object appears and picks the background loop from the flow: only in PLAYING/GHOST_EATEN; eyes (any ghost `is_eyes`) > fright (`world.fright.is_active`) > `siren_N`. Siren thresholds (est.) by pellets remaining: <=160 level 2, <=100 level 3, <=60 level 4, <=20 level 5, else 1 (`SIREN_LEVEL_LIMITS`, not in MECHANICS: audio only). Mute = volume 0 (`Intent.mute_toggle`, key M). `PygameSoundPlayer` is a no-op for sounds the theme did not load (no mixer). Settings (T702) do not exist yet: the volume is a constructor argument, default 1.0.
- **Why:** The domain has no fright-over/eyes-over events precise enough for loops; polling the read-only state is simpler and cannot drift.

## D-046 — Settings are saved only for F11 fullscreen; bindings are key-name strings (2026-12-08)
- **Decision:** `Settings` holds key names (`pygame.key.key_code` spelling) per action (up/down/left/right/pause/mute) so `config` stays pygame-free; invalid names fall back to defaults. The file is written only when F11 toggles fullscreen, so CLI overrides never persist; volume, theme and bindings are edited by hand in the JSON. ESC, F1, F2 and F11 are fixed keys.
- **Why:** No settings UI is in scope; saving CLI overrides would surprise users.

## D-047 — Replay lives in the domain; the hash covers observable game state (2026-12-08)
- **Decision:** `domain/replay.py` (added to the ARCHITECTURE 3 package map): `InputRecorder(seed)` collects one `Intent` per tick into a frozen `Recording(seed, intents)`; `InputReplayer(recording).replay(maze)` runs a fresh `GameFlow(maze, GameRng(seed))`; `feed(flow, intents)` continues a game. `world_state_hash(flow)` is SHA-256 over a canonical text of phase kind and elapsed ticks, level, mode, score keeper, player pose, fright and bonus timers, each ghost's pose, state class, planned direction and reversal flag, and the remaining pellets. Ghost-house counters are not exposed by `World` and are left out (their effect shows in ghost states). The golden test's script is a `Random(0)` direction every 20 ticks (test code only), chosen so the run includes deaths, fright and a bonus; ARCHITECTURE 7 documents how to update the hash.
- **Why:** The replayer needs `GameFlow`, so it cannot live in `core`; hashing read-only properties needs no new domain API.

## D-048 — Fidelity audit: doc-driven table tests and the flash constant's name (2026-12-08)
- **Decision:** `docs/memory/FIDELITY_AUDIT.md` maps every MECHANICS section to its tests and lists the (est.) values for play-test review and the remaining deviations. Tests now read the MECHANICS 3.1, 3.2 and 14 tables directly and compare every row with `domain/levels.py` / `config/constants.py`, so a doc or data edit that drifts fails the gate. MECHANICS 14 renames `FRIGHT_FLASH_PERIOD_TICKS` to `FRIGHT_FLASH_TICKS_PER_FLASH`, the name in the user-supplied `config/constants.py` (value 14 unchanged). No (est.) value was changed: the play-test review is pending.
- **Why:** Sampled rows could hide a typo in the other levels; the user-supplied data wins over the doc's constant name (hard rule 10).

## D-049 — (est.) values kept; presentation (est.) values in MECHANICS 14; last pellet ends the tick (2026-12-08)
- **Decision:** After play-testing, the user kept every (est.) value in MECHANICS 14 and the (est.) rule "bonus removed on death" unchanged (no number changed). `SIREN_LEVEL_LIMITS` (audio) and `PROMPT_BLINK_TICKS` (title) are now listed in a second MECHANICS 14 table for presentation-only values that live next to their code; this replaces D-045's "not in MECHANICS" and a test checks the table against the modules. D-044's ordering stays: eating the last pellet ends the tick before any ghost move or collision, so the level clears (no behaviour change; golden replay hash unchanged).
- **Why:** Hard rule 1 says every invented number goes into MECHANICS 14, which already lists rendering-only blink rates, so one registry is the consistent choice. For the last pellet, the arcade freezes everything the moment the maze is cleared, and ROM-derived reimplementations check "all dots eaten" right after the player's move, before the ghost moves and collision tests; it also avoids a `PlayerDied` for a cleared level.

## D-050 — Scoped exception: local gitignored maze-art theme (2026-12-08)
- **Decision:** The user explicitly allows a 1:1 recreation of the maze wall artwork from their own reference screenshot, as a local theme only. Limits: maze wall artwork only (no sprites, sounds, fonts, logos); lives in `src/pacman/assets/themes/original/` (exactly that folder is gitignored; hatchling skips it, verified with `uv build`); never committed, never packaged in the wheel, never in screenshots under `docs/`, never needed by tests. `tools/make_original_theme.py` is tracked but holds no image data: it reads the reference from a path argument at run time and keeps only wall-coloured pixels. `ThemeLoader.load(name)` uses the single themes folder (no separate local root); an optional `maze.png` becomes `Theme.maze_image` and `MazeView` draws it instead of generated outlines. A missing non-default theme falls back to the default with a logged warning. Hard rule 4 / ASSETS 1 otherwise stand.
- **Why:** The user owns the reference and wants a faithful local look; keeping it out of git, the package and the tests leaves the committed project original.

## D-051 — Placeholder theme ships its own generated maze.png (2026-12-08)
- **Decision:** The packaged placeholder theme has a `maze.png` generated by `tools/make_placeholder_theme.py` from the original wall style via `rendering.maze_view.render_wall_art(maze, color)`, which stays the single source: `MazeView` uses it as the fallback for themes without `maze.png`. Tests assert the packaged PNG equals the generator output and renders identically to the code path. Nothing in it derives from the reference image (D-050 limits stand).
- **Why:** Every theme now draws walls the same way (from `maze.png`) while the placeholder remains original and reproducible.

## D-052 — Scoped exception extended: sprites from one source, local `original` theme only (2026-12-08)
- **Decision:** Extends D-050 (T708). The user explicitly wants the gitignored local `original` theme to use the sprite artwork from the spriters-resource.com sheet (asset 52631) 1:1, plus a correct ghost-house door line. Limits unchanged: only the gitignored `src/pacman/assets/themes/original/` folder holds art; nothing derived from the source is tracked, packaged in the wheel, shown in `docs/` or needed by tests; sounds, fonts and logos stay out of scope; the build script holds no image data and reads the source from a path argument. The site blocks automated downloads (Cloudflare challenge, HTTP 403), so the user saved the sheet locally and `tools/make_original_theme.py` reads it from a path argument. The sprite sheet is the source's own 16 px grid (region x 456.., 14 columns), black made transparent; the manifest maps every animation key to source cells. Theme manifests gain an optional `door_offset_y` (0..6, default 0): the original wall art draws the house door 2 px lower than the default bar (tile centre minus 1), so its manifest sets 2; the placeholder and its tests are unchanged.
- **Why:** The user owns the call for their local copy; the committed project stays original.

## D-053 — Optional theme keys: score popup sprites and a full-circle player frame (2026-12-08)
- **Decision:** T708 feedback. The manifest gains an optional `points` object: score value (`"200"`..`"1600"`, `"100"`..`"5000"`) to `[x, y, w, h]` pixel rect on the sprite sheet (popup sprites are not 16 px cells). `rendering/points_popup.py` `PointsPopup` draws the sprite centred on the eaten ghost / bonus position and falls back to the bitmap-font text when a value has no rect (older themes). An optional `player.round` animation (one frame) is the full circle; `PlayerView.update_ready(ready)` shows it in READY until the player first moves, else the movement clip (also when the key is missing). The placeholder's popups and round frame are generated by `tools/make_placeholder_theme.py` with its own glyphs (sheet gains two frame rows; a test compares the packaged sheet with the generator). The local `original` theme takes both from the source sheet (rects and cell (2, 0) are layout constants in `tools/make_original_theme.py`, no image data). The lives icon is unchanged.

## D-054 — Optional theme key `pellets`: dot size/offset and energizer row widths (2026-12-08)
- **Decision:** T708 feedback. The manifest gains an optional `pellets` object (`PelletStyle`): `dot_size` (default 2), `dot_offset` `[x, y]` inside the 8 px tile (default `[3, 3]`) and `energizer_rows`, the pixel width of each row top to bottom, centred in the tile (default none: the generated radius 4 circle). `PelletView` applies it; eating logic stays tile based. `tools/make_original_theme.py` measures the three values from the source maze (no image data in the script): dot 2x2 at (3, 3), energizer rows 4, 6, 8, 8, 8, 8, 6, 4.
- **Why:** The source energizer is a full 8x8 block, not our smaller circle; the dot position already matched (measured, centred in its 16 px corridor). The placeholder keeps its own circle and its centring is covered by a pixel-measuring test.
- **Amendment (T708 feedback 3):** pellet pictures now live on the theme's `sprites.png`. Optional manifest key `pellet_sprites` with `dot` and `energizer` entries, each `{"rect": [x, y, w, h], "offset": [x, y]}`: the picture on the sheet (up to 8x8) and where it is drawn inside the tile (default `[0, 0]`; offset must keep it inside the tile). `PelletView` uses a sprite when its entry exists, else the numeric `pellets` style, else the code defaults, so older themes keep working; `pellets` is kept as that fallback. The packaged placeholder draws its dot and energizer into an extra bottom sheet row (`make_placeholder_theme.draw_pellets`); the local `original` build copies the source pixels into an extra 16 px row (`cut_pellets`) and no longer writes `pellets`. The energizer blink stays in code (`ENERGIZER_BLINK_TICKS`): a theme cannot change the rate.
- **Amendment 2 (T708 feedback 4):** the dot cell on the sheet is a whole 8x8 tile cell like the energizer's (`rect` 8x8, `offset` `[0, 0]`), with the 2x2 dot drawn in its middle (pixels 3..4); transparent pixels stay transparent. Rendering is pixel-identical to before. Both generators (`draw_pellets`, `cut_pellets`) write it; the two cells do not overlap.

## D-055 — Original sheet keeps only manifest-referenced pixels (2026-12-08)
- **Decision:** Amends D-052/D-054 (T708 feedback 5). `tools/make_original_theme.py` computes `used_rects(manifest)` (every animation frame cell, `points`, `pellet_sprites` rects) and `blank_unused` makes all other sheet pixels fully transparent before saving `sprites.png`. Rect positions are unchanged (no repacking), so the manifest and tests keep working. Unit-tested on a synthetic manifest; no source-derived data is tracked. The placeholder sheet is untouched.

## D-056 — Original theme: font from the same source, zip build, optional `font.blocks` (2026-12-08)
- **Decision:** Extends D-050/D-052/D-055 (T709). The local, gitignored `original` theme also takes the arcade font sheet (7 colour blocks of 3 glyph rows plus a logo row; 16 columns of 8 x 8 cells). `uv run python -m tools.make_original_theme SOURCE.zip` (or a folder) reads `sprites.png` and `font.png`, builds into a temp folder next to the target and replaces the theme folder only on success; a bad zip, missing member or too-small image exits with a message and leaves the old theme. Limits unchanged: only the gitignored folder holds art; nothing derived is tracked, packaged, in `docs/` or needed by tests (tests use synthetic images); sounds and logos stay out of scope; the tool holds no image data. The logo row and every cell of a character the game never draws (all but A-Z, 0-9, `! / -`) are blanked; `.`, `:`, space and `(c)`-like cells are blank.
- **Manifest:** optional `font.blocks`: `{"#RRGGBB": first glyph row}`. `BitmapFont.draw` with exactly such a colour copies that block untinted; any other colour tints the first block as before (placeholder: no blocks, unchanged). The charset lists cells in row-major order on the 16-column sheet; control characters (`\x01`..) fill unused cells. Theme colours `text` = first block (#E0DDFF), `text_accent` = last block (yellow, READY!/PAUSED/title). Characters without a cell draw blank and log one warning per character.


## D-057 — Title introduction from an optional `attract` manifest section (T710, 2026-12-08)
- **Decision:** Optional manifest key `attract`: `header` and `ghosts[]` of `{animation, color, lines: [[name, nickname], ...]}`; the lines list is the display order of the languages (the manifest decides which is first). Names and nicknames live only in the theme: the packaged placeholder uses behaviour names with short descriptive nicknames, and the gitignored `original` theme gets the arcade strings (romanised Japanese, then English; colours from the font blocks red/pink/cyan/orange) written by `tools/make_original_theme.py`. This extends D-050/D-052/D-056 to strings for the local theme only; tracked tests use synthetic data. Themes without `attract` keep the plain `PAC-MAN` title. Sequence (est. timings, `ATTRACT_*` in `title_scene.py`): header, then per ghost sprite, name, nickname in language 1; after the last ghost language 2 replaces the text ghost by ghost; then PRESS ENTER. Enter starts at any moment (amendment 6 was reversed by D-059 amendment 3). The arcade shows each ghost's names together in one pass; the literal reading was implemented. `2UP` is a static label on the title only (amendment 6; single player); the title also shows the `1UP` (static, amendment 8).

## D-057 amendment — attract line layout (T710 feedback, 2026-12-08)
Manifest `attract` names and nicknames are plain text (no quotes/slashes). `TitleScene` draws `NAME` + dashes + `"NICKNAME"` so the closing quote always sits in the column of the header's last `M` (dashes >= 1). `"` joins the required font charset (original font: its quote cell; placeholder: own glyph). Header on row 6, names from column 5, sprite column 2.

## D-057 amendment 2 — 00 and pellet legend (T710 feedback 2, 2026-12-08)
The title shows `00` under 1UP like the HUD. After the ghost introduction the scene draws a pellet legend (dot and energizer via `PelletView` on a two-pellet `PelletField`, points from `DOT_POINTS`/`ENERGIZER_POINTS`) at `legend_tick`; the unit text is `pts` when the font charset maps lowercase p, t, s (original font cells), else `PTS`. The attract prompt moved to row 30. Presentation only, no MECHANICS change.

## D-057 amendment 3 — list under 2UP (T710 feedback 3, 2026-12-08)
The header starts where the A of NICKNAME falls in the P column of `2UP` (`hud_view.TWO_UP_COL` + 2); sprites, names, dashes and the pellet legend move by the same shift (3 for the arcade header). Dash counts stay (the quote column and the name column move together).

## D-057 amendment 4 — leading dash, English layout, centred legend (T710 feedback 4, 2026-12-08)
Every name gets a leading `-` drawn by the scene at the old name column (5 + shift), so the name moves one tile right and the sprite-to-text gap stays one tile; the dash count shrinks by one so the closing quote stays under the header's last M. Language 0 (original) keeps `-NAME---"NICK"`; later languages use spaces instead of dashes and put the first nickname letter in the column of the header's last word (the N of NICKNAME), the opening quote one tile left of it (`attract_space_count`, at least one space). The legend no longer shifts: pellet, number and unit (cols 10, 12, 15; eight tiles) are centred on the 28-tile screen (supersedes the legend shift in amendment 3).


## D-057 amendment 5 — name column under H, sprites and rows (T710 feedback 5, 2026-12-08)
- Names start under the header's first H for both languages; only later (English) languages carry the leading `-`, under the C. Dash count is recomputed so the closing quote stays under M. Sprites at `_ATTRACT_SPRITE_COL` 1 (+ shift), first ghost row 9 (`_ATTRACT_FIRST_ROW`); legend stays at rows 24/26 (gap to the last ghost row 18 stays ample).

## D-057 amendment 6 — top rows, no 2UP in play, Enter waits for the prompt (T710 feedback 6, 2026-12-08)
- The title draws 1UP / HIGH SCORE / 2UP and the score row on the HUD's rows 0 and 1 (`hud_view` `LABEL_ROW`, `VALUE_ROW` and the column constants are public and shared); the CHARACTER / NICKNAME block did not move (header row 7), so the gap grows from 2 to 5 empty rows.
- `2UP` is drawn by the title only; `HudView` never draws it (`TWO_UP_COL` stays shared for alignment). Supersedes the HUD part of D-057.
- (Reversed by D-059 amendment 3.) Enter was ignored until `prompt_tick`; without `attract` `prompt_tick` was 0.

## D-057 amendment 7 — intro block one tile up (T710 feedback 7, 2026-12-08)
- Header row 7 to 6, first ghost row 9 to 8 (rows 8/11/14/17), legend rows 24/26 to 23/25; gap below the score rows is 4 empty rows (2 to 5). PRESS ENTER stays at row 30 (it is not part of the block; the legend gap grows by one). One constant plus the block offset per further step.

## D-057 amendment 8 — static 1UP on the title (T710 feedback 8, 2026-12-08)
- The title draws `1UP` always visible; only the in-game HUD blinks it (`ONE_UP_BLINK_TICKS`, all game phases). Supersedes "the title also shows the blinking 1UP" in D-057.

## D-058 — GAME OVER in red, pixel-centred message text (T505 feedback, 2026-12-08)
- Optional colour `colors.text_red` (the manifest accepts extra colour keys; `HudView` falls back to `text_accent`). Original build: the `#FF0000` font block (index 1), drawn untinted. Placeholder: `#F0504B` (our own value, `make_placeholder_theme.py`). Only GAME OVER uses it.
- Row-20 messages are centred on the pixel x = 112 via new `BitmapFont.draw_at` (GAME OVER has 9 cells, so tile alignment was 4 px right of centre). Free corridor between the wall pillars: placeholder x 71..152 (82 px), original 68..155 (88 px), both centred on 112. GAME OVER originally kept ONE blank tile between words (superseded by amendment 1): ink margin 6 px per side placeholder, 8-10 px original. READY! was already centred.

- Amendment 1 (T505 feedback 3): the user wants two blank tiles (`"GAME  OVER"`), so the text is 80 px wide. The margin requirement drops from 4 px to the measured 1 px minimum: placeholder walls 70/153, ink 73..149, margins 2 left / 3 right, centre off by 1 px (inside the 2 px sum tolerance); original walls 67/156, ink 73..151, margins 5 / 4, off by 1. Font and maze unchanged. Test `test_game_over_fits_between_the_walls...` now requires >= 1 px each side and centring within 1 px; the word gap stays >= 8 px (it is 16 px).

## D-059 — title energizer chase (T711, 2026-12-08)
- `AttractChase` (presentation only, no World) runs on the start screen from the legend tick, only when the theme has `attract`. It uses row 27 (sprite centre y 220, covering rows 26.5-28.5): free between the legend (rows 23-25) and PRESS ENTER (row 30). Run: player and four ghosts go left, he eats the energizer at col 4, frightened ghosts flee right at half speed and are eaten with `GHOST_POINTS`; play freezes while the points show; loop after a pause. All values are (est.) constants in the module (FIDELITY_AUDIT). No fright flashing.

## D-057 amendment 10 / D-059 amendment 2 — names switch one by one, header one tile up (T711 feedback 3, 2026-12-08)
- In `NAMES_SECOND` the four rows switch to the second language one at a time (chaser, ambusher, flanker, shy), name and nickname together, `ATTRACT_REPLACE_STEP_TICKS` 90 apart (the old value, first row at stage tick 0); the legend stays hidden until `ATTRACT_LEGEND_DELAY_TICKS` after the last switch (`TitleScene.names_second_ticks`, `second_language_shown(ghost)`). This supersedes "all four rows switch at once" in amendment 9; the constant is back.
- Header row 5 (was 6), ghost rows 7/10/13/16; legend (23/25), chase row 20 and prompt (30) unchanged. Gaps in pixels: labels to header 24, last ghost sprite (ends 140) to chase sprites (156) 16, chase (ends 172) to legend (184) 12.

## D-057 amendment 9 / D-059 amendment — title timeline and chase row (T711 feedback 2, 2026-12-08)
- Order (`TitleStage` in `title_scene.py`): names in the first language ghost by ghost; pellet legend; chase once; all four rows switch at once to the second language (English) and the legend hides; legend again after `ATTRACT_LEGEND_DELAY_TICKS`; chase again after `ATTRACT_CHASE_DELAY_TICKS`; PRESS ENTER. (Reversed by D-059 amendment 3: Enter starts at any stage.) Replaces the old language-by-language replacement, `prompt_tick`, `legend_tick` and the looping chase. Constants `ATTRACT_LANGUAGE_PAUSE_TICKS`, `ATTRACT_REPLACE_STEP_TICKS`, `ATTRACT_END_PAUSE_TICKS` are gone.
- The chase moved to `CHASE_ROW` 20 (sprite pixels 156..172): 8 px clear of the last list sprite (ends at pixel 148) and 12 px of the legend (row 23 = pixel 184). It is drawn only in the chase stages. `AttractChase` plays once: after the player has left and `CHASE_END_PAUSE_TICKS` it is `finished`; `reset()` rewinds it (the scene calls it when the second chase stage starts).
- Only the first two manifest languages are used (a ghost with one language keeps it). After PROMPT nothing animates except the prompt blink and the pellet blinks; to loop, re-enter `NAMES_FIRST` (one change in `_NEXT_STAGE`, `PROMPT` to `NAMES_FIRST`, plus resetting the clock).

## D-059 amendment 3 — Enter starts at any moment again (T711 feedback 4, 2026-12-08)
- By user request the Enter gate (D-057 amendment 6) is removed: Enter and Keypad Enter start the game in every `TitleStage` and for themes without `attract`. The `PRESS ENTER` prompt still appears only at the `PROMPT` stage at the end of the timeline (arcade-style intro; timeline, layout and prompt timing unchanged); it just no longer gates the key.

## D-060 — Local original theme also uses the user's own sounds (T712, 2026-12-08)
- Widens D-050 (which left sounds out of scope): by explicit user request the gitignored `src/pacman/assets/themes/original/` folder may hold sounds converted from the user's own 16 mp3 files (folder given as an argument; the user wrote `~/Documents/sounds`, the files were in `~/Downloads/sounds`). Same limits: nothing derived is committed, packaged, put under `docs/` or needed by tests; `tools/make_original_sounds.py` holds no audio data and needs `ffmpeg`.
- Mapping (file number -> key): 02 start music -> `game_start`; 03 first and second blip -> `munch_a`/`munch_b` (judgement: the alternating dot-eating blips); 05 -> `extra_life`; 06 normal move -> `siren_1`, 07-10 spurt #1-#4 -> `siren_2`..`siren_5`; 11 -> `bonus_eaten`; 12 turn to blue -> `fright_loop`; 13 -> `ghost_eaten`; 14 -> `eyes_loop`; 15 fail -> `death`.
- Missing: key `energizer` (no matching file; the placeholder stays). Files with no key: 01 credit (no coin/credit in scope), 04 corner munch (no key), 16 coffee break (no intermission).
- Conversion: ffmpeg decode to mono 44.1 kHz 16-bit WAV, leading/trailing silence trimmed (threshold 100/32768), peak scaled to 12000 (about -8.7 dB, the placeholder peak). Loops are the trimmed clips; their seams are near-continuous but not crossfaded. `game_start` is 4.2 s (placeholder 2.1 s), so it can outlast the READY phase.
- `tools.make_original_theme` still copies the placeholder sounds; run `tools.make_original_sounds` after it.

## D-061 — Main menu and Escape flow (T713, 2026-12-08)
- The default start scene is `MenuScene` (PAC MAN, MADE BY CAS DOORN in capitals because the theme font has no lowercase; Start, Settings, Replay, Leave game). Keys Up/Down/Enter/Space and the mouse (hover selects, left click presses); highlight uses `text_accent`, frame `wall`; no new art.
- Flow: menu -Start-> title -Enter-> game; Escape: game -> title -> menu -> nothing. `Scene.escape_quits` removed; only the Leave button (`App._quit_requested`) or the window close quits. Dev scenes (test pattern, maze preview) no longer close on Escape.
- Interim for Settings/Replay: enabled buttons open `ComingSoonScene` (Escape returns). App keeps `MenuScreen -> factory(theme)` so T714/T715 call `set_screen_factory` without touching the menu.
- App converts mouse `pos` from window to logical pixels before forwarding; scenes see logical coordinates only.

## D-062 — Settings screen and injected starting lives (T714, 2026-12-08)
- `Settings.starting_lives` (1 to 5, `MIN/MAX_STARTING_LIVES` in config/settings, default `STARTING_LIVES`; invalid values fall back with a warning). `ScoreKeeper(high_score, starting_lives)` keeps it for later games; `new_game(starting_lives=None)` may replace it; below 1 is a ValueError. `GameFlow(..., *, starting_lives=None)` passes it on; `Recording.starting_lives` (default 3 for old data) and `InputRecorder(seed, starting_lives)` let T715 replay it. constants.py untouched; default play and the golden hash are unchanged.
- `SettingsScene` (scenes/settings_scene.py): one `SettingsEntry` subclass per kind of line (volume slider, lives icons, choosers for scale/fullscreen/theme, one key line per action, Reset defaults, Back). Look: theme font and colours, 2 x 2 dot marks and an 8 x 8 disc knob like pellets, life icons as in the HUD; no new art. Slider has 11 marks (0 to 100 % in 10 % steps).
- Rebinding replaces an action's first key and keeps its other keys; a key of another action is refused ("IN USE BY X"); Escape, F1, F2 and F11 are reserved; Escape cancels the capture. Mute stays a runtime toggle (M), not a saved setting, so the screen offers only its key.
- App: `settings` property (effective settings), `apply_settings` (saves only the fields that changed so CLI overrides stay unsaved; scale/fullscreen reopen the window; a theme that fails to load is refused and the old one stays; a new theme rebuilds the screen), `show_menu` is public. The Settings button opens the screen by default; Replay keeps the interim screen until T715.

## D-063 — Replay recording, store and playback screens (T715, 2026-12-08)
- Layering: `data` may import core, config and domain (was nothing) and `scenes` may import `data`; ARCHITECTURE 2 gained a `data` row; `tests/test_architecture.py` updated with it.
- `PlayScene(..., seed=RNG_SEED, on_game_end=)` records each ticked intent (direction and F2 toggle only; paused ticks and the Escape tick are not ticks) with `InputRecorder`. On game over or Escape it calls `on_game_end(recording, flow)` unless no tick asked for a direction ("empty game"). The App saves `SavedReplay` (recording, local `created` time, final score, level, `world_state_hash`, the session high score at game start, since the hash covers it).
- `--seed` now also seeds games (default `RNG_SEED`, so default play and the golden hash are unchanged); the test pattern keeps seed 0 by default.
- Domain additions (serialisation plus stepping): `Recording.to_json/from_json` (run-length coded tick codes: `U/L/D/R` or empty, `!` suffix = invincibility toggle), `Recording.has_player_input`, `InputReplayer.new_game(maze, scores)`, `step(flow, intent)` (applies the F2 toggle before the tick like PlayScene, so cheat-on games replay too), `replay(maze, scores=None)`.
- Store `data/replay_store.py` `ReplayStore(directory=REPLAY_DIR, cap=MAX_REPLAYS 50)`: one compact JSON file per game named by its timestamp in `~/.pacman-replica/replays/` (`config/settings.DATA_DIR`, `REPLAY_DIR`; tests redirect both paths); `list_all()` newest first, corrupt files logged and skipped, oldest deleted past the cap, write errors logged.
- Screens: `ReplayListScene` (date, time, score, level; Up/Down/PageUp/PageDown, Enter/Space, mouse hover/click/wheel, 10 rows visible with "- MORE -" markers, "NO REPLAYS YET") and `ReplayScene` (own `ScoreKeeper` with the saved start high score and the recorded lives, so the session high score is untouched and nothing is recorded; current theme and volume; one recorded tick per tick; at the end compares the hash and shows REPLAY FINISHED or REPLAY DIFFERS (logged) on row 20 until Escape/Enter; Escape stops early and returns to the list). `rendering/game_views.py` `GameViews` holds the view code PlayScene used to own. `ComingSoonScene` is no longer used by the App (kept for tests/later).

## D-064 — Themes are built from one zip and stay local; the placeholder theme is gone (T716, 2026-12-08)
- **Decision (user request):** "an easy way to upload one zip with all the audio files, font png and sprites/maze png to be able to create a new theme ... Remove the placeholder theme and the creator of it and also delete the create original theme." Supersedes D-051 (packaged placeholder `maze.png`) and the placeholder parts of T202/T601; D-050's limits stay: arcade-derived files live only in gitignored local theme folders, never in tracked code, `docs/` or tests.
- `tools/make_theme.py` (`uv run python -m tools.make_theme ZIP [--name NAME] [--force]`, `--template [DIR]`) replaces `make_placeholder_theme`, `make_placeholder_sounds`, `make_original_theme` and `make_original_sounds`. Everything theme-specific comes from the zip's manifest (a filled-in `docs/theme_template/manifest.template.json`); its `build` section holds the former hard-coded cutting values (sheet region, transparent colour, wall/door/pellet colours, min component, font `keep`/`block_rows`, sound file patterns and blips) and `@font.block.N` colour references. Defaults: the template layout, maze picture placed at y 24 unless 288 px tall, audio 44 100 Hz mono 16-bit, trim threshold 100, blip gap 10 ms, peak 12 000; a sound key without a file becomes 0.1 s of silence (reported). Verified: the user's sources plus a build manifest reproduce the local `original` theme byte for pixel/sample, except `energizer` (no source file: silence instead of the old placeholder tone).
- The repository ships no theme: `.gitignore` ignores `/src/pacman/assets/themes/*/` (so wheels carry none). `DEFAULT_THEME_NAME` stays `original`. `App` tries the selected theme, then `original`, then the first theme present (warning logged); with none it raises `NoThemeError` and `main` exits with code 1 and `NO_THEME_MESSAGE`. The test pattern runs without a theme.
- Tests: `tests/conftest.py` builds `tests/support/synthetic_theme.py` (the former placeholder art, now test-only, short tones as sounds) into a temp folder under the default name and calls `ThemeLoader.use_root` (new class method; `ThemeLoader.root()`, `load`/`available` are class methods now). Fixture `themes_root` points the loader elsewhere for one test. The suite passes with or without the user's local themes.

- **Amended (T718):** the template moved to `theme_template/` at the repo root and `--template` was removed (copy or read the folder). The folder is outside `src/pacman`, so the wheel does not ship it.

## D-065 — Persistent high score in an obfuscated, integrity-checked file (T717, 2026-12-08)
- **Decision (user request):** "Safe the highscore somewhere aswell. Make it so that it can't be changed by hand so don't store it in plain numbers." The high score now survives between sessions.
- Store `data/high_score_store.py` `HighScoreStore(path=HIGH_SCORE_PATH, salt_source=secrets.token_bytes)`: `load() -> int`, `save(score) -> bool`. File `~/.pacman-replica/high_score.dat` (`config/settings.HIGH_SCORE_PATH`; tests redirect it in conftest). Stdlib only (`hmac`, `hashlib`, `secrets`), no new dependency.
- Format v1 (57 bytes, written as 114 letters `a`-`p`, one per 4 bits, so the file contains no digits): version byte (1) | random salt (16) | score as unsigned 64-bit big-endian XOR SHA-256(mask constant + salt)[:8] | HMAC-SHA256 over version + salt + masked score, keyed by a source constant. The same score gives different bytes on each save.
- Key: source constants only; no folder, user or machine identity (anything cheap would change when the folder moves), so a copied file stays valid on another machine.
- Load rules: missing file -> 0 (silent). Wrong length, foreign characters, wrong version or failing MAC -> 0, one warning, file moved to `high_score.dat.bad` (replacing an older `.bad`). Save: temp file + fsync + rename; errors logged and `False`, never raised. Negative or > 2^64-1 scores raise `ValueError` (programming error).
- App: `App(high_score_store=)`; the loaded value seeds `ScoreKeeper(high_score=)` (the title shows it; 0 stays hidden). PlayScene's `on_exit` (game over and Escape) now goes through `App._leave_game`, which saves only when the session high score beats the stored one. **T719 amendment (user: "Yes we should save it on closing the window too"):** `App.run` calls `_save_high_score` in its `finally`, so closing the window (mid-game or anywhere) and the Leave game button save a beaten score through the same path; no scene hand-off is needed because the shared `ScoreKeeper` is the live game's keeper. A failed write is logged by the store and never blocks the exit. Replays use their own `ScoreKeeper(start_high_score)` and never read or write the store. Settings and replay files are separate files the store never reads, so editing them cannot change the stored high score.
- **Limit (honest):** the game is open source and runs on the player's machine, so anyone who reads the module can compute a valid file for any score, or change the in-memory value. The scheme stops reading or changing the number with a text editor and detects any edit, truncation or extension of the file; it is not protection against a determined programmer.

## D-066 — Codebase audit; code no longer cites docs (2026-12-12)
- **Decision (user request, the audit brief):** a full audit on branch `chore/codebase-audit` cleaned the code and reviewed it to production standard; `AUDIT_REPORT.md` at the repo root holds the findings, the roadmap and the open questions. Supersedes the "cite the spec section" convention of CONVENTIONS 4, 5 and 2.5.
- **New convention:** comments and docstrings in `src/`, `tests/` and `tools/` are plain language. They never reference task IDs, decision IDs, spec names or section numbers, or `docs/` paths; they state the rule, unit or reason itself. Tests name the rule they check in words. Estimated values say "Estimated; not in the original arcade data". Docs may still cite code and use IDs.
- **Why:** about 600 references (`MECHANICS 9.4`, `T717`, `D-065`) meant nothing without the docs open, and went stale as tasks and sections moved.
- **Constants:** values `core` needs (tile size, tile-centre offsets, `TICKS_PER_SECOND`) are defined once in `core` and re-exported by `config/constants.py`, because `core` cannot import `config`. `TICK_RATE` was merged into `TICKS_PER_SECOND`. Derived constants are written from their base constants (identical values). Unused `DOOR_TILES`, `DOT_COUNT`, `ENERGIZER_COUNT` and `MAZE_ROWS` were removed (tests keep the literal counts).
- **Test seams:** read-only properties used only by tests stay when they are the only public way to observe a rule (CONVENTIONS 2.3); unused functionality was deleted.

