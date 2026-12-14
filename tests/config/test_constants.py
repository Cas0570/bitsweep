"""Consistency checks for the game constants.

Covers the screen size, key positions, the tunnel, scatter targets, scoring and the
values the arcade source does not give, which are estimates.
"""

import importlib

from bitsweep.config import constants as c
from bitsweep.core.geometry import TilePos


def test_screen_size() -> None:
    assert (c.SCREEN_WIDTH, c.SCREEN_HEIGHT) == (224, 288)
    # 3 score rows, the 31 maze rows, then 2 rows for lives and bonus icons.
    assert c.MAZE_ROW_OFFSET + 31 + 2 == c.SCREEN_ROWS


def test_base_speed_per_tick() -> None:
    assert abs(c.BASE_SPEED_PX_PER_TICK - 1.2626262708) < 1e-9


# The start, house and bonus positions sit on the tiles the arcade uses for them.
def test_key_locations_are_on_their_tiles() -> None:
    assert c.PLAYER_START.tile == TilePos(13, 26)
    assert c.HOUSE_EXIT.tile == TilePos(13, 14)
    assert c.HOUSE_SLOT_CENTER.tile == TilePos(13, 17)
    assert c.HOUSE_SLOT_LEFT.tile == TilePos(11, 17)
    assert c.HOUSE_SLOT_RIGHT.tile == TilePos(15, 17)
    assert c.BONUS_POSITION.tile == c.BONUS_TILE
    assert c.BONUS_TILE.row == c.MESSAGE_ROW


# "Between tiles 13 and 14" means halfway between the two tile centers.
def test_centered_positions_sit_between_tiles_13_and_14() -> None:
    halfway = (TilePos(13, 0).center.x + TilePos(14, 0).center.x) // 2
    for pos in (c.PLAYER_START, c.HOUSE_EXIT, c.HOUSE_SLOT_CENTER, c.BONUS_POSITION):
        assert pos.x == halfway
    assert c.HOUSE_EXIT.y == c.EYES_TARGET_TILE.center.y
    assert halfway == c.HOUSE_ENTRY_X


def test_house_slots_are_two_tiles_apart() -> None:
    step = 2 * c.TILE_SIZE
    assert c.HOUSE_SLOT_CENTER.x - c.HOUSE_SLOT_LEFT.x == step
    assert c.HOUSE_SLOT_RIGHT.x - c.HOUSE_SLOT_CENTER.x == step


# The tunnel wraps actors through tiles hidden off both screen edges; ghosts may not
# turn up on four tiles.
def test_tunnel_wrap_covers_hidden_tiles() -> None:
    hidden_px = c.TUNNEL_HIDDEN_TILES * c.TILE_SIZE
    assert -hidden_px == c.TUNNEL_WRAP_MIN_X
    assert c.SCREEN_WIDTH + hidden_px == c.TUNNEL_WRAP_MAX_X
    assert len(c.NO_UP_TILES) == 4


# Scatter targets lie near the four screen corners, outside the maze.
def test_scatter_targets() -> None:
    assert TilePos(25, 0) == c.CHASER_SCATTER_TARGET
    assert TilePos(2, 0) == c.AMBUSHER_SCATTER_TARGET
    assert TilePos(27, 35) == c.FLANKER_SCATTER_TARGET
    assert TilePos(0, 35) == c.SHY_SCATTER_TARGET


def test_scoring_values() -> None:
    assert c.GHOST_POINTS == (200, 400, 800, 1600)
    assert c.BONUS_SPAWN_PELLETS == (70, 170)
    assert c.EXTRA_LIFE_SCORE == 10_000


# The values the arcade source does not give are estimates. Each one was play-tested and
# kept. ``None`` marks the random seed, which may be any fixed int.
_ESTIMATED_CONSTANTS: tuple[tuple[str, int | None], ...] = (
    ("READY_NEW_GAME_TICKS", 240),
    ("READY_TICKS", 120),
    ("GHOST_EATEN_FREEZE_TICKS", 60),
    ("DEATH_FREEZE_TICKS", 60),
    ("DEATH_ANIMATION_TICKS", 90),
    ("LEVEL_CLEAR_FREEZE_TICKS", 60),
    ("MAZE_FLASH_TICKS", 96),
    ("GAME_OVER_TICKS", 180),
    ("EYES_SPEED_PCT", 160),
    ("HOUSE_SPEED_PCT", 50),
    ("FRIGHT_FLASH_TICKS_PER_FLASH", 14),
    ("HOUSE_BOUNCE_PX", 4),
    ("BONUS_POINTS_DISPLAY_TICKS", 120),
    ("ENERGIZER_BLINK_TICKS", 10),
    ("ONE_UP_BLINK_TICKS", 16),
    ("RNG_SEED", None),
)

# Estimates that only affect the presentation live next to the code that uses them: the
# pellets-left limit for each siren level, and the half period of the title prompt's blink.
_ESTIMATED_PRESENTATION_VALUES: tuple[tuple[str, str, object], ...] = (
    ("bitsweep.audio.sound_manager", "SIREN_LEVEL_LIMITS", ((20, 5), (60, 4), (100, 3), (160, 2))),
    ("bitsweep.scenes.title_scene", "PROMPT_BLINK_TICKS", 30),
)


# The values not in the arcade source are estimates; every one keeps its play-tested value.
def test_every_estimated_constant_keeps_its_value() -> None:
    for name, expected in _ESTIMATED_CONSTANTS:
        actual = getattr(c, name)
        if expected is None:  # the seed: any fixed int will do
            assert isinstance(actual, int), name
        else:
            assert actual == expected, name
    names = [name for name, _ in _ESTIMATED_CONSTANTS]
    assert len(names) == len(set(names)) == 16


# The presentation-only estimates keep their values in the modules that use them.
def test_every_presentation_estimate_keeps_its_value() -> None:
    for module_name, name, expected in _ESTIMATED_PRESENTATION_VALUES:
        assert getattr(importlib.import_module(module_name), name) == expected, name
    assert [name for _, name, _ in _ESTIMATED_PRESENTATION_VALUES] == [
        "SIREN_LEVEL_LIMITS",
        "PROMPT_BLINK_TICKS",
    ]
