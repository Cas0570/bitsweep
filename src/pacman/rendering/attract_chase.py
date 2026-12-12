"""The title screen's energizer chase: presentation only, no domain World."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pacman.config.constants import (
    GHOST_POINTS,
    SCREEN_WIDTH,
    SPRITE_ANCHOR_X,
    SPRITE_ANCHOR_Y,
    TILE_CENTER_OFFSET_Y,
    TILE_SIZE,
)
from pacman.core.geometry import PixelPos, TilePos
from pacman.domain.enums import GhostId, PelletKind
from pacman.domain.pellets import PelletField
from pacman.rendering.animation import Animation
from pacman.rendering.maze_view import PelletView
from pacman.rendering.points_popup import PointsPopup
from pacman.rendering.sprite_sheet import SpriteSheet

if TYPE_CHECKING:
    import pygame

    from pacman.rendering.text import BitmapFont
    from pacman.resources.theme import Theme

# Estimated presentation values; the original arcade data gives no numbers for the attract chase.
# Rows 19-21 hold the 16 px sprites (centre line = row 20 + 4 px, spanning pixel rows
# 156..172): clear of the last ghost row (its sprite ends at pixel 140) and of the pellet
# legend (row 23 starts at pixel 184).
CHASE_ROW = 20
CHASE_CENTER_Y = CHASE_ROW * TILE_SIZE + TILE_CENTER_OFFSET_Y  # actor centre y: 164 px
CHASE_ENERGIZER_COL = 4  # the energizer's tile column; the player eats it at its centre x
CHASE_GHOST_SPACING = 18  # px between the player and each ghost behind him
CHASE_FRIGHT_STEP_TICKS = 2  # a frightened ghost moves one px per this many ticks
CHASE_EATEN_FREEZE_TICKS = 30  # play stops while an eaten ghost's points show
CHASE_END_PAUSE_TICKS = 90  # empty row after the player has left, then the run is finished
_START_X = SCREEN_WIDTH + SPRITE_ANCHOR_X + 1  # player's centre x: just off the right edge
_ENERGIZER_X = CHASE_ENERGIZER_COL * TILE_SIZE + TILE_SIZE // 2  # the energizer's centre: 36 px
_ORDER = (GhostId.CHASER, GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY)
_LEFT, _RIGHT = "left", "right"


class AttractChase:
    """Run the arcade's attract chase on one row: ghosts chase the player to an energizer.

    The player runs left with the four ghosts behind him, eats the energizer, turns
    round and eats the now frightened ghosts one by one, each shown as its points.
    Then a pause and the run is ``finished``; it plays once (``reset`` rewinds it for
    another run; to loop, call ``reset`` when ``finished`` turns true). Everything is a
    function of ``update`` calls; ``draw`` has no side effects.
    """

    def __init__(self, theme: Theme, font: BitmapFont) -> None:
        """Cut the theme's clips and pellet sprite.

        Args:
            theme: The loaded theme (animations, ``pellet_sprites``, ``points``).
            font: The bitmap font the points popup falls back to.
        """
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        clips = theme.manifest.animations

        def clip(key: str) -> Animation:
            return Animation(sheet, clips[key])

        self._player = {d: clip(f"player.move.{d}") for d in (_LEFT, _RIGHT)}
        self._ghosts = [
            {d: clip(f"ghost.{g.name.lower()}.move.{d}") for d in (_LEFT, _RIGHT)} for g in _ORDER
        ]
        self._frightened = clip("ghost.frightened")
        self._popup = PointsPopup(theme, font)
        self._field = PelletField([(TilePos(CHASE_ENERGIZER_COL, CHASE_ROW), PelletKind.ENERGIZER)])
        self._pellet = PelletView(self._field, theme)
        self._clock = 0
        self.reset()

    @property
    def player_x(self) -> int:
        """Return the player's centre x in pixels."""
        return self._player_x

    @property
    def ghost_xs(self) -> tuple[int | None, ...]:
        """Return each ghost's centre x in order, or ``None`` once it is eaten."""
        return tuple(
            x if alive else None for x, alive in zip(self._ghost_x, self._alive, strict=True)
        )

    @property
    def energizer_eaten(self) -> bool:
        """Return whether the energizer is gone (the ghosts are frightened)."""
        return self._frightened_run

    @property
    def eaten_count(self) -> int:
        """Return how many ghosts this run has eaten."""
        return self._alive.count(False)

    @property
    def popup_points(self) -> int | None:
        """Return the points showing during the freeze, or ``None``."""
        return GHOST_POINTS[self._eaten_index] if self._freeze else None

    @property
    def finished(self) -> bool:
        """Return whether the run is over (the player has left and the pause has passed)."""
        return self._finished

    def reset(self) -> None:
        """Rewind to the initial state: player and ghosts off the right edge, energizer back."""
        self._player_x = _START_X
        self._ghost_x = [_START_X + CHASE_GHOST_SPACING * (n + 1) for n in range(len(_ORDER))]
        self._alive = [True] * len(_ORDER)
        self._frightened_run = False
        self._freeze = 0
        self._eaten_index = 0
        self._last_eaten = 0
        self._pause = 0
        self._finished = False
        self._phase_tick = 0
        self._field.reset()

    def update(self) -> None:
        """Advance the chase one tick."""
        self._clock += 1
        if self._finished:
            return
        if self._freeze:
            self._freeze -= 1
            return
        if self._pause:
            self._pause -= 1
            self._finished = not self._pause
            return
        self._phase_tick += 1
        if not self._frightened_run:
            self._advance_chase()
        else:
            self._advance_frightened()
        if self._frightened_run and not any(self._alive) and self._player_x > _START_X:
            self._pause = CHASE_END_PAUSE_TICKS

    def _advance_chase(self) -> None:
        self._player_x -= 1
        self._ghost_x = [x - 1 for x in self._ghost_x]
        for clips in (self._player, *self._ghosts):
            clips[_LEFT].tick()
        if self._player_x <= _ENERGIZER_X:
            self._field.eat(TilePos(CHASE_ENERGIZER_COL, CHASE_ROW))
            self._frightened_run = True

    def _advance_frightened(self) -> None:
        self._player_x += 1
        self._player[_RIGHT].tick()
        self._frightened.tick()
        if self._phase_tick % CHASE_FRIGHT_STEP_TICKS == 0:
            self._ghost_x = [x + 1 for x in self._ghost_x]
        for index, x in enumerate(self._ghost_x):
            if self._alive[index] and self._player_x >= x:
                self._eaten_index = self.eaten_count
                self._alive[index] = False
                self._last_eaten = index
                self._freeze = CHASE_EATEN_FREEZE_TICKS
                return

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the energizer, the ghosts, the player and any points popup."""
        self._pellet.draw(surface, self._clock)
        if self._pause:
            return
        if self._freeze:
            eaten = self._ghost_x[self._last_eaten]
            self._popup.draw(
                surface, GHOST_POINTS[self._eaten_index], PixelPos(eaten, CHASE_CENTER_Y)
            )
        else:
            self._blit(surface, self._player_frame(), self._player_x)
        for index, x in enumerate(self._ghost_x):
            if self._alive[index]:
                frame = (
                    self._frightened.current_frame
                    if self._frightened_run
                    else self._ghosts[index][_LEFT].current_frame
                )
                self._blit(surface, frame, x)

    def _player_frame(self) -> pygame.Surface:
        side = _RIGHT if self._frightened_run else _LEFT
        return self._player[side].current_frame

    @staticmethod
    def _blit(surface: pygame.Surface, frame: pygame.Surface, x: int) -> None:
        surface.blit(frame, (x - SPRITE_ANCHOR_X, CHASE_CENTER_Y - SPRITE_ANCHOR_Y))
