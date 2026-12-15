bitsweep 1.1.0 adds a browser version: play the game at
**https://cas0570.github.io/bitsweep/** with nothing to install. The desktop game plays exactly
as in 1.0.0.

## Highlights

- **Play in your browser.** The same game, rules and replays, built with
  [pygbag](https://github.com/pygame-web/pygbag) and published to GitHub Pages. Click or tap
  the page once to start (browsers only play sound after that), then play with the keyboard.
  Your settings, high score and replays are kept in the browser's local storage, so they
  survive a reload. The page scales the game to fit the window, so it has no window scale,
  fullscreen or Leave game options, and it offers only the shipped `circuit` theme.
- **A logo and a social preview card,** drawn from the `circuit` theme's robot, bugs and font.
- **Open to contributors:** a contributing guide, a code of conduct, a security policy,
  issue and pull request templates, and Dependabot updates for the workflows and the locked
  dependencies.

## Install

The browser version needs no install. For the desktop game, download
`bitsweep-1.1.0-py3-none-any.whl` from the assets of this release. You need Python 3.12 or
newer; CI tests Python 3.13. Then use one of:

```bash
uv tool install ./bitsweep-1.1.0-py3-none-any.whl
```

```bash
pipx install ./bitsweep-1.1.0-py3-none-any.whl
```

```bash
python3 -m venv ~/.venvs/bitsweep
~/.venvs/bitsweep/bin/pip install ./bitsweep-1.1.0-py3-none-any.whl
```

and start the game with `bitsweep` (in the virtual environment:
`~/.venvs/bitsweep/bin/bitsweep`). To upgrade from 1.0.0, run
`uv tool install --force ./bitsweep-1.1.0-py3-none-any.whl` or
`pipx install --force ./bitsweep-1.1.0-py3-none-any.whl`. Your settings, replays, high score
and themes in `~/.bitsweep/` are kept, and replays saved by 1.0.0 still verify.

`bitsweep-1.1.0.tar.gz` is the source distribution, with the tests, the tools, the theme
guide and `uv.lock`.

## Known limitations

- The browser version needs a keyboard: phones and tablets without one cannot steer.
- The browser version loads Python 3.12 and pygame-ce 2.5.7 from pygbag's CDN, so it needs an
  internet connection, and the first visit downloads about 20 MB (cached afterwards). Its data
  is kept per browser and is separate from a desktop install.
- The game is not on PyPI; install it from the files of this release or from source.
- Frame pacing with vsync was only tested with a simulated display. If a display or driver
  refuses vsync, the game keeps its cap of 60 frames per second.
- CI tests Python 3.13 on Linux only: Python 3.12 is declared supported, but CI tests
  neither it nor Windows or macOS.
- `bitsweep-make-theme` needs `ffmpeg` on `PATH` for any sound that is not a 16-bit WAV at the
  output rate (44100 Hz by default).

The full list of changes is in
[CHANGELOG.md](https://github.com/Cas0570/bitsweep/blob/v1.1.0/CHANGELOG.md).
