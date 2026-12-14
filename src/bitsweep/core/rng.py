from dataclasses import dataclass
from random import Random


@dataclass(frozen=True, slots=True)
class RngSnapshot:
    """A copy of where a ``GameRng`` stands in its random sequence.

    Two generators with equal snapshots give the same draws from here on, also after
    a re-seed.

    Attributes:
        seed: The seed every re-seed returns to.
        words: The generator's internal state words, which fix its next draws.
    """

    seed: int
    words: tuple[int, ...]


class GameRng:
    """Provide a reproducible random sequence from a fixed seed."""

    def __init__(self, seed: int) -> None:
        self._seed = seed
        self._random = Random(seed)

    def randrange(self, n: int) -> int:
        """Pick an integer from zero up to but excluding n."""
        return self._random.randrange(n)

    def reseed(self) -> None:
        """Reset the generator to the start of its original sequence.

        The game does this at the start of every level and after every life lost, so
        frightened-ghost moves repeat and fixed patterns keep working.
        """
        self._random.seed(self._seed)

    def snapshot(self) -> RngSnapshot:
        """Return a copy of the seed and the generator's current position; drawing is unaffected."""
        # The middle item of the generator's state holds its state words; the others are a
        # format number and a cache that integer draws never use.
        words = self._random.getstate()[1]
        return RngSnapshot(self._seed, tuple(int(word) for word in words))
