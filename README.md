# pacman-replica

A 1:1 gameplay replica of the 1980 arcade maze game in Python (pygame-ce):
same maze, same movement and cornering, the same four ghost behaviours,
scatter/chase timers, frightened mode, speed tables, bonus items and scoring.
The documented arcade bugs are fixed. All art and sound is original and lives
in swappable themes.

## Quick start

```bash
# once: install uv (https://docs.astral.sh/uv/)
uv sync                              # creates .venv with Python 3.13 and all dependencies
uv run python tools/check.py         # format, lint, types, tests (all must pass)
uv run python -m tools.make_theme your-theme.zip   # once: build a local theme (see below)
uv run pacman                        # play; `uv run pacman --help` lists the options
```

Themes are local and gitignored, so a fresh clone has none. `tools/make_theme.py` builds one
from a zip of your own sprite sheet, font and sounds (its docstring describes the layout and
`theme_template/` holds a manifest template). Without a theme, `uv run pacman --test-pattern`
still runs.

## Repository map

```
src/pacman/          the game (core, config, domain, controls, resources, rendering, audio, scenes)
tests/               mirrors src/pacman; also architecture tests
tools/               check.py (quality gate), asset generators
```

## Controls

Arrows or WASD to move · P pause · M mute · Esc back/quit · F11 fullscreen. Movement, pause and
mute can be rebound in Settings. Developer keys: F1 debug overlay, F2 invincibility.

## Credits

Gameplay rules follow *The Pac-Man Dossier* by Jamey Pittman
(pacman.holenet.info). This is a non-commercial learning project. It contains
no original arcade graphics, sounds or code; the arcade game and its
characters are trademarks of their owner.
