from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

from pacman.core.geometry import PixelPos
from pacman.domain.enums import BonusKind, GhostId, GhostMode, PelletKind


@dataclass(frozen=True, slots=True)
class DomainEvent(ABC):  # noqa: B024 - Marker base for event values.
    """An immutable notification returned by the simulation."""

    @property
    def awarded_points(self) -> int:
        """Return the points this event adds to the score; 0 by default."""
        return 0


@dataclass(frozen=True, slots=True)
class PelletEaten(DomainEvent):
    """A pellet was collected and points were awarded."""

    kind: PelletKind
    points: int
    position: PixelPos

    @property
    def awarded_points(self) -> int:
        """Return this event's points."""
        return self.points


@dataclass(frozen=True, slots=True)
class EnergizerEaten(DomainEvent):
    """An energizer was collected."""

    position: PixelPos


@dataclass(frozen=True, slots=True)
class FrightStarted(DomainEvent):
    """The frightened period started for the given duration in ticks."""

    duration_ticks: int


@dataclass(frozen=True, slots=True)
class FrightFlashing(DomainEvent):
    """Frightened ghosts entered the flashing phase."""


@dataclass(frozen=True, slots=True)
class FrightEnded(DomainEvent):
    """The frightened period ended."""


@dataclass(frozen=True, slots=True)
class GhostEaten(DomainEvent):
    """A frightened ghost was eaten and points were awarded."""

    ghost: GhostId
    points: int
    position: PixelPos

    @property
    def awarded_points(self) -> int:
        """Return this event's points."""
        return self.points


@dataclass(frozen=True, slots=True)
class GhostRevived(DomainEvent):
    """A ghost finished reviving."""

    ghost: GhostId
    position: PixelPos


@dataclass(frozen=True, slots=True)
class ModeChanged(DomainEvent):
    """The scheduled mode switched to the given mode."""

    mode: GhostMode


@dataclass(frozen=True, slots=True)
class PlayerDied(DomainEvent):
    """The player died at the given position."""

    position: PixelPos


@dataclass(frozen=True, slots=True)
class LevelCleared(DomainEvent):
    """The player completed the given level."""

    level: int


@dataclass(frozen=True, slots=True)
class BonusSpawned(DomainEvent):
    """A bonus item appeared in the maze."""

    kind: BonusKind
    position: PixelPos


@dataclass(frozen=True, slots=True)
class BonusEaten(DomainEvent):
    """A bonus item was collected and points were awarded."""

    kind: BonusKind
    points: int
    position: PixelPos

    @property
    def awarded_points(self) -> int:
        """Return this event's points."""
        return self.points


@dataclass(frozen=True, slots=True)
class BonusExpired(DomainEvent):
    """An uncollected bonus item disappeared."""

    kind: BonusKind
    position: PixelPos


@dataclass(frozen=True, slots=True)
class ExtraLifeAwarded(DomainEvent):
    """The player gained an extra life, bringing the count to the given total."""

    lives: int


@dataclass(frozen=True, slots=True)
class GameOver(DomainEvent):
    """The game ended with the given final score."""

    score: int
