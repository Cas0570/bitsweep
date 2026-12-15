## What and why

<!-- What does this change, and why? Link the issue it closes, e.g. "Closes #12". -->

## How it was tested

<!-- Tests added or changed; anything checked by hand. -->

## Checklist

- [ ] The PR title is a conventional commit (`fix: ...`, `feat: ...`, `docs: ...`); it becomes the commit message.
- [ ] `uv run python tools/check.py` passes with no warnings.
- [ ] Gameplay (rules, numbers, timings, maze, tick order) is unchanged, or the change is explained above.
- [ ] No arcade or third-party assets are added; any theme change goes through `tools/build_default_theme.py`.
- [ ] `CHANGELOG.md` has a line under `[Unreleased]` for a user-visible change.
