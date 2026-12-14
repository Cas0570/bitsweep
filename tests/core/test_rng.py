from bitsweep.core.rng import GameRng


# Re-seeding restarts the same sequence, so frightened ghosts' random turns are reproducible.
def test_reseed_replays_sequence_without_sharing_state() -> None:
    rng = GameRng(19)
    other = GameRng(19)
    bounds = [4, 1, 17, 4, 100, 4]

    draws = [rng.randrange(bound) for bound in bounds]
    assert all(0 <= draw < bound for draw, bound in zip(draws, bounds, strict=True))
    assert draws == [other.randrange(bound) for bound in bounds]

    rng.reseed()
    assert draws == [rng.randrange(bound) for bound in bounds]
