"""A 1:1 gameplay replica of the 1980 arcade maze game.

Layering (imports may only point downwards in this list):

    app / scenes          application flow, main loop, scene switching
    rendering / audio     presentation, reacts to domain state and events
    controls / resources  input mapping, asset loading
    data                  maze layout file, saved replays and high score
    domain                pure game rules and the level table, deterministic, no pygame
    config / core         constants, settings, tiny engine-agnostic helpers

tests/test_architecture.py enforces these imports.
"""

import os

# pygame prints a greeting when it is first imported; every entry point imports this package
# first, so setting this here keeps the game and its tools quiet.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

__version__ = "1.1.0"
