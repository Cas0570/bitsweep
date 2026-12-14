"""A snapshot of the game RNG tells where it stands, so equal snapshots mean equal draws."""

from bitsweep.core.rng import GameRng

_BOUNDS = (4, 1, 17, 4, 100, 4)


def _draws(rng: GameRng) -> list[int]:
    return [rng.randrange(bound) for bound in _BOUNDS]


def test_a_new_generator_starts_at_its_seed() -> None:
    snapshot = GameRng(19).snapshot()
    assert snapshot.seed == 19
    assert snapshot == GameRng(19).snapshot()
    assert snapshot != GameRng(20).snapshot()


def test_each_draw_moves_the_snapshot_on() -> None:
    rng = GameRng(19)
    start = rng.snapshot()
    rng.randrange(4)
    moved = rng.snapshot()
    assert (moved.seed, moved == start) == (19, False)


def test_a_snapshot_is_a_copy_and_taking_it_changes_nothing() -> None:
    rng, other = GameRng(19), GameRng(19)
    start = rng.snapshot()
    assert _draws(rng) == _draws(other)
    assert start == GameRng(19).snapshot()


def test_equal_snapshots_give_equal_draws() -> None:
    first, second = GameRng(5), GameRng(5)
    first.randrange(4)
    second.randrange(4)
    assert first.snapshot() == second.snapshot()
    assert _draws(first) == _draws(second)


def test_reseed_returns_to_the_first_snapshot() -> None:
    rng = GameRng(19)
    start = rng.snapshot()
    _draws(rng)
    rng.reseed()
    assert rng.snapshot() == start
