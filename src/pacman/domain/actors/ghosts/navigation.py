"""Direction choice for ghosts: toward a target, or at random when frightened."""

from pacman.config.constants import TUNNEL_ROW
from pacman.core.direction import CLOCKWISE_ORDER, TIE_BREAK_ORDER, Direction
from pacman.core.geometry import PixelPos, TilePos
from pacman.core.rng import GameRng
from pacman.domain.maze import Maze


def neighbor(tile: TilePos, direction: Direction) -> TilePos:
    """Return the adjacent tile, wrapping horizontally through the tunnel.

    Args:
        tile: The tile to step from.
        direction: The direction of the step.

    Returns:
        The neighbouring tile, with the column wrapped on the tunnel row.
    """
    target = tile.step(direction)
    # The tunnel row is a 32-tile virtual ring (cols -2..29); wrap through the pixel centre so
    # the column lands back in that range.
    if direction.is_horizontal and target.row == TUNNEL_ROW:
        center = target.center
        target = PixelPos(Maze.wrap_x(center.x), center.y).tile
    return target


def choose_direction(
    maze: Maze,
    tile: TilePos,
    current: Direction,
    target: TilePos,
    *,
    block_up: bool,
) -> Direction:
    """Pick the direction a ghost takes at the center of ``tile``.

    Directions are tried in tie-break order, skipping the reverse of
    ``current``, blocked neighbours and, when ``block_up`` is set, UP. The
    direction whose neighbour is closest to ``target`` (squared distance) wins;
    ties keep the earlier direction.

    Args:
        maze: The maze that decides passability.
        tile: The decision tile.
        current: The ghost's direction of travel into ``tile``.
        target: The target tile; may lie off-screen or inside a wall.
        block_up: Whether UP is forbidden here (no-up tile in scatter/chase).

    Returns:
        The chosen direction, or ``current`` when no direction qualifies.
    """
    best = current
    best_distance: int | None = None
    for direction in TIE_BREAK_ORDER:
        if direction is current.opposite or (block_up and direction is Direction.UP):
            continue
        candidate = neighbor(tile, direction)
        if not maze.is_passable_for_ghost(candidate):
            continue
        distance = candidate.distance_sq(target)
        if best_distance is None or distance < best_distance:
            best, best_distance = direction, distance
    return best


def choose_random_direction(
    maze: Maze, tile: TilePos, current: Direction, rng: GameRng
) -> Direction:
    """Pick a frightened ghost's direction at the center of ``tile``.

    One draw from ``rng`` picks the starting direction in the clockwise list
    UP, RIGHT, DOWN, LEFT. A starting direction that is blocked or the reverse
    of ``current`` passes to the next one clockwise. No-up tiles do not apply.

    Args:
        maze: The maze that decides passability.
        tile: The decision tile.
        current: The ghost's direction of travel into ``tile``.
        rng: The injected game RNG.

    Returns:
        The chosen direction, or ``current`` when no direction qualifies.
    """
    # Always exactly one RNG draw per decision, even in a corridor, so the RNG sequence and
    # thus replays stay reproducible.
    start = rng.randrange(len(CLOCKWISE_ORDER))
    for offset in range(len(CLOCKWISE_ORDER)):
        direction = CLOCKWISE_ORDER[(start + offset) % len(CLOCKWISE_ORDER)]
        if direction is current.opposite:
            continue
        if maze.is_passable_for_ghost(neighbor(tile, direction)):
            return direction
    return current
