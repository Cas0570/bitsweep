"""Game-wide constants: screen geometry, tick rate, key locations and tuning values.

Values come from the original arcade data unless marked as estimated: those are not in the
original arcade data and were kept after play-testing. Per-level values live in
``bitsweep.domain.levels``. A few presentation-only timings and sizes (sprite size and anchor, door
bar height, energizer and 1UP blink) live here too because the gameplay rules name them or more
than one layer shares them.

Coordinates: a ``TilePos`` is (col, row) with col 0 at the left and row 0 at the top of the
screen. A ``PixelPos`` is an actor's centre point in screen pixels (origin top-left).
"""

from typing import Final

from bitsweep.core import geometry, timer
from bitsweep.core.geometry import PixelPos, TilePos

# --------------------------------------------------------------------------
# Screen and tiles: 28 x 36 tiles of 8 x 8 px; rows 0-2 and 34-35 are HUD, rows 3-33 the maze
# --------------------------------------------------------------------------
# Tile size and centre offsets are defined in core (which cannot import config) and shared here.
TILE_SIZE: Final = geometry.TILE_SIZE  # 8 px per tile side
SCREEN_COLS: Final = 28
SCREEN_ROWS: Final = 36
SCREEN_WIDTH: Final = SCREEN_COLS * TILE_SIZE  # 224 px
SCREEN_HEIGHT: Final = SCREEN_ROWS * TILE_SIZE  # 288 px
MAZE_ROW_OFFSET: Final = 3  # maze file row 0 = screen row 3
# An actor's position is its tile's centre point (8c + 3, 8r + 4). With this off-centre point,
# turning anywhere inside the current tile reproduces the arcade's cornering distances.
TILE_CENTER_OFFSET_X: Final = geometry.TILE_CENTER_OFFSET_X  # 3 px
TILE_CENTER_OFFSET_Y: Final = geometry.TILE_CENTER_OFFSET_Y  # 4 px

# Sprites: 16 x 16 px, top-left drawn at (x - 7, y - 8) from the actor's centre point, which
# centres the sprite on the middle of the actor's tile.
SPRITE_SIZE: Final = 16
SPRITE_ANCHOR_X: Final = SPRITE_SIZE // 2 - (TILE_SIZE // 2 - TILE_CENTER_OFFSET_X)  # 7 px
SPRITE_ANCHOR_Y: Final = SPRITE_SIZE // 2 - (TILE_SIZE // 2 - TILE_CENTER_OFFSET_Y)  # 8 px
# The ghost-house door is drawn as a bar this many px tall, centred on its tiles' centre row.
DOOR_HEIGHT_PX: Final = 2

# --------------------------------------------------------------------------
# Time and speed: fixed 60 Hz simulation; every speed is a percentage of the base speed
# --------------------------------------------------------------------------
# Defined in core (which cannot import config) and shared here.
TICKS_PER_SECOND: Final = timer.TICKS_PER_SECOND  # 60 simulation ticks per second
# The arcade's 100 % speed in px/s. The arcade runs at about 60.6 Hz, not 60; converting from
# px/s keeps real-time speeds and timers correct at the 60 Hz tick rate.
BASE_SPEED_PX_PER_S: Final = 75.75757625
BASE_SPEED_PX_PER_TICK: Final = BASE_SPEED_PX_PER_S / TICKS_PER_SECOND  # ~1.2626 px

# --------------------------------------------------------------------------
# Key locations: actor centre points in screen pixels (origin top-left)
# --------------------------------------------------------------------------
PLAYER_START: Final = PixelPos(111, 212)  # facing LEFT
HOUSE_EXIT: Final = PixelPos(111, 116)  # also the chaser's start, facing LEFT
HOUSE_SLOT_CENTER: Final = PixelPos(111, 140)  # ambusher start, facing DOWN
HOUSE_SLOT_LEFT: Final = PixelPos(95, 140)  # flanker start, facing UP
HOUSE_SLOT_RIGHT: Final = PixelPos(127, 140)  # shy start, facing UP
BONUS_POSITION: Final = PixelPos(111, 164)
BONUS_TILE: Final = BONUS_POSITION.tile  # (13, 20); the player collects the bonus on this tile
MESSAGE_ROW: Final = 20  # READY! / GAME OVER text row

# --------------------------------------------------------------------------
# Special zones
# --------------------------------------------------------------------------
TUNNEL_ROW: Final = 17
TUNNEL_HIDDEN_TILES: Final = 2  # hidden tunnel tiles beyond each screen edge
# The wrapped tunnel row is 32 tiles (256 px) wide.
# x wraps within [TUNNEL_WRAP_MIN_X, TUNNEL_WRAP_MAX_X) px: -16 to 240.
TUNNEL_WRAP_MIN_X: Final = -TUNNEL_HIDDEN_TILES * TILE_SIZE
TUNNEL_WRAP_MAX_X: Final = SCREEN_WIDTH + TUNNEL_HIDDEN_TILES * TILE_SIZE
# Ghosts in scatter or chase may not choose UP on these tiles; frightened ghosts and eyes may.
NO_UP_TILES: Final = frozenset({TilePos(12, 14), TilePos(15, 14), TilePos(12, 26), TilePos(15, 26)})

# --------------------------------------------------------------------------
# Ghost targeting (tile coordinates)
# --------------------------------------------------------------------------
# Scatter targets lie outside the maze (HUD rows 0 and 35), so a ghost never reaches its target
# and keeps circling the nearest corner of the maze.
CHASER_SCATTER_TARGET: Final = TilePos(25, 0)
AMBUSHER_SCATTER_TARGET: Final = TilePos(2, 0)
FLANKER_SCATTER_TARGET: Final = TilePos(27, 35)
SHY_SCATTER_TARGET: Final = TilePos(0, 35)
AMBUSHER_LOOKAHEAD_TILES: Final = 4  # chase target: this many tiles ahead of the player
# Pivot this many tiles ahead of the player; target = pivot + (pivot - chaser tile).
FLANKER_PIVOT_TILES: Final = 2
# Chases only while at least this many tiles from the player.
SHY_CHASE_MIN_DISTANCE_TILES: Final = 8
# The same limit as a squared tile distance (64), compared without a square root.
SHY_CHASE_MIN_DISTANCE_SQ: Final = SHY_CHASE_MIN_DISTANCE_TILES**2
# Eaten ghosts (eyes) head for this tile above the door: (13, 14), the house exit's tile.
EYES_TARGET_TILE: Final = HOUSE_EXIT.tile
HOUSE_ENTRY_X: Final = HOUSE_EXIT.x  # eyes turn down into the house at this x (111 px) on row 14
# Estimated; not in the original arcade data. Ticks per flash cycle near the end of fright:
# 7 ticks alternate look plus 7 ticks normal. Flashing covers the last flashes x 14 ticks.
FRIGHT_FLASH_TICKS_PER_FLASH: Final = 14

# --------------------------------------------------------------------------
# Pellets, scoring, lives, bonus
# --------------------------------------------------------------------------
# The player skips movement this many ticks after eating a dot / energizer; ghosts keep moving.
DOT_PAUSE_TICKS: Final = 1
ENERGIZER_PAUSE_TICKS: Final = 3
DOT_POINTS: Final = 10
ENERGIZER_POINTS: Final = 50
# 1st..4th ghost eaten per energizer; the count restarts with each energizer.
GHOST_POINTS: Final = (200, 400, 800, 1600)
STARTING_LIVES: Final = 3
EXTRA_LIFE_SCORE: Final = 10_000
# Pellets (dots and energizers) eaten this level at which a bonus appears.
BONUS_SPAWN_PELLETS: Final = (70, 170)
BONUS_MIN_LIFETIME_TICKS: Final = 9 * TICKS_PER_SECOND  # 9 s (540 ticks)
# Plus rng.randrange(60) extra ticks, so a bonus lasts 9-10 s.
BONUS_LIFETIME_RANDOM_TICKS: Final = TICKS_PER_SECOND
HUD_BONUS_HISTORY: Final = 7  # level items shown in the HUD

# --------------------------------------------------------------------------
# Estimated values: not in the original arcade data; play-tested and kept
# --------------------------------------------------------------------------
READY_NEW_GAME_TICKS: Final = 240
READY_TICKS: Final = 120
GHOST_EATEN_FREEZE_TICKS: Final = 60
DEATH_FREEZE_TICKS: Final = 60
DEATH_ANIMATION_TICKS: Final = 90
LEVEL_CLEAR_FREEZE_TICKS: Final = 60
MAZE_FLASH_TICKS: Final = 96
MAZE_FLASH_COUNT: Final = 4  # flashes within MAZE_FLASH_TICKS; from the arcade rules, not estimated
GAME_OVER_TICKS: Final = 180
EYES_SPEED_PCT: Final = 160  # percent of base speed
HOUSE_SPEED_PCT: Final = 50  # percent of base speed
HOUSE_BOUNCE_PX: Final = 4  # +/- px around y = 140 while waiting in the house (cosmetic)
BONUS_POINTS_DISPLAY_TICKS: Final = 120
ENERGIZER_BLINK_TICKS: Final = 10
# Estimated; not in the original arcade data. 1UP hides on alternate 16-tick phases.
ONE_UP_BLINK_TICKS: Final = 16
RNG_SEED: Final = 1980

# --------------------------------------------------------------------------
# Replay files: format versions, not gameplay values
# --------------------------------------------------------------------------
# New replay files are saved in this format version.
REPLAY_FORMAT_VERSION: Final = 2
# Versions whose saved state hash covers every piece of game state that can change a later
# tick, so playing them back verifies the game.
REPLAY_VERIFIABLE_VERSIONS: Final = (REPLAY_FORMAT_VERSION,)
# Older versions that still load and play back but cannot be verified: their state hash left
# out hidden state, so an equal hash did not prove an equal game. Other versions are rejected.
REPLAY_UNVERIFIABLE_VERSIONS: Final = (1,)
