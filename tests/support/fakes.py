"""Test doubles shared by the tests."""

from typing import override

from bitsweep.core.rng import GameRng


class FixedRng(GameRng):
    """A game RNG whose draws always return the same value."""

    def __init__(self, value: int) -> None:
        super().__init__(0)
        self._value = value

    @override
    def randrange(self, n: int) -> int:
        assert 0 <= self._value < n
        return self._value
