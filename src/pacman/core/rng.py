from random import Random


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
