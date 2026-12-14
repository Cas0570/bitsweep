from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from bitsweep.config.constants import (
    DOT_PAUSE_TICKS,
    DOT_POINTS,
    ENERGIZER_PAUSE_TICKS,
    ENERGIZER_POINTS,
    PLAYER_START,
    RNG_SEED,
)
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import TilePos
from bitsweep.core.intent import Intent
from bitsweep.core.rng import GameRng, RngSnapshot
from bitsweep.domain.actors.ghosts.factory import create_ghosts, reset_ghosts
from bitsweep.domain.actors.ghosts.ghost import Ghost
from bitsweep.domain.actors.player import Player
from bitsweep.domain.bonus import BonusItem
from bitsweep.domain.collision import CollisionResolver
from bitsweep.domain.context import TickContext
from bitsweep.domain.enums import GhostId, GhostMode, PelletKind
from bitsweep.domain.events import DomainEvent, EnergizerEaten, GhostEaten, PelletEaten
from bitsweep.domain.fright import FrightController
from bitsweep.domain.ghost_house import GhostHouse, GhostHouseSnapshot
from bitsweep.domain.levels import LevelSpec, level_spec
from bitsweep.domain.maze import Maze
from bitsweep.domain.mode_controller import ModeController, ModeTimerSnapshot
from bitsweep.domain.pellets import PelletField
from bitsweep.domain.scoring import ScoreKeeper

# Points per pellet kind, and how many ticks the player stops moving after eating one.
_POINTS: Final = MappingProxyType(
    {PelletKind.DOT: DOT_POINTS, PelletKind.ENERGIZER: ENERGIZER_POINTS}
)
_PAUSE_TICKS: Final = MappingProxyType(
    {PelletKind.DOT: DOT_PAUSE_TICKS, PelletKind.ENERGIZER: ENERGIZER_PAUSE_TICKS}
)


class World:
    """Aggregate the maze, pellets, player and ghosts and run one PLAYING tick at a time."""

    def __init__(
        self,
        maze: Maze,
        level: int = 1,
        rng: GameRng | None = None,
        scores: ScoreKeeper | None = None,
    ) -> None:
        """Fill the maze's pellets and place the player and ghosts at their start poses.

        Args:
            maze: The maze layout to play in.
            level: The 1-based level number.
            rng: The game RNG; a ``GameRng(RNG_SEED)`` when omitted. It is
                re-seeded here and at the start of every level and life, so each one
                replays the same random sequence and patterns work.
            scores: The game's score and lives, carried across levels; a new
                ``ScoreKeeper`` when omitted.
        """
        self.__maze = maze
        self.__level_number = level
        self.__level = level_spec(level)
        self.__rng = rng if rng is not None else GameRng(RNG_SEED)
        self.__rng.reseed()
        self.__pellets = PelletField.from_maze(maze)
        self.__player = Player(PLAYER_START, Direction.LEFT)
        self.__modes = ModeController(level)
        self.__fright = FrightController(level)
        self.__ghosts = create_ghosts()
        self.__house = GhostHouse(level)
        self.__bonus = BonusItem(level)
        self.__collisions = CollisionResolver()
        self.__scores = scores if scores is not None else ScoreKeeper()
        self.__eaten: tuple[GhostEaten, ...] = ()
        self.__player_caught = False
        self.__invincible = False

    @property
    def invincible(self) -> bool:
        """Return whether lethal ghost touches are ignored (debug aid)."""
        return self.__invincible

    @invincible.setter
    def invincible(self, value: bool) -> None:
        self.__invincible = value

    @property
    def maze(self) -> Maze:
        """Return the maze layout."""
        return self.__maze

    @property
    def level_number(self) -> int:
        """Return the 1-based, unbounded level number."""
        return self.__level_number

    @property
    def level(self) -> LevelSpec:
        """Return the current level's parameters."""
        return self.__level

    @property
    def pellets(self) -> PelletField:
        """Return the live pellet field."""
        return self.__pellets

    @property
    def player(self) -> Player:
        """Return the player actor."""
        return self.__player

    @property
    def ghosts(self) -> Mapping[GhostId, Ghost]:
        """Return the ghosts by id, in processing order: chaser, ambusher, flanker, shy."""
        return MappingProxyType(self.__ghosts)

    @property
    def mode(self) -> GhostMode:
        """Return the current scheduled scatter/chase mode."""
        return self.__modes.mode

    @property
    def fright(self) -> FrightController:
        """Return the fright timer, for views that show frightened and flashing ghosts."""
        return self.__fright

    @property
    def bonus(self) -> BonusItem:
        """Return the bonus item; game flow calls ``remove`` on death and level end."""
        return self.__bonus

    def ghost_targets(self) -> Mapping[GhostId, TilePos]:
        """Return each ghost's current target tile for this tick's state."""
        ctx = self.__context()
        return MappingProxyType(
            {ghost_id: ghost.target_tile(ctx) for ghost_id, ghost in self.__ghosts.items()}
        )

    def mode_timer_snapshot(self) -> ModeTimerSnapshot:
        """Return a copy of the scatter/chase schedule and the timer's progress through it."""
        return self.__modes.snapshot()

    def ghost_house_snapshot(self) -> GhostHouseSnapshot:
        """Return a copy of the ghost house's limits, waiting ghosts, counters and idle timer."""
        return self.__house.snapshot()

    def rng_snapshot(self) -> RngSnapshot:
        """Return a copy of the game RNG's seed and position; drawing is unaffected."""
        return self.__rng.snapshot()

    @property
    def eaten_ghosts(self) -> tuple[GhostEaten, ...]:
        """Return the ghosts eaten in the latest tick, in personality order."""
        return self.__eaten

    @property
    def is_player_caught(self) -> bool:
        """Return whether a ghost killed the player in the latest tick."""
        return self.__player_caught

    @property
    def ghosts_eaten_since_energizer(self) -> int:
        """Return how many ghosts were eaten since the last energizer; it picks the next points."""
        return self.__collisions.eaten_since_energizer

    @property
    def scores(self) -> ScoreKeeper:
        """Return the game's score, lives and high score."""
        return self.__scores

    def step(self, intent: Intent) -> list[DomainEvent]:
        """Run one PLAYING tick and return its events.

        The order is: input, timers, player and pellet, house release, ghosts in
        personality order, collisions, bonus item, scoring.
        """
        # Step 1: read the input intent.
        if intent.direction is not None:
            self.__player.set_desired(intent.direction)
        # Step 2: advance the timers. The mode timer goes first; it is paused during a fright,
        # and a fright that ends this tick resumes it from the next tick. Swapping the two calls
        # would let the mode timer count the fright's last tick.
        events = self.__advance_mode_timer()
        events.extend(self.__advance_fright_timer())
        # Tiles at the start of the tick, so a player and ghost that swap tiles still collide.
        player_before = self.__player.tile
        ghosts_before = {ghost_id: ghost.tile for ghost_id, ghost in self.__ghosts.items()}
        # Step 3: move the player (Player skips movement during eating pauses)
        # and eat the pellet on his tile; an energizer starts a fright.
        self.__player.tick(self.__context())
        pellet_events = self.__eat_pellet()
        events.extend(pellet_events)
        self.__eaten, self.__player_caught = (), False
        if self.__pellets.is_cleared:
            # Eating the last pellet ends the tick at once: no ghost moves or collides, so the
            # level clears even if a ghost would have caught the player.
            return [*events, *self.__scores.award(events)]
        # Step 4: ghost-house release logic. A pellet tick resets the idle timer instead of
        # advancing it, so the two house calls are alternatives, not a sequence.
        self.__release(self.__house.on_pellet_eaten() if pellet_events else self.__house.tick())
        # Step 5: move each ghost in personality order; each sees the moves before it.
        self.__move_ghosts()
        # Step 6: resolve collisions in personality order.
        events.extend(
            self.__collisions.resolve(
                self.__player,
                player_before,
                self.__ghosts,
                ghosts_before,
                invincible=self.__invincible,
            )
        )
        self.__eaten = self.__collisions.last_eaten
        self.__player_caught = self.__collisions.caught_player
        # Step 7: bonus item pickup and lifetime, then a spawn check against
        # BONUS_SPAWN_PELLETS. A caught player freezes everything: no pickup.
        if not self.__player_caught:
            events.extend(self.__advance_bonus(spawn_check=bool(pellet_events)))
        # Points from pellets, eaten ghosts and the bonus item; reaching EXTRA_LIFE_SCORE awards
        # the extra life.
        events.extend(self.__scores.award(events))
        # Step 8: emit the tick's events.
        return events

    def restart_life(self) -> None:
        """Start a new life after one was lost.

        Pellets stay eaten; the actors return to their start poses, the house
        starts its global counter, Elroy is suspended, the mode schedule and the
        fright stop and restart, the RNG is re-seeded and the bonus item
        disappears.
        """
        self.__reset_actors(self.__level_number)
        self.__release(self.__house.on_life_lost())
        self.suspend_elroy()
        self.__bonus.remove()

    def start_level(self, level: int) -> None:
        """Start ``level`` with the score and lives carried over.

        The pellets are refilled, the level's parameters apply, the actors return
        to their start poses, house counters reset, Elroy is no longer suspended,
        the mode schedule restarts, the RNG is re-seeded and the bonus item is
        removed with both spawns re-armed.

        Args:
            level: The 1-based level number; unbounded.

        Raises:
            ValueError: if ``level`` is below 1.
        """
        self.__level = level_spec(level)  # validates the level first
        self.__level_number = level
        self.__pellets.reset()
        self.__reset_actors(level)
        for ghost in self.__ghosts.values():
            ghost.resume_elroy()
        self.__release(self.__house.restart_level(level))
        self.__bonus.reset(level)

    def suspend_elroy(self) -> None:
        """Suspend Elroy after the player lost a life.

        Elroy resumes, based on pellets remaining, when the shy ghost starts
        leaving the house.
        """
        for ghost in self.__ghosts.values():
            ghost.suspend_elroy()

    def __reset_actors(self, level: int) -> None:
        """Return the actors to their start poses and restart the level's timers and RNG."""
        self.__player.reset(PLAYER_START, Direction.LEFT)
        reset_ghosts(self.__ghosts)
        self.__modes.restart(level)
        self.__fright.reset(level)
        self.__rng.reseed()
        self.__eaten, self.__player_caught = (), False

    def __release(self, ghost_ids: tuple[GhostId, ...]) -> None:
        """Let the ghosts the house returned leave it."""
        for ghost_id in ghost_ids:
            self.__ghosts[ghost_id].release()
            # After a lost life the chaser's Elroy speed-up stays off until the shy ghost
            # starts leaving the house.
            if ghost_id is GhostId.SHY:
                for ghost in self.__ghosts.values():
                    ghost.resume_elroy()

    def __move_ghosts(self) -> None:
        """Move each ghost; revived ghosts wait under the house rules again.

        The ``TickContext`` is rebuilt for each ghost on purpose: the flanker then
        aims from the chaser's tile after the chaser moved this tick.
        """
        revived: list[GhostId] = []
        for ghost_id, ghost in self.__ghosts.items():
            was_waiting = ghost.is_waiting
            ghost.tick(self.__context())
            if ghost.is_waiting and not was_waiting:
                revived.append(ghost_id)
        # The personal counter usually already reached its limit,
        # so the house releases the ghost again at once. The chaser never waits.
        for ghost_id in revived:
            self.__release(self.__house.admit(ghost_id))

    def __advance_bonus(self, *, spawn_check: bool) -> list[DomainEvent]:
        """Run the bonus item's tick and, after a pellet, its spawn check."""
        events: list[DomainEvent] = []
        bonus_event = self.__bonus.tick(self.__player.tile)
        if bonus_event is not None:
            events.append(bonus_event)
        if spawn_check:
            spawned = self.__bonus.on_pellets_eaten(self.__pellets.eaten_count, self.__rng)
            if spawned is not None:
                events.append(spawned)
        return events

    def __advance_mode_timer(self) -> list[DomainEvent]:
        """Tick the scatter/chase timer.

        A mode change makes the ghosts roaming the maze reverse; ghosts in the house
        remember it and leave facing right instead of left.
        """
        mode_change = self.__modes.tick()
        if mode_change is None:
            return []
        for ghost in self.__ghosts.values():
            ghost.on_mode_change()
        return [mode_change]

    def __advance_fright_timer(self) -> list[DomainEvent]:
        """Tick a running fright; at its end the ghosts and the mode timer resume."""
        event = self.__fright.tick()
        if event is None:
            return []
        if not self.__fright.is_active:
            for ghost in self.__ghosts.values():
                ghost.on_fright_end()
            self.__modes.resume()
        return [event]

    def __start_fright(self) -> list[DomainEvent]:
        """Start or restart the fright and reverse the ghosts."""
        started = self.__fright.start()
        self.__collisions.on_energizer()  # The ghost combo restarts at 200 points.
        for ghost in self.__ghosts.values():
            ghost.on_energizer(frightens=started is not None)
        if started is None:
            return []  # No fright on this level; the ghosts only reverse.
        self.__modes.pause()
        return [started]

    def __eat_pellet(self) -> list[DomainEvent]:
        """Eat the pellet on the player's tile, if any, and start the eating pause."""
        kind = self.__pellets.eat(self.__player.tile)
        if kind is None:
            return []
        points = _POINTS[kind]
        self.__player.start_eating_pause(_PAUSE_TICKS[kind])
        position = self.__player.position
        events: list[DomainEvent] = [PelletEaten(kind, points, position)]
        if kind is PelletKind.ENERGIZER:
            events.append(EnergizerEaten(position))
            events.extend(self.__start_fright())
        return events

    def __context(self) -> TickContext:
        """Build the read-only view the actors see this tick."""
        return TickContext(
            maze=self.__maze,
            level=self.__level,
            global_mode=self.__modes.mode,
            fright_active=self.__fright.is_active,
            player_tile=self.__player.tile,
            player_direction=self.__player.direction,
            chaser_tile=self.__ghosts[GhostId.CHASER].tile,
            pellets_remaining=self.__pellets.remaining,
            rng=self.__rng,
        )
