# Contributing to bitsweep

Thanks for your interest! Bug reports, fixes, new themes, docs and ideas are all welcome.

## How changes reach `main`

`main` is protected. Nobody pushes to it directly, the maintainer included: every change
arrives through a pull request.

1. **Fork** the repository (or, if you have write access, create a branch).
2. **Branch** from `main` with a short descriptive name, for example `fix/replay-list-scroll`,
   `feat/theme-preview`, `docs/install-windows`.
3. **Make the change**, with tests, and keep the gate green (see below).
4. **Open a pull request** against `main`. Fill in the template. CI must pass.
5. The maintainer reviews it and **squash-merges** it. The PR title becomes the commit
   message on `main`, so write it as a [conventional commit](https://www.conventionalcommits.org/):
   `fix: ...`, `feat: ...`, `docs: ...`, `refactor: ...`, `test: ...`, `ci: ...`, `chore: ...`.

Only the maintainer merges pull requests and creates releases.

## Development setup

```bash
git clone https://github.com/<you>/bitsweep.git
cd bitsweep
uv sync                                  # Python 3.13 and the locked dependencies
uv run bitsweep                          # play from the checkout
uv run python tools/check.py --fix       # format and fix lint, then the whole gate
uv run python tools/check.py             # the gate: ruff format, ruff lint, mypy --strict, pytest
uvx pre-commit install                   # optional: run ruff and mypy on every commit
```

The gate must pass with zero failures and zero warnings. CI runs it on every pull request,
together with a coverage floor, a build and a smoke test of the installed wheel.

## Ground rules

- **Gameplay is a faithful replica.** Rules, speeds, timings, the level table, the maze and the
  tick order follow the arcade game. Changes to them need a clear source and a test; open an
  issue first.
- **Layering** is enforced by `tests/test_architecture.py`: `core`, `config` and `domain` never
  import pygame; `domain` never uses `random`, `time` or `datetime`; all randomness goes through
  the injected `GameRng`; the domain only advances by ticks. See the Architecture section of the
  README.
- **Style:** full type hints, Google-style docstrings, private state with read-only properties,
  frozen dataclasses for values, no `print` in `src/`, named values in `config/constants.py` or
  `config/settings.py`, comments in plain language.
- **Replays** must stay deterministic. If you change what the state hash covers, bump the replay
  format version and explain why.

## Assets, copyright and trademarks

This project ships **no** original arcade material, and it must stay that way.

- Never contribute sprites, sounds, music, fonts, logos or code taken, traced or sampled from the
  arcade game or any other work you do not have the rights to.
- The shipped `circuit` theme is generated entirely by `tools/build_default_theme.py`. Change the
  generator, never the generated files, and rebuild with
  `uv run python -m tools.build_default_theme`.
- Want a different look? Build your own theme with `bitsweep-make-theme` (see
  [the theme guide](theme_template/README.md)). Themes you build stay on your machine; only
  original, generated themes can be added to the repository.

## Reporting bugs and security issues

- Bugs and ideas: open an [issue](https://github.com/Cas0570/bitsweep/issues/new/choose).
- Security problems: please report them privately, see [SECURITY.md](SECURITY.md).

By contributing you agree that your contribution is licensed under the [MIT licence](LICENSE)
and that you follow the [code of conduct](CODE_OF_CONDUCT.md).
