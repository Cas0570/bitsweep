from __future__ import annotations

import pygame

from pacman.config.constants import SPRITE_ANCHOR_X, SPRITE_ANCHOR_Y
from pacman.core.direction import Direction
from pacman.domain.actors.actor import Actor
from pacman.domain.actors.ghosts.ghost import Ghost
from pacman.domain.actors.player import Player
from pacman.domain.enums import GhostId
from pacman.domain.fright import FrightController
from pacman.rendering.animation import Animation
from pacman.rendering.sprite_sheet import SpriteSheet
from pacman.resources.theme import Theme


class _MovementClips:
    """Draw an actor's per-direction movement clip, advancing it only while it moves."""

    def __init__(self, actor: Actor, theme: Theme, key_prefix: str) -> None:
        self._actor = actor
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        animations = theme.manifest.animations
        self._clips = {
            direction: Animation(sheet, animations[f"{key_prefix}.{direction.name.lower()}"])
            for direction in Direction
        }
        self._last_position = actor.position

    def update(self) -> None:
        """Advance the clip once per tick, only while the actor actually moves."""
        position = self._actor.position
        if position != self._last_position:
            self._clips[self._actor.direction].tick()
            self._last_position = position

    def draw(self, surface: pygame.Surface) -> None:
        """Blit the current frame anchored on the actor's center point."""
        _blit_anchored(surface, self._clips[self._actor.direction], self._actor)


def _blit_anchored(surface: pygame.Surface, clip: Animation, actor: Actor) -> None:
    """Blit the clip's current frame anchored on the actor's center point.

    The 16 px frame's top-left corner sits SPRITE_ANCHOR_X px left of and SPRITE_ANCHOR_Y px
    above that point.
    """
    position = actor.position
    surface.blit(clip.current_frame, (position.x - SPRITE_ANCHOR_X, position.y - SPRITE_ANCHOR_Y))


class PlayerView:
    """Draw the player's movement clip for his facing direction, or the death clip.

    While a round starts (READY, until the first step) the optional ``player.round``
    frame shows the full circle; without that key the movement clip is used.
    """

    def __init__(self, player: Player, theme: Theme) -> None:
        self._player = player
        self._clips = _MovementClips(player, theme, "player.move")
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        self._death = Animation(sheet, theme.manifest.animations["player.death"])
        self._dying = False
        round_clip = theme.manifest.animations.get("player.round")
        self._round = Animation(sheet, round_clip) if round_clip is not None else None
        self._start = player.position
        self._waiting = False

    def update_ready(self, ready: bool) -> None:
        """Show the full-circle frame while a round starts, until the player first moves.

        Args:
            ready: Whether the game phase is READY this tick.
        """
        if ready:
            self._start = self._player.position
            self._waiting = True
        elif self._player.position != self._start:
            self._waiting = False

    def update_death(self, dying: bool) -> None:
        """Advance the ``player.death`` clip one tick while dying; restart it otherwise.

        Args:
            dying: Whether the game phase plays the death animation this tick.
        """
        if dying:
            # The first dying tick shows frame 0, so every frame plays for its full
            # ticks_per_frame.
            if self._dying:
                self._death.tick()
        else:
            self._death.reset()
        self._dying = dying

    def update(self) -> None:
        """Advance the clip once per tick, only while the player actually moves."""
        self._clips.update()

    def draw(self, surface: pygame.Surface) -> None:
        """Blit the current frame anchored on the player's center point."""
        if self._dying:
            _blit_anchored(surface, self._death, self._player)
        elif self._waiting and self._round is not None:
            _blit_anchored(surface, self._round, self._player)
        else:
            self._clips.draw(surface)


class GhostView:
    """Draw a ghost's ``ghost.<id>.move.<dir>`` clip, or the shared fright and eyes clips.

    A frightened ghost shows ``ghost.frightened``; near the end of the fright time it
    alternates with ``ghost.flashing`` whenever the fright controller says to show the
    alternate look. An eaten ghost shows ``ghost.eyes.<dir>`` until it is revived in the
    ghost house.
    """

    def __init__(
        self, ghost_id: GhostId, ghost: Ghost, theme: Theme, fright: FrightController
    ) -> None:
        self._ghost = ghost
        self._fright = fright
        self._clips = _MovementClips(ghost, theme, f"ghost.{ghost_id.name.lower()}.move")
        self._eyes = _MovementClips(ghost, theme, "ghost.eyes")
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        animations = theme.manifest.animations
        self._frightened = Animation(sheet, animations["ghost.frightened"])
        self._flashing = Animation(sheet, animations["ghost.flashing"])

    def update(self) -> None:
        """Advance the movement clip while the ghost moves and the fright clips every tick."""
        self._clips.update()
        self._eyes.update()
        self._frightened.tick()
        self._flashing.tick()

    def draw(self, surface: pygame.Surface) -> None:
        """Blit the current frame anchored on the ghost's center point."""
        if self._ghost.is_eyes:
            self._eyes.draw(surface)
            return
        if not self._ghost.is_frightened:
            self._clips.draw(surface)
            return
        clip = self._flashing if self._fright.shows_alternate_look else self._frightened
        _blit_anchored(surface, clip, self._ghost)
