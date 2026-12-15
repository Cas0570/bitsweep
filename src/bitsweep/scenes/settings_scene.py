"""The settings screen behind the menu's Settings button."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Final, Protocol

import pygame

from bitsweep.audio.sound_player import SoundPlayer
from bitsweep.config.constants import SCREEN_WIDTH, SPRITE_SIZE, TILE_SIZE
from bitsweep.config.settings import (
    DEFAULT_KEY_BINDINGS,
    MAX_SCALE,
    MAX_STARTING_LIVES,
    MIN_SCALE,
    MIN_STARTING_LIVES,
    Settings,
)
from bitsweep.controls.keyboard import RESERVED_KEYS
from bitsweep.rendering.animation import Animation
from bitsweep.rendering.sprite_sheet import SpriteSheet
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.theme import Theme
from bitsweep.scenes.menu_scene import CONFIRM_KEYS
from bitsweep.scenes.scene import Scene

_SETTINGS_TITLE: Final = "SETTINGS"
_SETTINGS_HINT: Final = "ENTER CHANGE  ESC BACK"
_PRESS_KEY_TEXT: Final = "PRESS A KEY"
KEY_RESERVED_TEXT: Final = "KEY RESERVED"
KEY_IN_USE_TEXT: Final = "IN USE BY {action}"
_VOLUME_PREVIEW_SOUND: Final = "munch_a"
# Layout in tiles of the 28 x 36 tile logical screen.
_TITLE_ROW: Final = 2
_FIRST_ENTRY_ROW: Final = 5
_ENTRY_ROW_STEP: Final = 2
_STATUS_ROW: Final = 31  # status line (key capture prompts and errors)
_HINT_ROW: Final = 33
_CURSOR_COL: Final = 0
_LABEL_COL: Final = 2
_VALUE_COL: Final = 13
_VALUE_END_COL: Final = 27  # exclusive
# Volume slider: 11 pellet marks one tile apart for 0 to 100 percent.
VOLUME_STEPS: Final = 10
_VOLUME_STEP: Final = 1 / VOLUME_STEPS
SLIDER_FIRST_X: Final = _VALUE_COL * TILE_SIZE + TILE_SIZE // 2  # centre of the 0 mark
SLIDER_SPACING: Final = TILE_SIZE
_DOT_SIZE: Final = 2  # px, the size of a maze dot
_DISC_RADIUS: Final = TILE_SIZE // 2  # px, an 8 x 8 disc like an energizer
_PERCENT: Final = 100


def slider_mark(volume: float) -> int:
    """Return the slider mark (0 to ``VOLUME_STEPS``) nearest to ``volume``."""
    return max(0, min(VOLUME_STEPS, round(volume * VOLUME_STEPS)))


def slider_volume(mark: int) -> float:
    """Return the volume of slider mark ``mark``, clamped to the slider."""
    return round(max(0, min(VOLUME_STEPS, mark)) * _VOLUME_STEP, 2)


def slider_mark_x(mark: int) -> int:
    """Return the logical x pixel at the centre of slider mark ``mark``."""
    return SLIDER_FIRST_X + mark * SLIDER_SPACING


def slider_volume_at(x: int) -> float:
    """Return the volume of the slider mark nearest to the logical x pixel ``x``."""
    return slider_volume(round((x - SLIDER_FIRST_X) / SLIDER_SPACING))


def _entry_row(index: int) -> int:
    """Return the text row of the entry at ``index``."""
    return _FIRST_ENTRY_ROW + index * _ENTRY_ROW_STEP


def entry_rect(index: int) -> pygame.Rect:
    """Return the full-width logical pixel band of the entry at ``index``."""
    # Each band is _ENTRY_ROW_STEP tiles tall and centred on the 8 px text row, so adjacent
    # bands touch without gaps and hover hit-testing has no dead rows.
    top = _entry_row(index) * TILE_SIZE - (_ENTRY_ROW_STEP * TILE_SIZE - TILE_SIZE) // 2
    return pygame.Rect(0, top, SCREEN_WIDTH, _ENTRY_ROW_STEP * TILE_SIZE)


class SettingsEditor(Protocol):
    """What an entry may read and change on the settings screen."""

    @property
    def settings(self) -> Settings:
        """Return the settings shown."""
        ...

    @property
    def rebinding(self) -> str | None:
        """Return the action waiting for a new key, if any."""
        ...

    def change(self, settings: Settings) -> None:
        """Show and apply new settings."""

    def start_rebind(self, action: str) -> None:
        """Wait for the next key press to bind it to ``action``."""

    def back(self) -> None:
        """Leave the screen."""


class Painter:
    """Draw text and pellet-like marks with the theme's font and colours."""

    def __init__(self, theme: Theme) -> None:
        """Take the font, colours and the life icon from ``theme``."""
        self._font = BitmapFont(theme.font, theme.manifest.font)
        self._charset = frozenset(theme.manifest.font.charset)
        self._text_color = theme.colors["text"]
        self._accent_color = theme.colors["text_accent"]
        self._pellet_color = theme.colors["pellet"]
        self._dim_color = theme.colors["wall"]
        sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
        animation = theme.manifest.animations["player.move.left"]
        self._life_icon = Animation(sheet, animation).current_frame  # as in the HUD

    @property
    def text_color(self) -> tuple[int, int, int]:
        """Return the colour of plain text."""
        return self._text_color

    @property
    def accent_color(self) -> tuple[int, int, int]:
        """Return the colour of highlighted text and the selected knob."""
        return self._accent_color

    @property
    def pellet_color(self) -> tuple[int, int, int]:
        """Return the colour of lit slider marks, the knob and the cursor."""
        return self._pellet_color

    @property
    def dim_color(self) -> tuple[int, int, int]:
        """Return the colour of unlit slider marks and free life slots."""
        return self._dim_color

    @property
    def life_icon(self) -> pygame.Surface:
        """Return the player frame drawn once per starting life."""
        return self._life_icon

    def printable(self, text: str) -> str:
        """Return ``text`` in capitals with characters the font lacks shown as ``-``."""
        return "".join(char if char in self._charset else "-" for char in text.upper())

    def text(
        self, surface: pygame.Surface, text: str, col: int, row: int, color: tuple[int, int, int]
    ) -> None:
        """Draw ``text`` at a tile position."""
        self._font.draw(surface, self.printable(text), col, row, color)

    def centred(
        self, surface: pygame.Surface, text: str, row: int, color: tuple[int, int, int]
    ) -> None:
        """Draw ``text`` centred on the screen at tile ``row``."""
        shown = self.printable(text)  # measured as drawn: upper() can change the length
        x = (SCREEN_WIDTH - BitmapFont.width(shown)) // 2
        self._font.draw_at(surface, shown, x, row * TILE_SIZE, color)

    def right(
        self, surface: pygame.Surface, text: str, row: int, color: tuple[int, int, int]
    ) -> None:
        """Draw ``text`` so that it ends at ``_VALUE_END_COL``."""
        shown = self.printable(text)
        self._font.draw(surface, shown, _VALUE_END_COL - len(shown), row, color)

    @staticmethod
    def dot(surface: pygame.Surface, center: tuple[int, int], color: tuple[int, int, int]) -> None:
        """Draw a 2 x 2 maze-dot mark centred on ``center``."""
        half = _DOT_SIZE // 2
        surface.fill(color, (center[0] - half, center[1] - half, _DOT_SIZE, _DOT_SIZE))

    @staticmethod
    def disc(surface: pygame.Surface, center: tuple[int, int], color: tuple[int, int, int]) -> None:
        """Draw an 8 x 8 energizer-like disc centred on ``center``."""
        pygame.draw.circle(surface, color, center, _DISC_RADIUS)


class SettingsEntry(ABC):
    """One line of the settings screen: a label and a value that can change."""

    def __init__(self, label: str) -> None:
        """Create the entry with its ``label``."""
        self._label = label

    @property
    def label(self) -> str:
        """Return the label drawn on the left."""
        return self._label

    def adjust(self, editor: SettingsEditor, step: int) -> None:  # noqa: ARG002 - default ignores
        """React to Left (``-1``) or Right (``+1``); nothing by default."""
        return None

    def press(self, editor: SettingsEditor) -> None:
        """React to Enter, Space or a click; a step forward by default."""
        self.adjust(editor, 1)

    def click(self, editor: SettingsEditor, x: int) -> None:  # noqa: ARG002 - only sliders read x
        """React to a left click at logical x pixel ``x``; like ``press`` by default."""
        self.press(editor)

    def drag(self, editor: SettingsEditor, x: int) -> bool:  # noqa: ARG002 - only sliders drag
        """Follow a mouse drag to ``x``; return whether this entry is draggable."""
        return False

    @abstractmethod
    def draw_value(
        self,
        surface: pygame.Surface,
        painter: Painter,
        row: int,
        editor: SettingsEditor,
        selected: bool,
    ) -> None:
        """Draw the value part of the line at tile ``row``."""


class VolumeEntry(SettingsEntry):
    """A slider of pellet marks with an energizer-like knob."""

    def __init__(self) -> None:
        """Create the volume slider."""
        super().__init__("VOLUME")

    def adjust(self, editor: SettingsEditor, step: int) -> None:
        """Move the knob one mark."""
        self._set(editor, slider_volume(slider_mark(editor.settings.volume) + step))

    def press(self, editor: SettingsEditor) -> None:
        """Enter does nothing on the slider; Left and Right move it."""

    def click(self, editor: SettingsEditor, x: int) -> None:
        """Jump to the mark nearest to the click."""
        self._set(editor, slider_volume_at(x))

    def drag(self, editor: SettingsEditor, x: int) -> bool:
        """Follow the mouse to the nearest mark."""
        self._set(editor, slider_volume_at(x))
        return True

    @staticmethod
    def _set(editor: SettingsEditor, volume: float) -> None:
        if volume != editor.settings.volume:
            editor.change(replace(editor.settings, volume=volume))

    def draw_value(
        self,
        surface: pygame.Surface,
        painter: Painter,
        row: int,
        editor: SettingsEditor,
        selected: bool,
    ) -> None:
        """Draw lit marks up to the knob, dim marks after it and the percentage."""
        knob = slider_mark(editor.settings.volume)
        y = row * TILE_SIZE + TILE_SIZE // 2
        for mark in range(VOLUME_STEPS + 1):
            color = painter.pellet_color if mark <= knob else painter.dim_color
            painter.dot(surface, (slider_mark_x(mark), y), color)
        knob_color = painter.accent_color if selected else painter.pellet_color
        painter.disc(surface, (slider_mark_x(knob), y), knob_color)
        percent = str(round(editor.settings.volume * _PERCENT))
        painter.right(
            surface, percent, row, painter.accent_color if selected else painter.text_color
        )


class ChoiceEntry[T](SettingsEntry):
    """A value picked from a fixed list; Left/Right step, Enter cycles."""

    def __init__(
        self,
        label: str,
        options: Sequence[T],
        get: Callable[[Settings], T],
        put: Callable[[Settings, T], Settings],
        text: Callable[[T], str],
        *,
        wrap: bool,
    ) -> None:
        """Create the chooser.

        Args:
            label: The label on the left.
            options: The values in display order; at least one.
            get: Read the value from settings.
            put: Return settings with a new value.
            text: The value as shown.
            wrap: Whether Left/Right wrap around the ends (toggles) or stop (numbers).
        """
        super().__init__(label)
        self._options = tuple(options)
        self._get = get
        self._put = put
        self._text = text
        self._wrap = wrap

    def _index(self, settings: Settings) -> int:
        value = self._get(settings)
        return self._options.index(value) if value in self._options else 0

    def adjust(self, editor: SettingsEditor, step: int) -> None:
        """Step to the previous or next option."""
        index = self._index(editor.settings) + step
        if self._wrap:
            index %= len(self._options)
        else:
            index = max(0, min(len(self._options) - 1, index))
        self._choose(editor, self._options[index])

    def press(self, editor: SettingsEditor) -> None:
        """Cycle to the next option, wrapping after the last."""
        self._choose(editor, self._options[(self._index(editor.settings) + 1) % len(self._options)])

    def _choose(self, editor: SettingsEditor, value: T) -> None:
        if value != self._get(editor.settings):
            editor.change(self._put(editor.settings, value))

    def draw_value(
        self,
        surface: pygame.Surface,
        painter: Painter,
        row: int,
        editor: SettingsEditor,
        selected: bool,
    ) -> None:
        """Draw the current option's text."""
        color = painter.accent_color if selected else painter.text_color
        painter.text(surface, self._text(self._get(editor.settings)), _VALUE_COL, row, color)


class LivesEntry(ChoiceEntry[int]):
    """The starting lives as player icons, with pellet marks for the free slots."""

    def __init__(self) -> None:
        """Create the 1 to 5 lives selector."""
        super().__init__(
            "LIVES",
            range(MIN_STARTING_LIVES, MAX_STARTING_LIVES + 1),
            lambda settings: settings.starting_lives,
            lambda settings, lives: replace(settings, starting_lives=lives),
            str,
            wrap=False,
        )

    def click(self, editor: SettingsEditor, x: int) -> None:
        """Pick the count of the icon slot under the click; elsewhere cycle."""
        # Slots are SPRITE_SIZE px wide from the value column; slot n means n + 1 lives.
        slot = (x - _VALUE_COL * TILE_SIZE) // SPRITE_SIZE
        if 0 <= slot < MAX_STARTING_LIVES and x >= _VALUE_COL * TILE_SIZE:
            self._choose(editor, slot + 1)
        else:
            self.press(editor)

    def draw_value(
        self,
        surface: pygame.Surface,
        painter: Painter,
        row: int,
        editor: SettingsEditor,
        selected: bool,
    ) -> None:
        """Draw one life icon per life, a dot per unused slot and the number."""
        lives = editor.settings.starting_lives
        top = row * TILE_SIZE + (TILE_SIZE - SPRITE_SIZE) // 2
        for slot in range(MAX_STARTING_LIVES):
            x = _VALUE_COL * TILE_SIZE + slot * SPRITE_SIZE
            if slot < lives:
                surface.blit(painter.life_icon, (x, top))
            else:
                center = (x + SPRITE_SIZE // 2, row * TILE_SIZE + TILE_SIZE // 2)
                painter.dot(surface, center, painter.dim_color)
        color = painter.accent_color if selected else painter.text_color
        painter.right(surface, str(lives), row, color)


class KeyEntry(SettingsEntry):
    """The keys of one action; Enter waits for a new key."""

    def __init__(self, action: str) -> None:
        """Create the line for ``action`` (a ``DEFAULT_KEY_BINDINGS`` name)."""
        super().__init__(f"KEY {action.upper()}")
        self._action = action

    @property
    def action(self) -> str:
        """Return the action this line binds."""
        return self._action

    def press(self, editor: SettingsEditor) -> None:
        """Wait for the next key press."""
        editor.start_rebind(self._action)

    def draw_value(
        self,
        surface: pygame.Surface,
        painter: Painter,
        row: int,
        editor: SettingsEditor,
        selected: bool,
    ) -> None:
        """Draw the key names, or the prompt while waiting for a key."""
        if editor.rebinding == self._action:
            painter.text(surface, _PRESS_KEY_TEXT, _VALUE_COL, row, painter.accent_color)
            return
        names = " ".join(editor.settings.key_bindings.get(self._action, ()))
        text = names[: _VALUE_END_COL - _VALUE_COL]
        color = painter.accent_color if selected else painter.text_color
        painter.text(surface, text, _VALUE_COL, row, color)


class ActionEntry(SettingsEntry):
    """A line without a value that runs ``on_press`` (Reset, Back)."""

    def __init__(self, label: str, on_press: Callable[[SettingsEditor], None]) -> None:
        """Create the line."""
        super().__init__(label)
        self._on_press = on_press

    def press(self, editor: SettingsEditor) -> None:
        """Run the action."""
        self._on_press(editor)

    def draw_value(
        self,
        surface: pygame.Surface,
        painter: Painter,
        row: int,
        editor: SettingsEditor,
        selected: bool,
    ) -> None:
        """Nothing to draw."""


def _default_entries(
    themes: Sequence[str], *, window_options: bool = True
) -> tuple[SettingsEntry, ...]:
    """Return every settings line, top to bottom.

    Args:
        themes: The theme folder names to choose from.
        window_options: Whether to offer the scale and fullscreen lines.
    """
    window: tuple[SettingsEntry, ...] = (
        ChoiceEntry(
            "SCALE",
            range(MIN_SCALE, MAX_SCALE + 1),
            lambda settings: settings.scale,
            lambda settings, scale: replace(settings, scale=scale),
            lambda scale: f"{scale}X",
            wrap=False,
        ),
        ChoiceEntry(
            "FULLSCREEN",
            (False, True),
            lambda settings: settings.fullscreen,
            lambda settings, on: replace(settings, fullscreen=on),
            lambda on: "ON" if on else "OFF",
            wrap=True,
        ),
    )
    return (
        VolumeEntry(),
        LivesEntry(),
        *(window if window_options else ()),
        ChoiceEntry(
            "THEME",
            tuple(themes),
            lambda settings: settings.theme,
            lambda settings, theme: replace(settings, theme=theme),
            str.upper,
            wrap=True,
        ),
        *(KeyEntry(action) for action in DEFAULT_KEY_BINDINGS),
        ActionEntry("RESET DEFAULTS", lambda editor: editor.change(Settings())),
        ActionEntry("BACK", lambda editor: editor.back()),
    )


class SettingsScene(Scene):
    """Show and edit every setting; changes go to ``on_change`` at once.

    Up/Down choose a line (the mouse highlights on hover), Left/Right change it,
    Enter or Space (or a left click) presses it, and the volume knob follows a
    mouse drag. On a key line Enter waits for a new key: Escape cancels, reserved
    keys and keys of other actions are refused. Escape otherwise calls ``on_back``.
    """

    def __init__(
        self,
        theme: Theme,
        settings: Settings,
        on_change: Callable[[Settings], None],
        on_back: Callable[[], None],
        *,
        themes: Sequence[str],
        preview: SoundPlayer | None = None,
        selected: int = 0,
        window_options: bool = True,
    ) -> None:
        """Build the screen.

        Args:
            theme: The loaded theme (font, colours, life icon).
            settings: The settings in effect.
            on_change: Receives the full settings after each change.
            on_back: Called by Escape and the Back line.
            themes: The theme names the theme line offers.
            preview: Plays a short sound at the new volume when the slider moves.
            selected: The line highlighted first.
            window_options: Whether to offer the scale and fullscreen lines; a browser page
                has neither.
        """
        self._settings = settings
        self._on_change = on_change
        self._on_back = on_back
        self._preview = preview
        self._entries = _default_entries(themes, window_options=window_options)
        self._selected = max(0, min(len(self._entries) - 1, selected))
        self._painter = Painter(theme)
        self._rebinding: str | None = None
        self._message = ""
        self._dragging = False

    @property
    def settings(self) -> Settings:
        """Return the settings shown."""
        return self._settings

    @property
    def entries(self) -> tuple[SettingsEntry, ...]:
        """Return the lines from top to bottom."""
        return self._entries

    @property
    def selected(self) -> int:
        """Return the index of the highlighted line."""
        return self._selected

    @property
    def rebinding(self) -> str | None:
        """Return the action waiting for a new key, if any."""
        return self._rebinding

    @property
    def message(self) -> str:
        """Return the notice under the lines (refused keys)."""
        return self._message

    def sync(self, settings: Settings) -> None:
        """Show ``settings`` changed elsewhere (F11) without reporting them back."""
        self._settings = settings

    def change(self, settings: Settings) -> None:
        """Show ``settings``, report them and preview a new volume."""
        volume_changed = settings.volume != self._settings.volume
        self._settings = settings
        self._message = ""
        self._on_change(settings)
        if volume_changed and self._preview is not None:
            self._preview.set_volume(settings.volume)
            self._preview.play(_VOLUME_PREVIEW_SOUND)

    def start_rebind(self, action: str) -> None:
        """Wait for the next key press to bind it to ``action``."""
        self._rebinding = action
        self._message = ""

    def back(self) -> None:
        """Leave the screen."""
        self._on_back()

    def entry_at(self, pos: tuple[int, int]) -> int | None:
        """Return the index of the line under a logical pixel position, if any."""
        for index in range(len(self._entries)):
            if entry_rect(index).collidepoint(pos):
                return index
        return None

    def handle_event(self, event: pygame.event.Event) -> None:
        """Navigate, change values, capture a key for rebinding or go back."""
        if self._rebinding is not None:
            if event.type == pygame.KEYDOWN:
                self._capture(self._rebinding, event.key)
            return
        if event.type == pygame.KEYDOWN:
            self._key_down(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_down(event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._dragging = False
        elif event.type == pygame.MOUSEMOTION:
            self._mouse_motion(event.pos)

    def _mouse_down(self, pos: tuple[int, int]) -> None:
        """Select the line under ``pos``; start a drag on the slider, otherwise click it."""
        hit = self.entry_at(pos)
        if hit is None:
            return
        self._selected = hit
        entry = self._entries[hit]
        self._dragging = entry.drag(self, pos[0])
        if not self._dragging:
            entry.click(self, pos[0])

    def _mouse_motion(self, pos: tuple[int, int]) -> None:
        """Follow a slider drag, or highlight the line under ``pos``."""
        if self._dragging:
            self._entries[self._selected].drag(self, pos[0])
            return
        hovered = self.entry_at(pos)
        if hovered is not None:
            self._selected = hovered

    def _key_down(self, key: int) -> None:
        entry = self._entries[self._selected]
        if key == pygame.K_ESCAPE:
            self.back()
        elif key == pygame.K_UP:
            self._selected = (self._selected - 1) % len(self._entries)
        elif key == pygame.K_DOWN:
            self._selected = (self._selected + 1) % len(self._entries)
        elif key == pygame.K_LEFT:
            entry.adjust(self, -1)
        elif key == pygame.K_RIGHT:
            entry.adjust(self, 1)
        elif key in CONFIRM_KEYS:
            entry.press(self)

    def _capture(self, action: str, key: int) -> None:
        if key == pygame.K_ESCAPE:
            self._rebinding = None
            return
        name = pygame.key.name(key)
        if key in RESERVED_KEYS or not name:
            self._message = KEY_RESERVED_TEXT
            return
        bindings = self._settings.key_bindings
        owner = next(
            (
                other
                for other, names in bindings.items()
                if other != action and key in _key_codes(names)
            ),
            None,
        )
        if owner is not None:
            self._message = KEY_IN_USE_TEXT.format(action=owner.upper())
            return
        # The new key replaces the first (shown first) key; the other keys stay.
        old = bindings.get(action, ())
        rest = tuple(
            other for other, code in zip(old[1:], _key_codes(old[1:]), strict=True) if code != key
        )
        self._rebinding = None
        self.change(replace(self._settings, key_bindings={**bindings, action: (name, *rest)}))

    def update(self) -> None:
        """Nothing advances on this screen."""

    def draw(self, surface: pygame.Surface) -> None:
        """Draw the title, every line, the notice and the hint."""
        painter = self._painter
        surface.fill((0, 0, 0))
        painter.centred(surface, _SETTINGS_TITLE, _TITLE_ROW, painter.accent_color)
        for index, entry in enumerate(self._entries):
            row = _entry_row(index)
            selected = index == self._selected
            if selected:
                center = (
                    _CURSOR_COL * TILE_SIZE + TILE_SIZE // 2,
                    row * TILE_SIZE + TILE_SIZE // 2,
                )
                painter.disc(surface, center, painter.pellet_color)
            color = painter.accent_color if selected else painter.text_color
            painter.text(surface, entry.label, _LABEL_COL, row, color)
            entry.draw_value(surface, painter, row, self, selected)
        if self._message:
            painter.centred(surface, self._message, _STATUS_ROW, painter.accent_color)
        painter.centred(surface, _SETTINGS_HINT, _HINT_ROW, painter.text_color)


def _key_codes(names: Sequence[str]) -> tuple[int | None, ...]:
    """Return the pygame key code of each name (``None`` for an unknown name)."""
    codes: list[int | None] = []
    for name in names:
        try:
            codes.append(pygame.key.key_code(name))
        except ValueError:
            codes.append(None)
    return tuple(codes)
