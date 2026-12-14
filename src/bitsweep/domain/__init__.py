"""Domain layer: the pure, deterministic game rules.

Maze, pellets, actors, ghost AI, ghost house, mode timers, scoring and the
``World`` aggregate live here. Nothing in this package may import pygame,
read the clock, or touch files other than ``bitsweep/data``. Everything is
advanced one fixed tick at a time and is fully unit-testable.
"""
