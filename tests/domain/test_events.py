from dataclasses import is_dataclass

import pytest

from pacman.core.events import EventBus
from pacman.core.geometry import PixelPos
from pacman.domain.enums import BonusKind, GhostId, GhostMode, PelletKind
from pacman.domain.events import (
    BonusEaten,
    BonusExpired,
    BonusSpawned,
    DomainEvent,
    EnergizerEaten,
    ExtraLifeAwarded,
    FrightEnded,
    FrightFlashing,
    FrightStarted,
    GameOver,
    GhostEaten,
    GhostRevived,
    LevelCleared,
    ModeChanged,
    PelletEaten,
    PlayerDied,
)

_POSITION = PixelPos(3, 4)


@pytest.mark.parametrize(
    "event",
    [
        PelletEaten(kind=PelletKind.DOT, points=10, position=_POSITION),
        EnergizerEaten(position=_POSITION),
        FrightStarted(duration_ticks=60),
        FrightFlashing(),
        FrightEnded(),
        GhostEaten(ghost=GhostId.CHASER, points=200, position=_POSITION),
        GhostRevived(ghost=GhostId.CHASER, position=_POSITION),
        ModeChanged(mode=GhostMode.CHASE),
        PlayerDied(position=_POSITION),
        LevelCleared(level=1),
        BonusSpawned(kind=BonusKind.CHERRY, position=_POSITION),
        BonusEaten(kind=BonusKind.CHERRY, points=100, position=_POSITION),
        BonusExpired(kind=BonusKind.CHERRY, position=_POSITION),
        ExtraLifeAwarded(lives=3),
        GameOver(score=100),
    ],
)
def test_domain_events_are_frozen_dataclasses(event: object) -> None:
    assert is_dataclass(event)
    assert vars(type(event))["__dataclass_params__"].frozen
    assert isinstance(event, DomainEvent)


def test_bus_delivers_ghost_eaten_payload() -> None:
    bus = EventBus()
    received: list[tuple[GhostId, int, PixelPos]] = []

    def show_points(event: GhostEaten) -> None:
        received.append((event.ghost, event.points, event.position))

    bus.subscribe(GhostEaten, show_points)
    bus.publish(GhostEaten(GhostId.CHASER, 200, _POSITION))
    assert received == [(GhostId.CHASER, 200, _POSITION)]
