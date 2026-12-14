import dataclasses

import pygame

from bitsweep.config.constants import (
    ENERGIZER_BLINK_TICKS,
    MAZE_FLASH_TICKS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.core.geometry import TilePos
from bitsweep.domain.maze import Maze
from bitsweep.domain.pellets import PelletField
from bitsweep.rendering.maze_view import MazeView, PelletView
from bitsweep.rendering.screen import VirtualScreen
from bitsweep.resources.manifest import PelletSprite, PelletSprites, PelletStyle
from bitsweep.resources.theme import ThemeLoader


def test_maze_view_draws_wall_edges_and_door_with_four_flashes() -> None:
    maze = Maze.from_rows(("#####", "#. .#", "##-##", "##H##"), row_offset=0)
    theme = dataclasses.replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    view = MazeView(maze, theme)
    surface = VirtualScreen().surface
    edge = (12, 6)
    door = (20, 20)
    colors = theme.colors

    view.draw(surface)
    assert surface.get_at(edge)[:3] == colors["wall"]
    assert surface.get_at(door)[:3] == colors["door"]
    assert surface.get_at((16, 12))[:3] == colors["background"]

    view.set_flashing(True)
    flashes = []
    for _ in range(MAZE_FLASH_TICKS):
        view.draw(surface)
        flashes.append(surface.get_at(edge)[:3])
        assert surface.get_at(door)[:3] == colors["door"]
        view.update()
    assert flashes == ([colors["wall_flash"]] * 12 + [colors["wall"]] * 12) * 4

    view.set_flashing(False)
    view.draw(surface)
    assert surface.get_at(edge)[:3] == colors["wall"]


def test_pellet_view_blinks_and_draws_the_live_field() -> None:
    maze = Maze.from_rows((".o",), row_offset=1)
    pellets = PelletField.from_maze(maze)
    theme = dataclasses.replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    view = PelletView(pellets, theme)
    surface = VirtualScreen().surface
    pellet = theme.colors["pellet"]

    def draw(tick: int) -> set[tuple[int, int]]:
        surface.fill("black")
        view.draw(surface, tick)
        return {
            (x, y) for x in range(16) for y in range(8, 17) if surface.get_at((x, y))[:3] == pellet
        }

    dot = {(3, 11), (4, 11), (3, 12), (4, 12)}
    visible = draw(ENERGIZER_BLINK_TICKS - 1)
    energizer = visible - dot
    assert {min(x for x, _ in energizer), max(x for x, _ in energizer)} == {8, 15}
    assert {min(y for _, y in energizer), max(y for _, y in energizer)} == {8, 15}
    assert (11, 12) in energizer
    assert draw(ENERGIZER_BLINK_TICKS) == dot
    assert draw(ENERGIZER_BLINK_TICKS * 2) == visible

    pellets.eat(TilePos(0, 1))
    pellets.eat(TilePos(1, 1))
    assert draw(0) == set()


def test_dots_are_centered_in_the_drawn_corridor() -> None:
    # Measure rendered pixels, free space between wall lines.
    maze = Maze.from_rows(("###", "#.#", "###"), row_offset=0)
    theme = dataclasses.replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    surface = VirtualScreen().surface
    MazeView(maze, theme).draw(surface)
    wall, y = theme.colors["wall"], 12
    free = [x for x in range(6, 18) if surface.get_at((x, y))[:3] != wall]
    assert (min(free), max(free)) == (7, 16)  # 10 free columns, centre 11.5

    pellets = PelletField.from_maze(maze)
    PelletView(pellets, theme).draw(surface, 0)
    dot = [x for x in range(8, 16) if surface.get_at((x, y))[:3] == theme.colors["pellet"]]
    assert (min(dot) + max(dot)) / 2 == (min(free) + max(free)) / 2


def test_wall_outline_is_inset_and_corners_are_bevelled() -> None:
    # Lines sit _WALL_INSET (1) px inside the wall tile, so the 8 px tile shows a
    # 10 px corridor; right-angle turns lose their corner pixel.
    maze = Maze.from_rows(("###", "#.#", "###"), row_offset=0)
    theme = dataclasses.replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    surface = VirtualScreen().surface
    MazeView(maze, theme).draw(surface)
    wall = theme.colors["wall"]

    def is_wall(x: int, y: int) -> bool:
        return surface.get_at((x, y))[:3] == wall

    assert not is_wall(6, 6)  # outer top-left corner pixel removed
    assert is_wall(7, 6) and is_wall(6, 7)  # its neighbours touch diagonally
    assert is_wall(16, 6) and is_wall(7, 17) and is_wall(17, 16)
    assert not any(is_wall(x, 12) for x in range(7, 17))


def test_theme_maze_image_replaces_generated_walls_and_flashes() -> None:
    # Optional wall artwork; flash recolours it.
    maze = Maze.from_rows(("#####", "#. .#", "##-##", "##H##"), row_offset=0)
    base = ThemeLoader.load(DEFAULT_THEME_NAME)
    image = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    image.set_at((3, 3), (1, 2, 3, 255))
    theme = dataclasses.replace(base, maze_image=image)
    view = MazeView(maze, theme)
    surface = VirtualScreen().surface
    view.draw(surface)
    assert tuple(surface.get_at((3, 3)))[:3] == (1, 2, 3)
    assert tuple(surface.get_at((12, 6)))[:3] == base.colors["background"]
    view.set_flashing(True)
    view.draw(surface)
    assert tuple(surface.get_at((3, 3)))[:3] == base.colors["wall_flash"]


def test_maze_png_of_generated_walls_renders_like_the_code_fallback() -> None:
    # maze.png and the code fallback draw identical classic-maze walls.
    maze = Maze.classic()
    packaged = ThemeLoader.load(DEFAULT_THEME_NAME)
    generated = dataclasses.replace(packaged, maze_image=None)
    from_png, from_code = VirtualScreen().surface, VirtualScreen().surface
    MazeView(maze, packaged).draw(from_png)
    MazeView(maze, generated).draw(from_code)
    assert pygame.image.tobytes(from_png, "RGB") == pygame.image.tobytes(from_code, "RGB")


def test_manifest_door_offset_moves_the_door_bar_down() -> None:
    maze = Maze.from_rows(("#####", "#. .#", "##-##", "##H##"), row_offset=0)
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    shifted = dataclasses.replace(
        theme, manifest=dataclasses.replace(theme.manifest, door_offset_y=2), maze_image=None
    )
    surface = VirtualScreen().surface

    MazeView(maze, shifted).draw(surface)

    door = shifted.colors["door"]
    assert surface.get_at((20, 19))[:3] != door
    assert surface.get_at((20, 21))[:3] == door
    assert surface.get_at((20, 22))[:3] == door
    assert surface.get_at((20, 23))[:3] != door


def _open_run(surface: pygame.Surface, start: tuple[int, int], step: tuple[int, int]) -> int:
    """Count non-wall pixels from start (exclusive) along step until a wall pixel."""
    wall = ThemeLoader.load(DEFAULT_THEME_NAME).colors["wall"]
    count = 0
    x, y = start
    while surface.get_at((x + step[0] * (count + 1), y + step[1] * (count + 1)))[:3] != wall:
        count += 1
    return count


def test_default_pellets_are_centred_between_the_generated_wall_lines() -> None:
    # Measured against the wall pixels, not the tile edges; one-tile-wide corridors.
    maze = Maze.from_rows(
        ("#########", "#.o.....#", "#######.#", "#######.#", "#######.#", "#########"),
        row_offset=0,
    )
    theme = dataclasses.replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    surface = VirtualScreen().surface
    MazeView(maze, theme).draw(surface)
    PelletView(PelletField.from_maze(maze), theme).draw(surface, 0)
    pellet = theme.colors["pellet"]

    def span(start: tuple[int, int], step: tuple[int, int]) -> int:
        return _open_run(surface, start, step)

    # Dot at tile (1, 1): its 2 px occupy x 11..12, y 11..12 (vertical walls above and below).
    assert surface.get_at((11, 11))[:3] == pellet
    assert span((11, 11), (0, -1)) == span((11, 12), (0, 1))
    # Dot at tile (7, 3): x 59..60, y 27..28 (walls left and right).
    assert surface.get_at((59, 27))[:3] == pellet
    assert span((59, 27), (-1, 0)) == span((60, 27), (1, 0))
    # Energizer at tile (2, 1): its 8 px block spans x 16..23, y 8..15.
    block = [
        (x, y) for x in range(16, 24) for y in range(8, 16) if surface.get_at((x, y))[:3] == pellet
    ]
    ys = [y for _, y in block]
    assert (min(ys), max(ys)) == (8, 15)
    assert span((19, min(ys)), (0, -1)) == span((19, max(ys)), (0, 1))
    # Horizontally the energizer's mid row sits between the dot to its left and right.
    mid = [x for x, y in block if y == 11]
    assert (min(mid) + max(mid)) / 2 == 2 * 8 + 3.5


def test_pellet_view_applies_the_manifest_pellet_style() -> None:
    # Optional manifest `pellets`: dot size and offset, energizer row widths.
    maze = Maze.from_rows((".o",), row_offset=1)
    base = ThemeLoader.load(DEFAULT_THEME_NAME)
    style = PelletStyle(dot_size=1, dot_offset=(2, 5), energizer_rows=(2, 4, 4, 2))
    theme = dataclasses.replace(
        base,
        manifest=dataclasses.replace(base.manifest, pellets=style, pellet_sprites=PelletSprites()),
    )
    surface = VirtualScreen().surface
    PelletView(PelletField.from_maze(maze), theme).draw(surface, 0)
    pellet = theme.colors["pellet"]

    def lit(x0: int, y0: int) -> list[tuple[int, int]]:
        return [
            (x, y)
            for y in range(y0, y0 + 8)
            for x in range(x0, x0 + 8)
            if surface.get_at((x, y))[:3] == pellet
        ]

    assert lit(0, 8) == [(2, 13)]
    # Rows are centred: widths 2, 4, 4, 2 start at x 3, 2, 2, 3 and at y 10.
    assert lit(8, 8) == (
        [(11 + dx, 10) for dx in range(2)]
        + [(10 + dx, 11) for dx in range(4)]
        + [(10 + dx, 12) for dx in range(4)]
        + [(11 + dx, 13) for dx in range(2)]
    )


def test_pellet_sprites_draw_the_same_pixels_as_the_numeric_fallback() -> None:
    # The synthetic theme's sheet pictures equal what the code defaults draw.
    maze = Maze.from_rows((".o.",), row_offset=1)
    theme = dataclasses.replace(ThemeLoader.load(DEFAULT_THEME_NAME), maze_image=None)
    assert theme.manifest.pellet_sprites.dot is not None
    fallback_manifest = dataclasses.replace(theme.manifest, pellet_sprites=PelletSprites())
    fallback = dataclasses.replace(theme, manifest=fallback_manifest)
    images = []
    for candidate in (theme, fallback):
        surface = VirtualScreen().surface
        PelletView(PelletField.from_maze(maze), candidate).draw(surface, 0)
        images.append(pygame.image.tobytes(surface, "RGBA"))
    assert images[0] == images[1]


def test_pellet_sprites_use_their_rect_and_offset() -> None:
    maze = Maze.from_rows((".o",), row_offset=1)
    base = ThemeLoader.load(DEFAULT_THEME_NAME)
    sheet = pygame.Surface((16, 16), pygame.SRCALPHA)
    sheet.fill((255, 0, 0), (0, 0, 1, 1))
    sheet.fill((0, 255, 0), (4, 4, 2, 2))
    sprites = PelletSprites(PelletSprite((0, 0, 1, 1), (5, 6)), PelletSprite((4, 4, 2, 2), (1, 2)))
    manifest = dataclasses.replace(base.manifest, pellet_sprites=sprites)
    theme = dataclasses.replace(base, manifest=manifest, sprite_sheet=sheet)
    surface = VirtualScreen().surface
    PelletView(PelletField.from_maze(maze), theme).draw(surface, 0)
    assert surface.get_at((5, 14))[:3] == (255, 0, 0)
    assert surface.get_at((9, 10))[:3] == (0, 255, 0)
    assert surface.get_at((10, 11))[:3] == (0, 255, 0)
    surface.fill("black")
    PelletView(PelletField.from_maze(maze), theme).draw(surface, 10)  # energizer off phase
    assert surface.get_at((9, 10))[:3] == (0, 0, 0)
    assert surface.get_at((5, 14))[:3] == (255, 0, 0)
