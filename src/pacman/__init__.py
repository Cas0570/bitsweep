"""A 1:1 gameplay replica of the 1980 arcade maze game.

Layering (imports may only point downwards in this list):

    app / scenes          application flow, main loop, scene switching
    rendering / audio     presentation, reacts to domain state and events
    controls / resources  input mapping, asset loading
    data                  maze layout file, saved replays and high score
    domain                pure game rules, deterministic, no pygame
    config / core         constants, level tables, tiny engine-agnostic helpers

tests/test_architecture.py enforces these imports.
"""

__version__ = "0.1.0"
