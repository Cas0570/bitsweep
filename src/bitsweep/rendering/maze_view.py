import pygame

from bitsweep.config.constants import (
    DOOR_HEIGHT_PX,
    ENERGIZER_BLINK_TICKS,
    MAZE_FLASH_COUNT,
    MAZE_FLASH_TICKS,
    SCREEN_COLS,
    SCREEN_HEIGHT,
    SCREEN_ROWS,
    SCREEN_WIDTH,
    TILE_SIZE,
)
from bitsweep.core.direction import Direction
from bitsweep.core.geometry import TilePos
from bitsweep.domain.enums import PelletKind
from bitsweep.domain.maze import Maze
from bitsweep.domain.pellets import PelletField
from bitsweep.domain.tile import TileType
from bitsweep.resources.manifest import PelletSprite
from bitsweep.resources.theme import Theme

# Presentation only: how many pixels deep inside the neighbouring wall tile the wall
# outline is drawn. 0 gives an 8 px visible corridor, 1 gives 10 px, 2 gives 12 px.
_WALL_INSET = 1
_ENERGIZER_RADIUS = TILE_SIZE // 2  # px: the circle energizer fills its 8 x 8 tile
# The level-clear flash: each flash is a bright and a normal phase of equal length (12 ticks).
_FLASH_PHASE_TICKS = MAZE_FLASH_TICKS // (MAZE_FLASH_COUNT * 2)


def _is_wall(maze: Maze, tile: TilePos) -> bool:
    return maze.tile_type(tile) is TileType.WALL


def _line_end(maze: Maze, tile: TilePos, side: Direction, toward: Direction) -> int:
    """Return how far a wall line reaches past (negative) or stops short of a tile end.

    ``side`` is the wall edge the line follows, ``toward`` the neighbour at one end.
    A wall there turns the outline outwards to its own line (convex corner), an
    open tile with open diagonal turns it inwards (concave), else it runs on.
    """
    if _is_wall(maze, tile.step(toward)):
        return -(_WALL_INSET + 1)
    if not _is_wall(maze, tile.step(toward).step(side)):
        return _WALL_INSET
    return 0


def _tile_outline(maze: Maze, tile: TilePos) -> set[tuple[int, int]]:
    """Return the wall-line pixels around one open tile.

    Lines sit ``_WALL_INSET`` pixels deep inside the neighbouring wall tile, so
    the open tile keeps all 8 pixels free and the visible corridor grows
    symmetrically, which keeps the 2 px dot centred.
    """
    left, top = tile.col * TILE_SIZE, tile.row * TILE_SIZE
    last = TILE_SIZE - 1
    # Pixel offsets from the open tile's top-left to the wall line just outside it on the
    # near (top/left) and far (bottom/right) side; negative = in the tile above or left.
    near, far = -1 - _WALL_INSET, TILE_SIZE + _WALL_INSET
    pixels: set[tuple[int, int]] = set()
    # (side, direction towards the line start, towards the line end, fixed coord, horizontal?)
    lines = (
        (Direction.UP, Direction.LEFT, Direction.RIGHT, top + near, True),
        (Direction.DOWN, Direction.LEFT, Direction.RIGHT, top + far, True),
        (Direction.LEFT, Direction.UP, Direction.DOWN, left + near, False),
        (Direction.RIGHT, Direction.UP, Direction.DOWN, left + far, False),
    )
    for side, start_dir, end_dir, fixed, horizontal in lines:
        if not _is_wall(maze, tile.step(side)):
            continue
        base = left if horizontal else top
        start = base + _line_end(maze, tile, side, start_dir)
        end = base + last - _line_end(maze, tile, side, end_dir)
        for i in range(start, end + 1):
            pixels.add((i, fixed) if horizontal else (fixed, i))
    return pixels


def _round_corners(outline: set[tuple[int, int]]) -> set[tuple[int, int]]:
    """Drop every pixel where the outline turns a right angle, leaving a diagonal step.

    The two remaining neighbours touch diagonally, so each square corner of the
    maze outline becomes a one pixel bevel that reads as rounded.
    """
    rounded = set()
    for x, y in outline:
        horizontal = ((x - 1, y) in outline) + ((x + 1, y) in outline)
        vertical = ((x, y - 1) in outline) + ((x, y + 1) in outline)
        if horizontal == 1 and vertical == 1:
            continue
        rounded.add((x, y))
    return rounded


def render_wall_art(maze: Maze, color: tuple[int, int, int]) -> pygame.Surface:
    """Render the generated wall outlines on a transparent maze-sized surface.

    This is the single source of the original wall style: ``MazeView`` falls back
    to it when a theme has no ``maze.png``; the synthetic test theme saves its
    result as its ``maze.png``, so both draw identical walls.
    """
    art = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    outline: set[tuple[int, int]] = set()
    for row in range(SCREEN_ROWS):
        for col in range(SCREEN_COLS):
            tile = TilePos(col, row)
            if maze.tile_type(tile) is not TileType.WALL:
                outline |= _tile_outline(maze, tile)
    for x, y in _round_corners(outline):
        if 0 <= x < SCREEN_WIDTH and 0 <= y < SCREEN_HEIGHT:
            art.set_at((x, y), (*color, 255))
    return art


class MazeView:
    """Draw the fixed maze in either of its cached wall palettes."""

    def __init__(self, maze: Maze, theme: Theme) -> None:
        self._normal = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT))
        self._bright = self._normal.copy()
        self._flashing = False
        self._flash_tick = 0

        colors = theme.colors
        for layer in (self._normal, self._bright):
            layer.fill(colors["background"])

        artwork = theme.maze_image
        if artwork is None:
            artwork = render_wall_art(maze, colors["wall"])
        self._draw_artwork(artwork, maze, theme)

    def _draw_artwork(self, image: pygame.Surface, maze: Maze, theme: Theme) -> None:
        """Draw wall artwork (a theme's maze.png or the generated outlines) and the door."""
        colors = theme.colors
        flash = pygame.mask.from_surface(image).to_surface(
            setcolor=colors["wall_flash"], unsetcolor=(0, 0, 0, 0)
        )
        self._normal.blit(image, (0, 0))
        self._bright.blit(flash, (0, 0))
        for row in range(SCREEN_ROWS):
            for col in range(SCREEN_COLS):
                tile = TilePos(col, row)
                if maze.tile_type(tile) is TileType.DOOR:
                    for layer in (self._normal, self._bright):
                        layer.fill(
                            colors["door"],
                            (
                                col * TILE_SIZE,
                                tile.center.y - DOOR_HEIGHT_PX // 2 + theme.manifest.door_offset_y,
                                TILE_SIZE,
                                DOOR_HEIGHT_PX,
                            ),
                        )

    def set_flashing(self, enabled: bool) -> None:
        """Start flashing from the bright phase or restore the normal palette."""
        if self._flashing != enabled:
            self._flashing = enabled
            self._flash_tick = 0

    def update(self) -> None:
        """Advance the wall flash by one simulation tick when enabled."""
        if self._flashing:
            self._flash_tick += 1

    def draw(self, surface: pygame.Surface) -> None:
        """Blit the static maze for the current wall palette."""
        bright = self._flashing and self._flash_tick // _FLASH_PHASE_TICKS % 2 == 0
        surface.blit(self._bright if bright else self._normal, (0, 0))


class PelletView:
    """Draw the pellets currently present in a live field.

    Dot size and offset and the energizer shape come from the theme's ``PelletStyle``; the
    default is a centred 2 px dot and a circle. Themes may also supply pellet sprites.
    """

    def __init__(self, pellets: PelletField, theme: Theme) -> None:
        self._pellets = pellets
        self._color = theme.colors["pellet"]
        self._style = theme.manifest.pellets
        sprites = theme.manifest.pellet_sprites
        self._dot = self._cut(theme, sprites.dot)
        self._energizer = self._cut(theme, sprites.energizer) or self._generated_energizer()

    @staticmethod
    def _cut(theme: Theme, sprite: PelletSprite | None) -> tuple[pygame.Surface, int, int] | None:
        if sprite is None:
            return None
        return theme.sprite_sheet.subsurface(sprite.rect).copy(), *sprite.offset

    def _generated_energizer(self) -> tuple[pygame.Surface, int, int]:
        image = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
        rows = self._style.energizer_rows
        if rows is None:
            pygame.draw.circle(
                image, self._color, (TILE_SIZE // 2, TILE_SIZE // 2), _ENERGIZER_RADIUS
            )
        else:
            top = (TILE_SIZE - len(rows)) // 2
            for index, width in enumerate(rows):
                image.fill(self._color, ((TILE_SIZE - width) // 2, top + index, width, 1))
        return image, 0, 0

    def draw(self, surface: pygame.Surface, tick: int) -> None:
        """Draw dots and show energizers on alternate blink phases.

        The blink rate is the code constant ``ENERGIZER_BLINK_TICKS``; a theme
        supplies only the pictures.
        """
        energizers_visible = tick // ENERGIZER_BLINK_TICKS % 2 == 0
        size = self._style.dot_size
        dot_x, dot_y = self._style.dot_offset
        energizer, energizer_x, energizer_y = self._energizer
        for tile, kind in self._pellets:
            # Centre on the visual tile, not on the actor centre point.
            left, top = tile.col * TILE_SIZE, tile.row * TILE_SIZE
            if kind is PelletKind.DOT:
                if self._dot is None:
                    surface.fill(self._color, (left + dot_x, top + dot_y, size, size))
                else:
                    image, x, y = self._dot
                    surface.blit(image, (left + x, top + y))
            elif energizers_visible:
                surface.blit(energizer, (left + energizer_x, top + energizer_y))
