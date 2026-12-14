import itertools
import random
import warnings

import pygame
import pytest

from bitsweep.config.constants import TICKS_PER_SECOND
from bitsweep.config.settings import VSYNC_CHECK_FRAMES, VSYNC_SNAP_S
from bitsweep.core.fixed_step import FixedStepper
from bitsweep.rendering.screen import DisplayMode, FramePacer, VirtualScreen, open_window


@pytest.mark.parametrize(
    ("window_size", "expected"),
    [
        ((672, 864), (0, 0, 672, 864)),
        ((701, 900), (14, 18, 672, 864)),
        ((800, 600), (176, 12, 448, 576)),
        ((1344, 1728), (112, 144, 1120, 1440)),
        ((223, 288), (111, 144, 0, 0)),
    ],
)
def test_viewport(window_size: tuple[int, int], expected: tuple[int, int, int, int]) -> None:
    assert VirtualScreen.viewport(window_size) == pygame.Rect(expected)


def test_present_centers_scaled_canvas_with_black_borders() -> None:
    screen = VirtualScreen()
    screen.surface.fill("white")
    window = pygame.Surface((450, 578))
    window.fill("red")

    screen.present(window)

    assert window.get_at((0, 0)) == pygame.Color("black")
    assert window.get_at((1, 1)) == pygame.Color("white")
    assert window.get_at((448, 576)) == pygame.Color("white")
    assert window.get_at((449, 577)) == pygame.Color("black")


def _patterned_canvas(screen: VirtualScreen, shade: int) -> None:
    """Paint stripes and a block so every scaled pixel's source is easy to tell apart."""
    canvas = screen.surface
    for x in range(0, canvas.get_width(), 3):
        canvas.fill((x % 256, shade, (x * 7) % 256), (x, 0, 3, canvas.get_height()))
    canvas.fill((shade, 255 - shade, 40), (50, 60, 70, 80))


@pytest.mark.parametrize(
    "window_size", [(672, 864), (701, 900), (800, 600), (223, 288), (1344, 1728)]
)
def test_present_draws_exactly_what_a_fresh_scaled_copy_would(
    window_size: tuple[int, int],
) -> None:
    screen = VirtualScreen()
    window = pygame.Surface(window_size)
    for shade in (10, 200):  # the kept buffer shows the new canvas, not the old one
        _patterned_canvas(screen, shade)
        window.fill("red")
        screen.present(window)

        expected = pygame.Surface(window_size)
        expected.fill("black")
        viewport = VirtualScreen.viewport(window_size)
        if viewport.width:
            expected.blit(pygame.transform.scale(screen.surface, viewport.size), viewport)
        assert pygame.image.tobytes(window, "RGB") == pygame.image.tobytes(expected, "RGB")


def test_present_scales_into_one_kept_buffer_until_the_size_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    targets: list[pygame.Surface] = []
    scale = pygame.transform.scale

    def spy(
        surface: pygame.Surface, size: tuple[int, int], dest_surface: pygame.Surface | None = None
    ) -> pygame.Surface:
        assert dest_surface is not None, "a new scaled surface was made for one frame"
        targets.append(dest_surface)
        return scale(surface, size, dest_surface)

    monkeypatch.setattr(pygame.transform, "scale", spy)
    screen = VirtualScreen()
    small, large = pygame.Surface((672, 864)), pygame.Surface((900, 1200))
    for window in (small, small, large, large, small):
        screen.present(window)
    assert targets[0] is targets[1]
    assert targets[2] is targets[3]
    assert targets[1] is not targets[2]
    assert [target.get_size() for target in targets] == [
        (672, 864),
        (672, 864),
        (896, 1152),
        (896, 1152),
        (672, 864),
    ]


type _Request = tuple[tuple[int, int], int, int]


def _stand_in_display(
    monkeypatch: pytest.MonkeyPatch, refusal: str, refresh_rate: int = 75
) -> list[_Request]:
    """Replace the display with one that refuses vsync in the given way; return its requests.

    ``refusal`` is ``"none"`` (vsync works), ``"error"`` (opening with vsync fails),
    ``"software"`` (pygame warns that only a software renderer exists) or ``"ignored"`` (the
    window opens with vsync switched off).
    """
    requests: list[_Request] = []

    def set_mode(size: tuple[int, int], flags: int = 0, vsync: int = 0) -> pygame.Surface:
        requests.append((size, flags, vsync))
        if vsync and refusal == "error":
            raise pygame.error("could not enable vsync")
        if vsync and refusal == "software":
            warnings.warn("no fast renderer available", Warning, stacklevel=2)
        return pygame.Surface(size)

    monkeypatch.setattr(pygame.display, "set_mode", set_mode)
    monkeypatch.setattr(pygame.display, "is_vsync", lambda: refusal in {"none", "software"})
    monkeypatch.setattr(pygame.display, "get_current_refresh_rate", lambda: refresh_rate)
    return requests


@pytest.mark.filterwarnings("error")
def test_open_window_uses_vsync_where_the_display_supports_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = _stand_in_display(monkeypatch, "none", refresh_rate=144)
    window, mode = open_window((448, 576), pygame.RESIZABLE)
    assert window.get_size() == (448, 576)
    assert mode == DisplayMode(vsync=True, refresh_rate=144)
    assert requests == [((448, 576), pygame.RESIZABLE, 1)]


@pytest.mark.filterwarnings("error")
@pytest.mark.parametrize("refusal", ["error", "software", "ignored"])
def test_open_window_opens_without_vsync_where_the_display_cannot_do_it(
    monkeypatch: pytest.MonkeyPatch, refusal: str
) -> None:
    requests = _stand_in_display(monkeypatch, refusal)
    window, mode = open_window((448, 576), pygame.RESIZABLE)
    assert window.get_size() == (448, 576)
    assert mode == DisplayMode(vsync=False, refresh_rate=75)
    assert requests == [((448, 576), pygame.RESIZABLE, 1), ((448, 576), pygame.RESIZABLE, 0)]


def test_an_unknown_refresh_rate_is_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    _stand_in_display(monkeypatch, "none")

    def no_window() -> int:
        raise pygame.error("no open window")

    monkeypatch.setattr(pygame.display, "get_current_refresh_rate", no_window)
    assert open_window((224, 288), 0)[1] == DisplayMode(vsync=True, refresh_rate=0)


@pytest.mark.filterwarnings("error")
def test_the_headless_display_opens_a_plain_window_without_a_warning() -> None:
    # The test display has only a software renderer, so vsync is refused quietly.
    try:
        window, mode = open_window((224, 288), pygame.RESIZABLE)
        assert window.get_size() == (224, 288)
        assert window.get_flags() & pygame.RESIZABLE
        assert not mode.vsync
        assert not pygame.display.is_vsync()
    finally:
        pygame.display.quit()


class _Time:
    """A clock the test moves by hand, and a frame cap that records the rates it was given."""

    def __init__(self) -> None:
        self.now = 100.0
        self.caps: list[int] = []

    def read(self) -> float:
        return self.now

    def cap(self, rate: int) -> int:
        self.caps.append(rate)
        return 0

    def pacer(self, mode: DisplayMode) -> FramePacer:
        return FramePacer(mode, now=self.read, cap=self.cap)


_TICK = 1 / TICKS_PER_SECOND


def test_without_vsync_the_pacer_caps_each_frame_and_returns_the_measured_time() -> None:
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=False, refresh_rate=60))
    for measured in (_TICK - 0.0003, 0.020):  # never rounded to whole ticks
        clock.now += measured
        assert pacer.end_frame() == pytest.approx(measured)
    assert clock.caps == [TICKS_PER_SECOND, TICKS_PER_SECOND]
    assert not pacer.vsync


@pytest.mark.parametrize(
    ("measured", "counted"),
    [
        (_TICK + 0.0004, _TICK),  # timer jitter: exactly one tick
        (_TICK - 0.0004, _TICK),
        (2 * _TICK + 0.0003, 2 * _TICK),  # a missed refresh: exactly two
        (_TICK / 2 + 0.0002, _TICK / 2),  # a 120 Hz display: exactly half a tick
        (0.0123, 0.0123),  # far from a half tick (an 81 Hz display): as measured
        (_TICK + 0.0011, _TICK + 0.0011),  # a real hiccup is kept
    ],
)
def test_with_vsync_the_pacer_only_measures_and_counts_near_whole_frames_exactly(
    measured: float, counted: float
) -> None:
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=True, refresh_rate=60))
    clock.now += measured
    assert pacer.end_frame() == pytest.approx(counted, abs=1e-12)
    assert not clock.caps


def test_jittery_vsync_frames_give_exactly_one_tick_each() -> None:
    # The first frame lands the stepper right on a tick boundary, where jitter would otherwise
    # alternate zero and two ticks per frame.
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=True, refresh_rate=60))
    stepper = FixedStepper()
    clock.now += _TICK
    assert stepper.advance(pacer.end_frame()) == 1
    ticks = []
    for frame in range(600):
        clock.now += _TICK + (0.0004 if frame % 2 else -0.0004)
        ticks.append(stepper.advance(pacer.end_frame()))
    assert ticks == [1] * 600


def _vsync_ticks(frame_lengths: list[float], first: float) -> list[int]:
    """Return the ticks each vsync frame runs, after a ``first`` frame that sets the phase."""
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=True, refresh_rate=60))
    stepper = FixedStepper()
    clock.now += first
    stepper.advance(pacer.end_frame())
    ticks = []
    for length in frame_lengths:
        clock.now += length
        ticks.append(stepper.advance(pacer.end_frame()))
    return ticks


def test_time_held_back_by_snapping_is_handed_over_later() -> None:
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=True, refresh_rate=60))
    measured = [_TICK + 0.0004] * 9
    given = []
    for length in measured:
        clock.now += length
        given.append(pacer.end_frame())
    assert given[0] == pytest.approx(_TICK, abs=1e-12)
    assert sum(given) == pytest.approx(sum(measured), abs=VSYNC_SNAP_S)


def test_a_59_94_hz_display_keeps_real_time_with_a_rare_double_tick() -> None:
    # 100 seconds of a display that refreshes slightly slower than the game ticks: the game
    # stays in real time with one extra tick about every 17 seconds, and never repeats a frame.
    frames = 5994
    ticks = _vsync_ticks([1001 / 60_000] * frames, first=_TICK / 2)
    assert ticks.count(0) == 0
    assert ticks.count(2) == 6
    assert sum(ticks) == frames + 6


def test_jitter_beyond_the_tolerance_does_not_make_the_ticks_wander() -> None:
    # Wake-ups up to 2 ms late. The first frame puts the stepper halfway between ticks; since
    # no time is lost or gained, the jitter never carries it to a tick boundary.
    rng = random.Random(5)
    late = [rng.uniform(0, 0.002) for _ in range(6001)]
    lengths = [_TICK + now - before for before, now in itertools.pairwise(late)]
    assert _vsync_ticks(lengths, first=_TICK / 2) == [1] * 6000


def test_the_pacer_stops_trusting_vsync_that_does_not_wait() -> None:
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=True, refresh_rate=60))
    trusted = []
    for _ in range(VSYNC_CHECK_FRAMES):
        clock.now += 0.001  # a thousand frames a second on a 60 Hz display
        pacer.end_frame()
        trusted.append(pacer.vsync)
    # Checked once enough frames have passed; from then on the pacer caps the frame rate.
    assert trusted == [True] * (VSYNC_CHECK_FRAMES - 1) + [False]
    clock.now += 0.001
    assert pacer.end_frame() == pytest.approx(0.001)
    assert clock.caps == [TICKS_PER_SECOND]


@pytest.mark.parametrize("refresh_rate", [60, 144, 0])
def test_the_pacer_keeps_vsync_that_waits_for_the_display(refresh_rate: int) -> None:
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=True, refresh_rate=refresh_rate))
    for _ in range(3 * VSYNC_CHECK_FRAMES):
        clock.now += 1 / (refresh_rate or TICKS_PER_SECOND)  # unknown: the tick rate
        pacer.end_frame()
    assert pacer.vsync
    assert not clock.caps


def test_the_pacer_follows_a_reopened_window_and_counts_the_time_it_took() -> None:
    clock = _Time()
    pacer = clock.pacer(DisplayMode(vsync=False, refresh_rate=60))
    clock.now += _TICK
    pacer.end_frame()
    clock.now += 0.25  # opening the new window
    pacer.use_display(DisplayMode(vsync=True, refresh_rate=60))
    assert pacer.vsync
    assert pacer.end_frame() == pytest.approx(0.25)
    assert clock.caps == [TICKS_PER_SECOND]
    pacer.use_display(DisplayMode(vsync=False, refresh_rate=60))
    clock.now += _TICK
    pacer.end_frame()
    assert clock.caps == [TICKS_PER_SECOND, TICKS_PER_SECOND]
