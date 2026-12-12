"""Optional access to the user's local, gitignored themes from tests."""

from pacman.resources.manifest import ThemeError
from pacman.resources.theme import Theme, ThemeLoader


def load_local_theme(name: str) -> Theme | None:
    """Return the package's local theme ``name``, or ``None`` when it is absent or broken.

    Tests run against the synthetic theme; a few layout checks also run against
    the user's local themes when they exist (never required).
    """
    previous = ThemeLoader.root()
    ThemeLoader.use_root(None)
    try:
        return ThemeLoader.load(name)
    except ThemeError:
        return None
    finally:
        ThemeLoader.use_root(previous)
