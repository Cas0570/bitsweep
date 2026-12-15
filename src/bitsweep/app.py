"""Composition root: command line, window, main loop and scene wiring."""

import argparse
import asyncio
import contextlib
import logging
import warnings
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import fields, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pygame

from bitsweep.audio.sound_player import PygameSoundPlayer
from bitsweep.config.constants import RNG_SEED, SCREEN_HEIGHT, SCREEN_WIDTH
from bitsweep.config.settings import (
    BROWSER_SCALE,
    DEFAULT_THEME_NAME,
    MAKE_THEME_COMMAND,
    MAX_SCALE,
    MIN_SCALE,
    TEST_PATTERN_SEED,
    WINDOW_TITLE,
    Settings,
    load_settings,
    save_settings,
)
from bitsweep.controls.keyboard import FULLSCREEN_KEY
from bitsweep.core.fixed_step import FixedStepper
from bitsweep.core.rng import GameRng
from bitsweep.data.high_score_store import HighScoreStore
from bitsweep.data.replay_store import ReplayStore, SavedReplay
from bitsweep.domain.game_flow import GameFlow
from bitsweep.domain.replay import Recording, world_state_hash
from bitsweep.domain.scoring import ScoreKeeper
from bitsweep.rendering.screen import DisplayMode, FramePacer, VirtualScreen, open_window
from bitsweep.resources.manifest import ThemeError
from bitsweep.resources.theme import (
    NoThemeError,
    Theme,
    ThemeLoader,
    ThemeNotFoundError,
    no_theme_message,
)
from bitsweep.scenes.maze_preview_scene import MazePreviewScene
from bitsweep.scenes.menu_scene import (
    BUTTON_LEAVE,
    BUTTON_REPLAY,
    BUTTON_SETTINGS,
    BUTTON_START,
    Button,
    MenuScene,
)
from bitsweep.scenes.play_scene import PlayScene
from bitsweep.scenes.replay_list_scene import ReplayListScene
from bitsweep.scenes.replay_scene import ReplayScene
from bitsweep.scenes.scene import Scene
from bitsweep.scenes.scene_manager import SceneManager
from bitsweep.scenes.settings_scene import SettingsScene
from bitsweep.scenes.test_pattern_scene import TestPatternScene
from bitsweep.scenes.title_scene import TitleScene

_MOUSE_EVENTS = (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)

_LOG = logging.getLogger(__name__)


class App:
    """Run the active scene in a window or render a headless capture."""

    def __init__(
        self,
        scale: int | None = None,
        seed: int | None = None,
        theme: str | None = None,
        *,
        settings_path: Path | None = None,
        replay_store: ReplayStore | None = None,
        high_score_store: HighScoreStore | None = None,
        fullscreen: bool | None = None,
        maze_preview: bool = False,
        test_pattern: bool = False,
        audio: bool = False,
        browser: bool = False,
    ) -> None:
        # In a browser the page owns the window: no Leave button, no scale or fullscreen.
        self._browser = browser
        self._settings = load_settings(settings_path)
        self._settings_path = settings_path
        # The settings in effect: saved ones with this run's CLI overrides (not saved).
        self._run_settings = self._settings.with_overrides(
            scale=scale, theme=theme, fullscreen=fullscreen
        )
        self._fullscreen = self._run_settings.fullscreen
        self._window: pygame.Surface | None = None
        self._display_mode = DisplayMode()  # how the open window shows frames
        self._pacer: FramePacer | None = None  # paces the frames while ``run`` runs
        if audio:
            _start_mixer()
        self._theme = self._startup_theme(explicit=theme is not None, test_pattern=test_pattern)
        # The saved high score seeds the session; it is written back only when beaten.
        self._high_scores = HighScoreStore() if high_score_store is None else high_score_store
        self._stored_high_score = self._high_scores.load()
        self._scores = ScoreKeeper(high_score=self._stored_high_score)
        # --seed seeds the test pattern and the games (whose replays record it).
        self._game_seed = RNG_SEED if seed is None else seed
        self._replays = ReplayStore() if replay_store is None else replay_store
        self._scale = min(self._run_settings.scale, MAX_SCALE)
        self._screen = VirtualScreen()
        # The first screen is built again once a window opens, with the converted theme.
        self._startup: Callable[[], Scene] = lambda: self._initial_scene(
            seed, maze_preview=maze_preview, test_pattern=test_pattern
        )
        self._startup_scene = self._startup()
        self._scenes = SceneManager(self._startup_scene)
        self._quit_requested = False
        self._settings_scene: SettingsScene | None = None

    def _startup_theme(self, *, explicit: bool, test_pattern: bool) -> Theme | None:
        """Return the theme to start with, or ``None`` for a test pattern without any theme.

        Raises:
            ThemeError: The theme named on the command line (``explicit``) is broken, or
                every theme present is.
            NoThemeError: No theme folder exists and no test pattern was asked for.
        """
        try:
            # A theme named on the command line must load; a saved one may fall back.
            return self._first_theme(self._run_settings.theme, explicit=explicit)
        except NoThemeError:
            # The test pattern needs no theme; everything else reports how to create one.
            if not test_pattern:
                raise
            return None

    def _initial_scene(self, seed: int | None, *, maze_preview: bool, test_pattern: bool) -> Scene:
        if test_pattern or self._theme is None:
            return TestPatternScene(GameRng(TEST_PATTERN_SEED if seed is None else seed))
        if maze_preview:
            return MazePreviewScene(self._theme)
        return self._menu_scene(self._theme)

    def _menu_scene(self, theme: Theme) -> MenuScene:
        buttons = [
            Button(BUTTON_START, lambda: self._show_title(theme)),
            Button(BUTTON_SETTINGS, lambda: self._show_settings(theme)),
            Button(BUTTON_REPLAY, lambda: self._show_replay_list(theme)),
        ]
        if not self._browser:
            # A browser tab is closed by the browser; the game has nothing to leave to.
            buttons.append(Button(BUTTON_LEAVE, self._request_quit))
        return MenuScene(theme, buttons)

    def _show_settings(self, theme: Theme) -> None:
        self._scenes.switch(self._open_settings(theme))

    def _show_replay_list(self, theme: Theme) -> None:
        self._scenes.switch(self._replay_list(theme))

    def show_menu(self, theme: Theme) -> None:
        """Switch to the main menu drawn with ``theme`` (the Escape target of menu screens)."""
        self._settings_scene = None
        self._scenes.switch(self._menu_scene(theme))

    @property
    def settings(self) -> Settings:
        """Return the settings in effect (saved settings plus this run's CLI overrides)."""
        return self._run_settings

    def _open_settings(self, theme: Theme, selected: int = 0) -> SettingsScene:
        scene = SettingsScene(
            theme,
            self._run_settings,
            self.apply_settings,
            lambda: self.show_menu(self._theme or theme),
            themes=ThemeLoader.available(),
            preview=PygameSoundPlayer(theme.sounds),
            selected=selected,
            window_options=not self._browser,
        )
        self._settings_scene = scene
        return scene

    def apply_settings(self, settings: Settings) -> None:
        """Use ``settings`` from now on and save the fields that changed.

        Volume, key bindings and starting lives reach the next game; scale and
        fullscreen reopen the window; a new theme reloads the assets (a theme that
        fails to load is refused and the old one stays).
        """
        old = self._run_settings
        settings = self._accept_theme(settings, old)
        changed = _changed_fields(settings, old)
        if not changed:
            return
        self._run_settings = settings
        # Only what changed is saved, so CLI overrides of other fields stay unsaved.
        self._settings = replace(self._settings, **changed)
        save_settings(self._settings, self._settings_path)
        self._apply_window(settings, old)
        if "theme" in changed and self._theme is not None:
            self._redraw_settings(self._theme)

    def _accept_theme(self, settings: Settings, old: Settings) -> Settings:
        """Load a newly chosen theme; if it fails, return ``settings`` with the old theme.

        While the window is open the new theme's pictures are converted to its pixel format.
        """
        if settings.theme == old.theme:
            return settings
        theme = self._load_theme(settings.theme)
        if theme is None:
            settings = replace(settings, theme=old.theme)
            if self._settings_scene is not None:
                self._settings_scene.sync(settings)
        else:
            self._theme = theme if self._window is None else theme.converted()
        return settings

    def _apply_window(self, settings: Settings, old: Settings) -> None:
        """Reopen an open window when the scale or fullscreen setting changed."""
        if self._browser or (settings.scale == old.scale and settings.fullscreen == old.fullscreen):
            return
        self._scale = min(settings.scale, MAX_SCALE)
        self._fullscreen = settings.fullscreen
        if self._window is not None:
            self._window = self._open_window()

    def _redraw_settings(self, theme: Theme) -> None:
        """Rebuild the settings screen with ``theme``'s font and colours, keeping the cursor."""
        selected = 0 if self._settings_scene is None else self._settings_scene.selected
        self._scenes.switch(self._open_settings(theme, selected))

    @staticmethod
    def _first_theme(name: str, *, explicit: bool) -> Theme:
        """Load ``name``, else the default theme, else the first theme folder present.

        A missing theme always falls back to the next one. A broken one (an invalid name, a bad
        manifest or a missing asset) is skipped with a warning too, except when ``explicit``
        says ``name`` was asked for on the command line: then its error is raised.

        Raises:
            ThemeError: The explicitly requested theme is broken, or every theme present is.
            NoThemeError: No theme folder exists, neither shipped nor the user's.
        """
        candidates = [name, DEFAULT_THEME_NAME, *ThemeLoader.available()]
        first_error: ThemeError | None = None
        # dict.fromkeys removes duplicates and keeps the order of preference.
        for candidate in dict.fromkeys(candidates):
            try:
                theme = ThemeLoader.load(candidate)
            except ThemeNotFoundError:
                continue
            except ThemeError as exc:
                if explicit and candidate == name:
                    raise
                _LOG.warning("Theme %r cannot be used: %s", candidate, exc)
                first_error = first_error or exc
                continue
            if candidate != name:
                _LOG.warning("Theme %r is not available; using %r", name, candidate)
            return theme
        if first_error is not None:
            raise first_error
        raise NoThemeError

    @staticmethod
    def _load_theme(name: str) -> Theme | None:
        try:
            return ThemeLoader.load(name)
        except ThemeError as exc:
            _LOG.warning("Theme %r cannot be used: %s", name, exc)
            return None

    def _request_quit(self) -> None:
        self._quit_requested = True

    def _title_scene(self, theme: Theme) -> TitleScene:
        return TitleScene(
            theme,
            self._scores,
            lambda: self._start_game(theme),
            lambda: self.show_menu(theme),
        )

    def _start_game(self, theme: Theme) -> None:
        start_high_score = self._scores.high_score
        self._scores.new_game(self._run_settings.starting_lives)
        self._scenes.switch(
            PlayScene(
                theme,
                volume=self._run_settings.volume,
                scores=self._scores,
                on_exit=lambda: self._leave_game(theme),
                key_bindings=self._run_settings.key_bindings,
                seed=self._game_seed,
                on_game_end=lambda recording, flow: self._save_replay(
                    recording, flow, start_high_score
                ),
            )
        )

    def _leave_game(self, theme: Theme) -> None:
        """After game over or Escape: save a beaten high score, then show the title."""
        self._save_high_score()
        self._show_title(theme)

    def _save_high_score(self) -> None:
        high_score = self._scores.high_score
        if high_score > self._stored_high_score and self._high_scores.save(high_score):
            self._stored_high_score = high_score

    def _save_replay(self, recording: Recording, flow: GameFlow, start_high_score: int) -> None:
        world = flow.world
        self._replays.save(
            SavedReplay(
                recording,
                datetime.now().astimezone(),
                world.scores.score,
                world.level_number,
                world_state_hash(flow),
                start_high_score,
            )
        )

    def _replay_list(self, theme: Theme, selected: int = 0) -> ReplayListScene:
        replays = self._replays.list_all()
        return ReplayListScene(
            theme,
            replays,
            lambda replay: self._play_replay(theme, replay, replays.index(replay)),
            lambda: self.show_menu(theme),
            selected,
        )

    def _play_replay(self, theme: Theme, replay: SavedReplay, selected: int) -> None:
        # Recorded seed and lives; current theme and volume (presentation only).
        self._scenes.switch(
            ReplayScene(
                theme,
                replay,
                lambda: self._scenes.switch(self._replay_list(theme, selected)),
                volume=self._run_settings.volume,
            )
        )

    def _show_title(self, theme: Theme) -> None:
        self._scenes.switch(self._title_scene(theme))

    @property
    def theme(self) -> Theme | None:
        """Return the selected theme once its assets are available."""
        return self._theme

    def run(self) -> None:
        """Open a resizable window and run until a quit event or the Leave game button."""
        stepper = self._open()
        pacer = self._pacer = FramePacer(self._display_mode)
        try:
            elapsed_s = 0.0
            while self._frame(stepper, elapsed_s):
                # With vsync the flip waits for the display; without it the pacer caps rendering
                # at the simulation rate. FixedStepper turns the real time into whole ticks.
                elapsed_s = pacer.end_frame()
        finally:
            self._close()

    async def run_in_browser(
        self,
        after_frame: Callable[[], None] = lambda: None,
        next_frame: Callable[[], Awaitable[object]] = lambda: asyncio.sleep(0),
    ) -> None:
        """Run in a browser page, handing control back to the page after every frame.

        The browser calls back once per display refresh, so the loop only measures the time
        that passed and never waits itself.

        Args:
            after_frame: Called after each frame is shown, for example to save the user data.
            next_frame: Waits until the page wants the next frame.
        """
        stepper = self._open()
        pacer = self._pacer = FramePacer(self._display_mode, cap=lambda _rate: None)
        try:
            elapsed_s = 0.0
            while self._frame(stepper, elapsed_s):
                after_frame()
                await next_frame()
                elapsed_s = pacer.end_frame()
        finally:
            self._close()

    def _open(self) -> FixedStepper:
        """Open the window and return the stepper that turns real time into ticks."""
        pygame.display.init()
        try:
            self._window = self._open_window()
            self._use_window_format()
            pygame.display.set_caption(WINDOW_TITLE)
        except BaseException:
            self._close()
            raise
        return FixedStepper()

    def _frame(self, stepper: FixedStepper, elapsed_s: float) -> bool:
        """Handle the waiting events, advance ``elapsed_s`` and show a frame.

        Returns:
            False when the game should end (a quit event or the Leave game button).
        """
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if event.type == pygame.KEYDOWN and event.key == FULLSCREEN_KEY:
                if not self._browser:
                    self._toggle_fullscreen()
                continue
            # Read the window each time: a settings change can reopen it.
            if self._window is not None:
                self._scenes.handle_event(self._to_logical(event, self._window))
            if self._quit_requested:
                return False
        for _ in range(stepper.advance(elapsed_s)):
            self._scenes.update()
        self._scenes.draw(self._screen.surface)
        if self._window is not None:
            self._screen.present(self._window)
        pygame.display.flip()
        return True

    def _close(self) -> None:
        """Keep a beaten high score and close the window (after quitting or an error)."""
        # The shared keeper only changes in a real game; replays use their own.
        self._save_high_score()
        self._window = None
        self._pacer = None
        pygame.display.quit()

    def _use_window_format(self) -> None:
        """Convert the theme's pictures to the open window's pixel format and draw with them.

        The first screen is built again with the converted theme; every screen opened later
        gets it anyway.
        """
        if self._theme is None:
            return
        self._theme = self._theme.converted()
        if self._scenes.active_scene is self._startup_scene:
            self._startup_scene = self._startup()
            self._scenes.switch(self._startup_scene)

    def _to_logical(self, event: pygame.event.Event, window: pygame.Surface) -> pygame.event.Event:
        """Return mouse events with ``pos`` in logical screen pixels (others unchanged).

        The window shows the canvas letterboxed at a whole-number scale, so ``pos``
        becomes canvas pixels; it can be negative or past the edge in the black bars.
        """
        if event.type not in _MOUSE_EVENTS:
            return event
        viewport = self._screen.viewport(window.get_size())
        if not viewport.width:
            return event
        scale = viewport.width // SCREEN_WIDTH
        x, y = event.pos
        data = {**event.dict, "pos": ((x - viewport.x) // scale, (y - viewport.y) // scale)}
        return pygame.event.Event(event.type, data)

    def _toggle_fullscreen(self) -> None:
        self._fullscreen = not self._fullscreen
        # The toggle is a saved preference; CLI overrides of other options are not.
        self._settings = self._settings.with_overrides(fullscreen=self._fullscreen)
        self._run_settings = self._run_settings.with_overrides(fullscreen=self._fullscreen)
        save_settings(self._settings, self._settings_path)
        if self._settings_scene is not None:
            self._settings_scene.sync(self._run_settings)
        self._window = self._open_window()

    def _open_window(self) -> pygame.Surface:
        """Open (or reopen) the window for the scale and fullscreen setting in effect."""
        if self._browser:
            # The page scales the canvas; the display's refresh paces the frames.
            size = (SCREEN_WIDTH * BROWSER_SCALE, SCREEN_HEIGHT * BROWSER_SCALE)
            self._display_mode = DisplayMode(vsync=True)
            window = pygame.display.set_mode(size)
        elif self._fullscreen:
            # Size (0, 0) uses the desktop resolution; the canvas is letterboxed.
            window = self._set_mode((0, 0), pygame.FULLSCREEN)
        else:
            requested_size = (SCREEN_WIDTH * self._scale, SCREEN_HEIGHT * self._scale)
            with warnings.catch_warnings():
                # The window manager knows the usable area, including panels and decorations.
                warnings.filterwarnings(
                    "ignore",
                    message=r"^Requested window was forcibly resized by the OS\.",
                    category=RuntimeWarning,
                )
                window = self._set_mode(requested_size, pygame.RESIZABLE)
                actual_size = window.get_size()
                if actual_size != requested_size:
                    viewport = self._screen.viewport(actual_size)
                    if viewport.width and viewport.size != actual_size:
                        window = self._set_mode(viewport.size, pygame.RESIZABLE)
        if self._pacer is not None:
            self._pacer.use_display(self._display_mode)
        return window

    def _set_mode(self, size: tuple[int, int], flags: int) -> pygame.Surface:
        """Open the window, with vsync where the display supports it."""
        window, self._display_mode = open_window(size, flags)
        return window

    def screenshot(self, path: Path, ticks: int) -> None:
        """Advance exactly the requested ticks and save the native canvas as PNG."""
        for _ in range(ticks):
            self._scenes.update()
        self._scenes.draw(self._screen.surface)
        with path.open("wb") as output:
            pygame.image.save(self._screen.surface, output, "capture.png")


def _start_mixer() -> None:
    # Without an audio device the theme loads no sounds and the game stays silent.
    with contextlib.suppress(pygame.error):
        pygame.mixer.init()


def _changed_fields(new: Settings, old: Settings) -> dict[str, Any]:
    """Return the fields of ``new`` that differ from ``old``, by field name."""
    return {
        item.name: getattr(new, item.name)
        for item in fields(Settings)
        if getattr(new, item.name) != getattr(old, item.name)
    }


def _argument_parser() -> argparse.ArgumentParser:
    """Return the parser for the command-line options."""
    parser = argparse.ArgumentParser(description="Run the game or capture a headless frame.")
    parser.add_argument(
        "--scale", type=int, help=f"initial window scale (max {MAX_SCALE}); default: saved setting"
    )
    parser.add_argument(
        "--seed",
        type=int,
        help=f"random seed (default: {TEST_PATTERN_SEED} pattern, {RNG_SEED} game)",
    )
    parser.add_argument(
        "--theme",
        help=f"theme name (shipped, or built with {MAKE_THEME_COMMAND}); default: saved setting",
    )
    parser.add_argument(
        "--fullscreen",
        action=argparse.BooleanOptionalAction,
        help="start fullscreen or windowed; default: saved setting (F11 toggles)",
    )
    parser.add_argument(
        "--maze-preview",
        action="store_true",
        help="show the maze renderer (Space flashes the walls)",
    )
    parser.add_argument(
        "--test-pattern", action="store_true", help="show the seeded display test pattern"
    )
    parser.add_argument("--screenshot", type=Path, help="save a native-resolution PNG to this path")
    parser.add_argument("--ticks", type=int, help="simulation ticks before capturing")
    return parser


def _parse_args(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse ``argv`` and exit with a usage error on values argparse cannot check alone."""
    args = parser.parse_args(argv)
    if args.scale is not None and args.scale < MIN_SCALE:
        parser.error("--scale must be a positive integer")
    if (args.screenshot is None) != (args.ticks is None):
        parser.error("--screenshot and --ticks must be supplied together")
    if args.ticks is not None and args.ticks < 0:
        parser.error("--ticks must be non-negative")
    return args


def _create_app(parser: argparse.ArgumentParser, args: argparse.Namespace) -> App:
    """Build the app from the parsed options, exiting cleanly when no usable theme loads."""
    try:
        return App(
            scale=args.scale,
            seed=args.seed,
            theme=args.theme,
            fullscreen=args.fullscreen,
            maze_preview=args.maze_preview,
            test_pattern=args.test_pattern,
            audio=args.screenshot is None,
        )
    except NoThemeError:
        parser.exit(1, f"{no_theme_message()}\n")
    except ThemeError as exc:
        parser.error(str(exc))


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI options and run the requested display mode."""
    parser = _argument_parser()
    args = _parse_args(parser, argv)
    app = _create_app(parser, args)
    if args.screenshot is None:
        app.run()
    else:
        try:
            app.screenshot(args.screenshot, args.ticks)
        except OSError as exc:
            # A missing or read-only folder, or a directory as the target.
            parser.error(f"cannot write screenshot {args.screenshot}: {exc.strerror or exc}")
    return 0
