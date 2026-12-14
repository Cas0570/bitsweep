import pygame

from bitsweep.config.constants import MAZE_FLASH_TICKS, SCREEN_COLS, SCREEN_ROWS
from bitsweep.domain.maze import Maze
from bitsweep.domain.pellets import PelletField
from bitsweep.rendering.maze_view import MazeView, PelletView
from bitsweep.resources.theme import Theme
from bitsweep.scenes.scene import Scene

_PREVIEW_ROWS = (
    "#####################",
    "#o........#........o#",
    "#.###.###.#.###.###.#",
    "#.....#.......#.....#",
    "###.#.#.#####.#.#.###",
    "#...#...#...#...#...#",
    "#.#####.##-##.#####.#",
    "#.......#HHH#.......#",
    "#.###.#.#####.#.###.#",
    "#...#.#.......#.#...#",
    "###.#.###.#.###.#.###",
    "#.........#.........#",
    "#.###.##..#..##.###.#",
    "#o.................o#",
    "#####################",
)


class MazePreviewScene(Scene):
    """Show the maze renderer on a small sample layout."""

    def __init__(self, theme: Theme) -> None:
        # Pad the sample with walls to the screen width and centre it vertically.
        padding = "#" * ((SCREEN_COLS - len(_PREVIEW_ROWS[0])) // 2)
        row_offset = (SCREEN_ROWS - len(_PREVIEW_ROWS)) // 2
        maze = Maze.from_rows((padding + row for row in _PREVIEW_ROWS), row_offset=row_offset)
        self._maze = MazeView(maze, theme)
        self._pellets = PelletView(PelletField.from_maze(maze), theme)
        self._tick = 0
        self._flash_end_tick = 0

    def handle_event(self, event: pygame.event.Event) -> None:
        """Start the level-clear flash sequence when Space is pressed."""
        if (
            event.type == pygame.KEYDOWN
            and event.key == pygame.K_SPACE
            and self._tick >= self._flash_end_tick
        ):
            self._flash_end_tick = self._tick + MAZE_FLASH_TICKS
            self._maze.set_flashing(True)

    def update(self) -> None:
        """Advance the pellet blink and wall flash clocks."""
        self._tick += 1
        self._maze.set_flashing(self._tick < self._flash_end_tick)
        self._maze.update()

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the maze and remaining pellets."""
        self._maze.draw(surface)
        self._pellets.draw(surface, self._tick)
