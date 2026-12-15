<h1 align="center"><img src="assets/readme/logo.png" alt="bitsweep" width="704"></h1>

A faithful replica of the gameplay of the 1980 arcade maze game, written in Python with
pygame-ce. The rules, timings, level table, maze and ghost behaviour follow the arcade; the
graphics and sound are original.

![The shipped circuit theme in play: a silver maintenance robot clears a circuit board while four glitch bugs chase it](assets/readme/gameplay.png)

*The shipped theme, `circuit`: a small maintenance robot keeps a circuit board clean while four
glitch bugs chase it.*

**[Play it in your browser](https://cas0570.github.io/bitsweep/)**: nothing to install. You need a
keyboard.

- [The game](#the-game)
- [Install](#install)
- [Play in a browser](#play-in-a-browser)
- [Play](#play)
- [Settings, high score and replays](#settings-high-score-and-replays)
- [Themes](#themes)
- [Development](#development)
- [Architecture](#architecture)
- [Known limitations](#known-limitations)
- [Contributing](#contributing)
- [Licence and disclaimer](#licence-and-disclaimer)

## The game

One player, the classic maze with its 240 dots, 4 energizers and the side tunnel, and the
arcade's rules:

- the player's speeds per level, cornering, and the short pause after eating a dot or an
  energizer;
- four ghosts with their own behaviour, called `chaser`, `ambusher`, `flanker` and `shy` in the
  code: each has its own scatter corner and chase target;
- the scatter and chase schedule, frightened mode with its flashing end, eaten ghosts returning
  to the house as eyes, and the ghost-house release counters;
- the chaser's two speed-ups as the last dots of a level are eaten;
- bonus items, ghost points that double with each ghost eaten on one energizer (200, 400,
  800, 1600) and one extra life at 10,000 points;
- the level table: speeds, fright times and bonus items for levels 1 to 21; later levels
  repeat the last row.

Deliberate differences: the well-known arcade bugs are fixed. A ghost can no longer pass
through the player; when the player faces up, the ambusher and the flanker aim straight up
instead of up and to the left; the ghost house can no longer trap ghosts after a life is
lost; and there is no broken level 256, the levels just go on. A few durations that the
arcade's data does not give, such as how long READY! shows or how long the death animation
lasts, are estimates; the code marks each one as estimated, most of them in
`src/bitsweep/config/constants.py`.

The game advances in fixed ticks, 60 per second, and all its randomness comes from one seeded
generator. The same input therefore always plays the same game: fixed routes (patterns) work,
and every saved replay is checked against the state it recorded.

## Install

The game is not on PyPI. Each [GitHub release](https://github.com/Cas0570/bitsweep/releases)
carries a wheel (for this version `bitsweep-1.1.0-py3-none-any.whl`) and a source
archive. You need Python 3.12 or newer; CI tests Python 3.13 on Linux. pygame-ce, the only
dependency, is installed with the game.

Download the wheel from the release page, then pick one of these.

**With [uv](https://docs.astral.sh/uv/)** (add `--python 3.13` to use the version CI tests):

```bash
uv tool install ./bitsweep-1.1.0-py3-none-any.whl
bitsweep
```

**With [pipx](https://pipx.pypa.io/):**

```bash
pipx install ./bitsweep-1.1.0-py3-none-any.whl
bitsweep
```

**In a virtual environment with pip:**

```bash
python3 -m venv ~/.venvs/bitsweep
~/.venvs/bitsweep/bin/pip install ./bitsweep-1.1.0-py3-none-any.whl
~/.venvs/bitsweep/bin/bitsweep
```

On Windows the programs of a virtual environment are in `Scripts\` instead of `bin/`.

Each way installs two commands: `bitsweep` starts the game and `bitsweep-make-theme` builds a
theme (see [Themes](#themes)).

To uninstall, run `uv tool uninstall bitsweep` or `pipx uninstall bitsweep`, or
delete the virtual environment. Your settings, replays and high score stay in
`~/.bitsweep/` until you delete that folder.

**From source**, with [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/Cas0570/bitsweep.git
cd bitsweep
uv sync          # Python 3.13 and the locked dependencies in .venv
uv run bitsweep  # play from the checkout
```

## Play in a browser

The latest version on `main` runs at **https://cas0570.github.io/bitsweep/**. Click or tap
the page once to start (browsers only play sound after that), then play with the keyboard as
on a desktop. It is the same game, rules and replays, with a few differences:

- The page scales the game to fit the browser window, so the settings have no scale or
  fullscreen lines and the game ignores F11 (use the browser's own fullscreen instead). There
  is no Leave game button: close the tab.
- Only the shipped `circuit` theme is available.
- Your settings, high score and replays are kept in the browser's local storage for that
  site, separate from a desktop install. Clearing the site's data in the browser removes them.
- The page loads Python and pygame-ce from [pygbag](https://github.com/pygame-web/pygbag)'s
  CDN, so it needs an internet connection, and the first visit downloads about 20 MB
  (uncompressed; the browser caches it for later visits).

## Play

Start the game with `bitsweep` (or `python -m bitsweep`). It opens on the
main menu:

- **START** shows the title screen, which introduces the four bugs; press Enter to play.
- **SETTINGS** changes the volume, starting lives, window, theme and keys.
- **REPLAY** lists your saved games and plays them back.
- **LEAVE GAME** quits (closing the window works too).

The window can be resized: the picture scales by whole numbers, with black bars around it.

### Controls

| Key | Where | What it does |
|---|---|---|
| Arrow keys or W A S D | in a game | Move. The last direction pressed is kept and taken as soon as the maze allows it, so you can press a turn before you reach the corner. |
| P | in a game | Pause and resume (not while READY! shows). |
| M | in a game | Mute and unmute this game. The volume itself is a setting. |
| Esc | in a game | Leave the game and go back to the title screen. A game in which you moved is saved as a replay. |
| F11 | everywhere | Fullscreen on and off (saved as a setting). |
| Up, Down, Enter or Space, mouse | menu, settings, replay list | Choose a line and press it; a left click does both. |
| Left, Right | settings | Change the chosen setting. |
| Enter | title screen | Start a game. |
| Esc | title, settings, replay list | Back to the menu. |
| Page Up, Page Down, mouse wheel | replay list | Scroll. |
| Esc, or Enter after the end | replay playback | Back to the replay list. |
| F1 | in a game | Developer overlay: the tile grid, the current ghost mode and each ghost's target tile. |
| F2 | in a game | Invincibility on and off, a developer key. The overlay shows it and replays record it. |
| Space | maze preview | Flash the walls. |

The keys for moving, pause and mute can be changed in Settings. Esc, F1, F2 and F11 are
reserved, and the menu keys are fixed.

### Command-line options

`bitsweep --help` lists them.

| Option | What it does |
|---|---|
| `--scale N` | Window scale from 1 to 5: the 224 × 288 pixel picture is shown N times as large. Larger values are capped at 5. |
| `--fullscreen`, `--no-fullscreen` | Start fullscreen or in a window. |
| `--theme NAME` | Use this theme: a shipped one or one built with `bitsweep-make-theme`. |
| `--seed N` | Seed of the random generator for games (default 1980) and the test pattern (default 0). Replays record the seed. |
| `--maze-preview` | Show the maze drawn with the theme on a small sample layout; Space flashes the walls. |
| `--test-pattern` | Show a display test pattern that needs no theme. |
| `--screenshot FILE --ticks N` | Open no window: advance the first screen N ticks and save it as a 224 × 288 PNG. The two options go together. |

`--scale`, `--fullscreen` and `--theme` apply to this run only; without them the game uses
your saved settings. The first screen is the main menu, unless `--maze-preview` or
`--test-pattern` picks another, so for example
`bitsweep --theme circuit --ticks 1 --screenshot menu.png` saves the menu.

## Settings, high score and replays

**Settings.** The settings screen has: volume (0 to 100 % in steps of 10; a short sound plays at
the new level), starting lives (1 to 5), window scale (1 to 5), fullscreen, theme (every
shipped and user theme found), the keys for up, down, left, right, pause and mute, and Reset
defaults. A new key replaces the first key of that action; a key another action uses is
refused. Every change applies at once and is saved; volume, keys and lives count from the
next game. A settings file with an invalid value is not rejected: that value falls back to its
default and the game logs a warning.

**High score.** The high score is saved when you beat it: at game over, when you leave a game
with Esc, and when the window closes. The file is obfuscated and integrity-checked, so editing
it with a text editor does not work: a file that fails the check is moved aside to
`high_score.dat.bad` and the high score starts again from 0. Deleting the file resets it.

**Replays.** Every game in which you pressed a direction is saved as a replay when it ends or
when you leave it with Esc (closing the window during a game does not save it); the newest 50
are kept. REPLAY in the menu lists them, newest first, with date, time, final score and
level. A replay plays back at normal speed with its
recorded seed and starting lives, in your current theme and volume, and never touches your
high score. When it ends, the game state is compared with the state hash saved with the
replay: the screen shows `REPLAY FINISHED` when they match and `REPLAY DIFFERS` when they do
not. Replays saved by builds before 1.0.0 (format 1) still play back, but their hash cannot
prove the game matched: the list marks them with `!` and they end with `CANNOT BE VERIFIED`.

**Where your data lives.** Everything the game writes goes to `.bitsweep` in your home
folder:

| Path | What |
|---|---|
| `~/.bitsweep/settings.json` | Your settings. |
| `~/.bitsweep/high_score.dat` | The high score. |
| `~/.bitsweep/replays/` | One JSON file per saved game; the newest 50 are kept. |
| `~/.bitsweep/themes/` | Themes built with `bitsweep-make-theme`, one folder each. |

## Themes

A theme is the game's look and sound: a sprite sheet, a bitmap font, optional maze artwork
and 15 sounds. Gameplay never changes with the theme.

**The shipped theme, `circuit`,** is the default. A small silver maintenance robot with a
magenta visor keeps a circuit board clean while four glitch bugs chase it: the chaser is a
violet spider, the ambusher a gold beetle, the flanker an azure moth and the shy one a lime
centipede. Every file of the theme (sprites, font, maze artwork, sounds and manifest) is
written by [`tools/build_default_theme.py`](tools/build_default_theme.py) from pixel maps,
integer geometry and chiptune sounds synthesised with integer arithmetic only, so every
rebuild gives the same pictures and sounds, and anyone can read where each pixel and sample
comes from. Never edit those files by hand: change the generator and rebuild in a checkout
with

```bash
uv run python -m tools.build_default_theme             # writes src/bitsweep/assets/themes/circuit/
uv run python -m tools.build_default_theme --out DIR   # writes a copy somewhere else
```

**Your own themes.** `bitsweep-make-theme` builds a theme from one zip (or folder) of your own
sprite sheet, font, optional maze picture and sounds, and writes it to
`~/.bitsweep/themes/NAME/`:

```bash
bitsweep-make-theme my-theme.zip --name my-theme
bitsweep --theme my-theme     # or pick it in Settings
```

In a checkout, run it as `uv run bitsweep-make-theme`. The [theme guide](theme_template/README.md)
describes the files, the sprite and font layout, the manifest and the build options, and
[`theme_template/manifest.template.json`](theme_template/manifest.template.json) is the
manifest to fill in. Sounds other than 16-bit WAV at the output rate need `ffmpeg` on your
`PATH`.

**How the game finds themes.** It looks in `~/.bitsweep/themes/` first and then at the
themes it ships with, so your theme wins when it has the same name as a shipped one. If the
theme in your settings or on the command line is missing, or the one in your settings is
broken, the game logs a warning and falls back to `circuit`. A theme named with `--theme` that
exists but is broken stops the game with a list of its problems.

## Development

```bash
uv sync                                  # Python 3.13 (from .python-version) and the locked tools
uv run bitsweep                          # play from the checkout
uv run python tools/check.py             # quality gate: ruff format check, ruff lint, mypy, pytest
uv run python tools/check.py --fix       # format and fix lint first, then the whole gate
uv build                                 # wheel and sdist into dist/
```

**The browser version.** [`tools/build_web.py`](tools/build_web.py) packs `web/main.py`, the
`bitsweep` package with only its shipped theme, and a favicon with
[pygbag](https://github.com/pygame-web/pygbag), which is locked in the optional `web`
dependency group. It writes the page to `build/web/`:

```bash
uv run --group web python -m tools.build_web
python -m http.server 8000 -d build/web --bind 127.0.0.1
```

Open http://127.0.0.1:8000 (not `localhost`: on `localhost` the page expects pygbag's own
development server). The page keeps the browser console quiet apart from errors; add
`#debug` to the address (http://127.0.0.1:8000/#debug) to see everything pygbag logs. In the
browser, `App.run_in_browser` runs the same frames as the desktop
loop but hands control back to the page after each one, and `bitsweep.web` copies the user
data folder to the page's local storage about once a second. The page template,
[`web/page.tmpl`](web/page.tmpl), is adapted from pygbag's and keeps its MIT licence
([`web/LICENSE-pygbag.txt`](web/LICENSE-pygbag.txt)).

Keep the gate green at every commit: no format, lint or type errors (mypy runs in strict mode)
and every test passing. The tests run headless (they switch SDL to its dummy video and
audio drivers), draw with a synthetic theme built in a temporary folder, and keep away from
your real `~/.bitsweep` folder.

**Pre-commit.** `.pre-commit-config.yaml` runs ruff check, ruff format and mypy through
`uv run --frozen`, so the hooks use the versions locked in `uv.lock`. Install the git hook
once with `uvx pre-commit install`, or run every hook on the whole tree with
`uvx pre-commit run --all-files`.

**CI and releases.** [`ci.yml`](.github/workflows/ci.yml) runs on every push and pull request:
it checks that `uv.lock` is up to date, runs the gate and the tests with a coverage floor,
builds the wheel and sdist, and installs the wheel into a fresh virtual environment to run the
game headless. [`pages.yml`](.github/workflows/pages.yml) builds the browser version for every
pull request and publishes it to GitHub Pages on every push to `main`. Once a week it audits the locked dependencies with pip-audit.
[`release.yml`](.github/workflows/release.yml) runs when a `v*` tag is pushed: it runs the
gate, builds the wheel and sdist, checks that the tag matches the package version, and
attaches both files to a draft GitHub release whose notes come from `RELEASE_NOTES_<tag>.md`.
Publishing the draft is left to a person.

**Logo.** The logo at the top of this page and the repository's social preview card
(`assets/readme/social-preview.png`) are drawn by [`tools/build_logo.py`](tools/build_logo.py)
from the `circuit` theme's robot, bugs, palette and font. Run
`uv run python -m tools.build_logo` to write them again after changing either.

**Layout.**

```
src/bitsweep/
  app.py               command line, window, main loop and scene wiring
  web.py               the browser version: runs the app in a page and keeps the user data
  core/                directions, positions, timers, the seeded GameRng, event bus, fixed-step clock
  config/              game constants (screen, speeds, timings, scoring) and user settings
  domain/              the rules: maze, pellets, player, ghosts, ghost house, modes, level table,
                       scoring, game phases, replay recording and the state hash
  data/                the maze layout file and the replay and high-score stores
  controls/            keyboard events to one input per tick
  resources/           theme loading and checking, and the theme builder (bitsweep-make-theme)
  rendering/           maze, actors, HUD, text, debug overlay, window scaling and frame pacing
  audio/               sounds for game events and the background loops
  scenes/              menu, title, play, settings, replay list, replay playback, previews
  assets/themes/circuit/   the shipped theme (generated, never edited by hand)
tests/                 mirrors src/bitsweep, plus architecture and packaging tests
tools/                 check.py (the gate), build_default_theme.py, build_logo.py, build_web.py,
                       make_theme.py
web/                   the browser entry point and page template that build_web.py packs
theme_template/        the theme guide and the fill-in manifest
```

## Architecture

**Layers.** The package is built in layers, and imports only point down:

```
app, scenes            application flow, main loop, scene switching
rendering, audio       presentation: read the game state and its events, never change them
controls, resources    keyboard input, theme loading
data                   the maze layout file, saved replays and the high score
domain                 the game rules: deterministic, no pygame
config, core           constants, settings, small engine-free helpers
```

[`tests/test_architecture.py`](tests/test_architecture.py) enforces this by parsing every
module's imports:

| Package | May import from the game | Must never import |
|---|---|---|
| `core` | nothing | pygame |
| `config` | `core` | pygame, `random`, `time` |
| `domain` | `core`, `config` | pygame, `random`, `time`, `datetime` |
| `data` | `core`, `config`, `domain` | pygame |
| `controls`, `resources` | `core`, `config` | |
| `rendering`, `audio` | `core`, `config`, `domain`, `resources` | |
| `scenes` | all of the above | |

`app.py` is the composition root above them all. Because the rules never touch pygame, they
run and are tested without a window or a sound device.

**Time.** The domain only moves when it is ticked: 60 ticks are one second of game time, and
every speed and timer is counted in ticks. The main loop turns real time into whole ticks
(at most five per frame, so after a stall the game slows down for a moment instead of racing
to catch up), then draws the current state once. The window asks for vsync and lets the
display pace the frames; when vsync is not available, or the driver accepts it but does not
wait, the loop caps itself at 60 frames per second. The scaled picture reuses one buffer and
the theme's pictures are converted to the window's pixel format, so drawing stays cheap.

**Determinism.** The domain never reads the clock and never imports `random`: all randomness
(the frightened ghosts' turns and the bonus item's lifetime) comes from the `GameRng` handed
to it, seeded with 1980 unless `--seed` says otherwise. The generator is reset to its seed at
the start of every level and after every lost life, so the frightened ghosts' turns repeat
and fixed routes keep working.

**Replays.** A replay is the seed, the starting lives and the gameplay input of every tick
(the direction pressed and the F2 toggle), stored run-length coded in JSON. Pause, mute and
the overlay are not recorded; paused ticks do not advance the game at all. At the end of a
game the replay also stores a SHA-256 hash of a canonical snapshot of every piece of state
that can change a later tick: the phase, level, level parameters and maze, the generator's
position, scores and lives, the mode and fright timers, the ghost-house counters, the bonus
item, the player's and each ghost's position, direction, sub-pixel movement and pending
turns, and the remaining pellets. Playback feeds the recorded input into a fresh game through
the same code path the live game used, then compares hashes. Replays in the older format 1
hashed less of this state, so the game plays them back but does not claim to verify them.

## Known limitations

- The game is not on PyPI: install it from a GitHub release or from source.
- Frame pacing with vsync has only been tested with a simulated display. If a display or
  driver refuses vsync, the game keeps its 60 frames per second cap.
- CI tests Python 3.13 on Linux only: Python 3.12 is declared supported, but CI tests neither
  it nor Windows or macOS.
- `bitsweep-make-theme` needs `ffmpeg` for sounds that are not 16-bit WAV at the output rate.
- The shipped theme's sounds are uncompressed WAV, about 1.1 MB in all.
- The browser version needs a keyboard: phones and tablets without one cannot steer. It runs
  pygame-ce 2.5.7 and Python 3.12 from pygbag's CDN rather than the versions locked here.

## Contributing

Contributions are welcome: fork the repository, work on a branch and open a pull request
against `main`. Read [CONTRIBUTING.md](CONTRIBUTING.md) first, and the
[code of conduct](CODE_OF_CONDUCT.md). Report security problems privately as described in
[SECURITY.md](SECURITY.md).

## Licence and disclaimer

The code is released under the [MIT licence](LICENSE). Release history:
[CHANGELOG.md](CHANGELOG.md).

This is a fan-made, non-commercial replica of the arcade game's gameplay. It ships no original
arcade assets: no sprites, sounds, music, fonts, logos or program code from the arcade game.
The shipped theme is generated by the code in this repository. "PAC-MAN" is a trademark of
Bandai Namco Entertainment Inc.; this project is not affiliated with or endorsed by Bandai
Namco Entertainment Inc.

Gameplay rules follow *The Pac-Man Dossier* by Jamey Pittman (pacman.holenet.info).
