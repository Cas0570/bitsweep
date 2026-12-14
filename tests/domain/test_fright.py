import pytest

from bitsweep.config.constants import FRIGHT_FLASH_TICKS_PER_FLASH, TICKS_PER_SECOND
from bitsweep.domain.events import DomainEvent, FrightEnded, FrightFlashing, FrightStarted
from bitsweep.domain.fright import FrightController
from bitsweep.domain.levels import level_spec

LEVEL_1_FRIGHT_TICKS = 6 * TICKS_PER_SECOND  # level 1: 6 s
LEVEL_1_FLASH_TICKS = 5 * FRIGHT_FLASH_TICKS_PER_FLASH  # 5 flashes
NO_FRIGHT_LEVEL = 17  # level 17 has no fright


def run(fright: FrightController, ticks: int) -> dict[int, DomainEvent]:
    """Tick ``ticks`` times and return the events by 1-based tick number."""
    events: dict[int, DomainEvent] = {}
    for tick in range(1, ticks + 1):
        event = fright.tick()
        if event is not None:
            events[tick] = event
    return events


def test_a_new_controller_has_no_fright() -> None:
    fright = FrightController(1)

    assert (fright.is_active, fright.is_flashing, fright.remaining_ticks) == (False, False, 0)
    assert fright.tick() is None


def test_start_runs_the_level_fright_time() -> None:
    # The level's fright time in seconds x 60 ticks.
    fright = FrightController(1)

    started = fright.start()

    assert started == FrightStarted(duration_ticks=LEVEL_1_FRIGHT_TICKS)
    assert (fright.is_active, fright.remaining_ticks) == (True, LEVEL_1_FRIGHT_TICKS)


def test_fright_flashes_for_the_last_flashes_times_14_ticks_and_then_ends() -> None:
    # Ghosts flash during the last (flashes x 14) ticks of the fright.
    fright = FrightController(1)
    fright.start()

    events = run(fright, LEVEL_1_FRIGHT_TICKS + 5)

    flash_start = LEVEL_1_FRIGHT_TICKS - LEVEL_1_FLASH_TICKS
    assert events == {flash_start: FrightFlashing(), LEVEL_1_FRIGHT_TICKS: FrightEnded()}
    assert (fright.is_active, fright.is_flashing) == (False, False)


def test_is_flashing_only_inside_the_window() -> None:
    fright = FrightController(1)
    fright.start()
    run(fright, LEVEL_1_FRIGHT_TICKS - LEVEL_1_FLASH_TICKS - 1)
    before = fright.is_flashing

    fright.tick()

    assert (before, fright.is_flashing, fright.remaining_ticks) == (
        False,
        True,
        LEVEL_1_FLASH_TICKS,
    )


def test_each_flash_shows_seven_alternate_then_seven_normal_ticks() -> None:
    # Estimated: 7 ticks alternate look, 7 ticks normal look.
    fright = FrightController(1)
    fright.start()
    run(fright, LEVEL_1_FRIGHT_TICKS - LEVEL_1_FLASH_TICKS - 1)
    looks = []
    for _ in range(LEVEL_1_FLASH_TICKS):
        fright.tick()
        looks.append(fright.shows_alternate_look)

    one_flash = [True] * 7 + [False] * 7
    assert looks == one_flash * 5
    assert fright.shows_alternate_look is False


def test_no_alternate_look_before_the_flashing_window() -> None:
    fright = FrightController(1)
    fright.start()

    looks = set()
    for _ in range(LEVEL_1_FRIGHT_TICKS - LEVEL_1_FLASH_TICKS - 1):
        fright.tick()
        looks.add(fright.shows_alternate_look)

    assert looks == {False}


def test_an_energizer_during_a_fright_restarts_it_with_the_full_duration() -> None:
    fright = FrightController(1)
    fright.start()
    run(fright, LEVEL_1_FRIGHT_TICKS - 10)
    flashing_before = fright.is_flashing

    restarted = fright.start()

    assert restarted == FrightStarted(duration_ticks=LEVEL_1_FRIGHT_TICKS)
    assert (flashing_before, fright.is_flashing, fright.remaining_ticks) == (
        True,
        False,
        LEVEL_1_FRIGHT_TICKS,
    )
    events = run(fright, LEVEL_1_FRIGHT_TICKS)
    assert list(events.values()) == [FrightFlashing(), FrightEnded()]


def test_a_level_without_fright_never_starts_one() -> None:
    # On levels with no fright, ghosts only reverse.
    fright = FrightController(NO_FRIGHT_LEVEL)

    assert fright.start() is None
    assert (fright.is_active, fright.duration_ticks, fright.tick()) == (False, 0, None)


@pytest.mark.parametrize(
    ("level", "seconds", "flashes"),
    [(2, 5, 5), (5, 2, 5), (9, 1, 3), (18, 1, 3)],
)
def test_duration_and_flash_window_follow_the_level_table(
    level: int, seconds: int, flashes: int
) -> None:
    fright = FrightController(level)

    assert (fright.duration_ticks, fright.flash_ticks) == (
        seconds * TICKS_PER_SECOND,
        flashes * FRIGHT_FLASH_TICKS_PER_FLASH,
    )


@pytest.mark.parametrize("level", range(1, 22))
def test_the_flashing_window_fits_inside_every_fright(level: int) -> None:
    spec = level_spec(level)

    assert spec.fright_flashes * FRIGHT_FLASH_TICKS_PER_FLASH <= spec.fright_ticks


def test_reset_stops_the_fright_and_switches_level() -> None:
    fright = FrightController(1)
    fright.start()

    fright.reset(NO_FRIGHT_LEVEL)

    assert (fright.is_active, fright.start()) == (False, None)
