"""Create a theme from one zip: ``uv run python -m tools.make_theme THEME.zip [--name NAME]``.

The tool lives in the package (``bitsweep.resources.theme_builder``) and is installed as the
``bitsweep-make-theme`` command; this wrapper keeps the module form working in a checkout.
During development ``--dest src/bitsweep/assets/themes`` writes into the package's own
theme folder instead of the user's.
"""

from bitsweep.resources.theme_builder import main

__all__ = ["main"]

if __name__ == "__main__":
    raise SystemExit(main())
