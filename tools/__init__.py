"""Developer scripts (quality gate, asset generators). Not shipped with the game."""

import os

# pygame prints a greeting when it is first imported. The theme generator imports pygame before
# the game package, which hides the greeting for the game, so the tools hide it here as well.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
