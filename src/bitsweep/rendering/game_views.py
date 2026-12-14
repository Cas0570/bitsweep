"""The views of a running game, shared by play and replay."""

from __future__ import annotations

import pygame

from bitsweep.domain.enums import GamePhaseKind
from bitsweep.domain.game_flow import GameFlow
from bitsweep.rendering.actor_views import GhostView, PlayerView
from bitsweep.rendering.bonus_view import BonusView
from bitsweep.rendering.hud_view import HudView
from bitsweep.rendering.maze_view import MazeView, PelletView
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme


class GameViews:
    """Animate and draw the maze, pellets, bonus item, actors and HUD of one ``GameFlow``."""

    def __init__(self, flow: GameFlow, theme: Theme, font: BitmapFont) -> None:
        """Build the views.

        Args:
            flow: The game to show.
            theme: The loaded theme.
            font: The theme font (HUD and bonus points).
        """
        world = flow.world
        self._flow = flow
        self._maze_view = MazeView(world.maze, theme)
        self._pellet_view = PelletView(world.pellets, theme)
        self._player_view = PlayerView(world.player, theme)
        self._ghost_views = [
            (ghost_id, GhostView(ghost_id, ghost, theme, world.fright))
            for ghost_id, ghost in world.ghosts.items()
        ]
        self._bonus_view = BonusView(world.bonus, theme, font)
        self._hud_view = HudView(flow, theme, font)
        self._tick = 0

    def update(self) -> None:
        """Advance the animations by one tick after the flow has ticked."""
        phase = self._flow.phase
        if phase.moves_actors:
            self._bonus_view.update()
            self._player_view.update()
            for _, ghost_view in self._ghost_views:
                ghost_view.update()
        # These run outside moves_actors: they must also see the frozen phases (READY, DYING,
        # LEVEL_CLEAR) in which the actors do not move.
        self._player_view.update_ready(phase.kind is GamePhaseKind.READY)
        self._player_view.update_death(phase.is_player_dying)
        self._maze_view.set_flashing(phase.is_maze_flashing)
        self._maze_view.update()
        self._tick += 1

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the maze, pellets, bonus item, player, ghosts and HUD."""
        self._maze_view.draw(surface)
        self._pellet_view.draw(surface, self._tick)
        self._bonus_view.draw(surface)
        phase = self._flow.phase
        if phase.player_visible:
            self._player_view.draw(surface)
        if phase.ghosts_visible:
            # While the game freezes for an eaten ghost, its points are drawn in its place.
            eaten = {event.ghost for event in phase.eaten_ghosts}
            for ghost_id, ghost_view in self._ghost_views:
                if ghost_id not in eaten:
                    ghost_view.draw(surface)
        self._hud_view.draw(surface, self._tick)
