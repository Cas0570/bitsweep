"""Tests for the zip theme creator; every source picture and sound is synthetic."""

import array
import io
import json
import shutil
import subprocess
import wave
import zipfile
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pygame
import pytest

from bitsweep.config import settings
from bitsweep.resources import theme_builder
from bitsweep.resources.manifest import SOUND_KEYS, ThemeManifest
from bitsweep.resources.theme import ThemeLoader
from bitsweep.resources.theme_builder import (
    SOURCE_TEMPLATE_DIR,
    TEMPLATE_NAME,
    BuildError,
    ask_name,
    blank_unused,
    create_theme,
    cut_font,
    load_template,
    main,
    used_rects,
)
from tests.support.local_themes import UseRoot

_RATE = 44_100
_SPRITES_SIZE = (192, 160)
_FONT_SIZE = (128, 24)


@pytest.fixture(autouse=True)
def _no_ffmpeg(monkeypatch: pytest.MonkeyPatch) -> None:
    """Decode the test WAV files in Python so results do not depend on ffmpeg."""
    monkeypatch.setattr("bitsweep.resources.theme_builder.shutil.which", lambda name: None)


def _png(surface: pygame.Surface) -> bytes:
    stream = io.BytesIO()
    pygame.image.save(surface, stream, "x.png")
    return stream.getvalue()


def _wav(samples: list[int], rate: int = _RATE) -> bytes:
    stream = io.BytesIO()
    with wave.open(stream, "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        out.writeframes(array.array("h", samples).tobytes())
    return stream.getvalue()


def _tone(count: int, amplitude: int) -> list[int]:
    """A square wave: every sample is loud, so trimming keeps exactly ``count`` samples."""
    return [amplitude if i % 2 else -amplitude for i in range(count)]


def _template_sprites() -> pygame.Surface:
    sheet = pygame.Surface(_SPRITES_SIZE, pygame.SRCALPHA)
    for row in range(_SPRITES_SIZE[1] // 16):
        for col in range(_SPRITES_SIZE[0] // 16):
            sheet.fill((20 * col, 20 * row, 200, 255), (col * 16 + 4, row * 16 + 4, 8, 8))
    return sheet


def _template_font() -> pygame.Surface:
    font = pygame.Surface(_FONT_SIZE, pygame.SRCALPHA)
    for index in range(48):
        font.fill((255, 255, 255, 255), ((index % 16) * 8 + 2, (index // 16) * 8 + 2, 4, 5))
    return font


def _zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def _samples(path: Path) -> list[int]:
    """Return the samples of a mono 16-bit WAV file."""
    with wave.open(str(path)) as sound:
        assert (sound.getnchannels(), sound.getsampwidth()) == (1, 2)
        return array.array("h", sound.readframes(sound.getnframes())).tolist()


def _template_files() -> dict[str, bytes]:
    quiet = [0] * 500
    return {
        "art/sprites.png": _png(_template_sprites()),
        "art/font.png": _png(_template_font()),
        "sounds/munch_a.wav": _wav(quiet + _tone(300, 3000) + quiet),
        "sounds/death.wav": _wav(_tone(200, 20000)),
    }


def test_template_validates_against_the_manifest_schema(tmp_path: Path) -> None:
    # The fill-in template, with comments and build options removed, is a valid manifest.
    data = load_template()
    assert "build" in data
    del data["build"]
    pygame.image.save(pygame.Surface(_SPRITES_SIZE), tmp_path / "sprites.png")
    pygame.image.save(pygame.Surface(_FONT_SIZE), tmp_path / "font.png")
    for key in SOUND_KEYS:
        (tmp_path / f"{key}.wav").write_bytes(_wav([0] * 10))
    manifest = ThemeManifest.from_dict(data, tmp_path)
    assert set(manifest.sounds) == set(SOUND_KEYS)
    assert manifest.attract is not None and manifest.points
    raw = json.loads((SOURCE_TEMPLATE_DIR / "manifest.template.json").read_text(encoding="utf-8"))
    assert "_help" in raw and "_help" in raw["build"]["sounds"]
    assert set(raw["build"]["sounds"]) - {"_help"} == set(SOUND_KEYS)


def test_template_dir_holds_the_guide_and_manifest() -> None:
    assert SOURCE_TEMPLATE_DIR.is_dir()
    for name in ("README.md", "manifest.template.json"):
        assert (SOURCE_TEMPLATE_DIR / name).is_file()


def test_zip_without_manifest_uses_the_template_layout(
    tmp_path: Path, themes_root: UseRoot
) -> None:
    source = _zip(tmp_path / "mine.zip", _template_files())
    themes = tmp_path / "themes"
    report = create_theme(source, "my-theme_1", themes)

    assert report.folder == themes / "my-theme_1"
    assert set(report.silent_sounds) == set(SOUND_KEYS) - {"munch_a", "death"}
    themes_root(themes)
    theme = ThemeLoader.load("my-theme_1")
    assert theme.manifest.name == "my-theme_1"
    assert theme.maze_image is None  # no maze.png: the game draws its walls
    assert theme.sprite_sheet.get_size() == _SPRITES_SIZE
    assert theme.manifest.animations["player.death"].frames[0] == (1, 1)
    written = json.loads((report.folder / "manifest.json").read_text(encoding="utf-8"))
    assert "build" not in written and "_help" not in json.dumps(written)
    with wave.open(str(report.folder / "munch_a.wav")) as munch:
        assert munch.getframerate() == _RATE
        samples = array.array("h", munch.readframes(munch.getnframes()))
    assert len(samples) == 300  # leading and trailing silence trimmed
    assert max(abs(value) for value in samples) == theme_builder.DEFAULT_PEAK  # level matched


def test_missing_required_files_are_listed_and_nothing_changes(tmp_path: Path) -> None:
    themes = tmp_path / "themes"
    (themes / "old").mkdir(parents=True)
    (themes / "old" / "keep.txt").write_text("x", encoding="utf-8")
    source = _zip(tmp_path / "bad.zip", {"readme.txt": b"no art"})
    with pytest.raises(BuildError, match=r"font\.png, sprites\.png"):
        create_theme(source, "old", themes, force=True)
    assert (themes / "old" / "keep.txt").is_file()
    assert sorted(path.name for path in themes.iterdir()) == ["old"]


def test_theme_names_are_checked(tmp_path: Path) -> None:
    source = _zip(tmp_path / "mine.zip", _template_files())
    themes = tmp_path / "themes"
    for bad in ("", "a b", "../x", "naïve"):
        with pytest.raises(BuildError, match="letters"):
            create_theme(source, bad, themes)
    create_theme(source, "taken", themes)
    with pytest.raises(BuildError, match="already exists"):
        create_theme(source, "taken", themes)
    create_theme(source, "taken", themes, force=True)
    answers = iter(["bad name", "taken", "fresh"])
    assert ask_name(themes, False, lambda prompt: next(answers)) == "fresh"


def test_main_reports_a_failed_build(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = _zip(tmp_path / "bad.zip", {})
    args = [str(source), "--name", "x", "--dest", str(tmp_path / "themes")]
    assert main(args) == 1
    assert "No theme was changed" in capsys.readouterr().err
    good = _zip(tmp_path / "good.zip", _template_files())
    assert main([str(good), "--name", "x", "--dest", str(tmp_path / "themes")]) == 0
    assert "silent" in capsys.readouterr().out


# --- unusable sources fail cleanly ------------------------------------------------------------


def _themes_with_old(tmp_path: Path) -> Path:
    themes = tmp_path / "themes"
    (themes / "old").mkdir(parents=True)
    (themes / "old" / "keep.txt").write_text("x", encoding="utf-8")
    return themes


def _snapshot(themes: Path) -> list[str]:
    return sorted(path.relative_to(themes).as_posix() for path in themes.rglob("*"))


def _assert_clean_failure(
    source: Path, themes: Path, capsys: pytest.CaptureFixture[str], reason: str
) -> None:
    """``main`` exits 1 with the clean message and leaves every theme folder as it was."""
    before = _snapshot(themes)
    assert main([str(source), "--name", "old", "--force", "--dest", str(themes)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("bitsweep-make-theme: ") and "No theme was changed." in err
    assert "Traceback" not in err
    assert reason in err
    assert _snapshot(themes) == before


def _patched_zip(path: Path, data: bytes, *, flag: int = 0, method: int | None = None) -> Path:
    """Write a one-member stored zip, then patch its headers' flag bits and compression method.

    ``zipfile`` resets both fields on writing, so the headers are patched in place: the
    local header (at offset 0) keeps them at offsets 6 and 8, the central header at 8 and 10.
    """
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("sprites.png", data)
    raw = bytearray(stream.getvalue())
    central = raw.find(b"PK\x01\x02")
    for flag_at, method_at in ((6, 8), (central + 8, central + 10)):
        raw[flag_at] |= flag
        if method is not None:
            raw[method_at : method_at + 2] = method.to_bytes(2, "little")
    path.write_bytes(bytes(raw))
    return path


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        pytest.param({"flag": 0x1}, "sprites.png is encrypted", id="encrypted"),
        pytest.param({"method": 99}, "not a readable zip file", id="unsupported-compression"),
        pytest.param(
            {"method": zipfile.ZIP_DEFLATED}, "not a readable zip file", id="bad-deflate-data"
        ),
    ],
)
def test_unreadable_zip_members_are_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], patch: dict[str, int], reason: str
) -> None:
    themes = _themes_with_old(tmp_path)
    # Stored bytes of 0xFF are not a valid deflate stream once the method says "deflated".
    source = _patched_zip(tmp_path / "bad.zip", b"\xff" * 4, **patch)
    _assert_clean_failure(source, themes, capsys, reason)


def test_too_many_members_are_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(theme_builder, "MAX_MEMBERS", 3)
    themes = _themes_with_old(tmp_path)
    files = {f"extra/{index}.txt": b"x" for index in range(4)}
    _assert_clean_failure(_zip(tmp_path / "many.zip", files), themes, capsys, "more than 3 files")


def test_too_much_data_in_total_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(theme_builder, "MAX_TOTAL_BYTES", 10)
    themes = _themes_with_old(tmp_path)
    files = {"a.txt": b"x" * 6, "b.txt": b"x" * 6}  # each under the cap, together over it
    source = _zip(tmp_path / "big.zip", files)
    _assert_clean_failure(source, themes, capsys, "more than 10 bytes")


def test_member_caps_leave_room_for_a_real_theme() -> None:
    # A real theme has up to three pictures, a manifest and one file per sound key.
    real_theme_files = len(SOUND_KEYS) + 4
    assert 10 * real_theme_files <= theme_builder.MAX_MEMBERS
    assert 2 * theme_builder.MAX_MEMBER_BYTES <= theme_builder.MAX_TOTAL_BYTES


@pytest.mark.parametrize(
    ("build", "font", "reason"),
    [
        pytest.param([], None, "build: expected an object", id="build-list"),
        pytest.param({"maze": []}, None, "build.maze: expected an object", id="maze-list"),
        pytest.param({"sprites": "x"}, None, "build.sprites: expected an object", id="sprites"),
        pytest.param({"font": [1]}, None, "build.font: expected an object", id="font"),
        pytest.param({"audio": 7}, None, "build.audio: expected an object", id="audio"),
        pytest.param({"sounds": []}, None, "build.sounds: expected an object", id="sounds"),
        pytest.param(
            {"audio": {"sample_rate": 4000}},
            None,
            "build.audio: expected sample_rate >= 8000 and peak 1..32767",
            id="low-rate",
        ),
        pytest.param(
            {"audio": {"peak": 40_000}},
            None,
            "build.audio: expected sample_rate >= 8000 and peak 1..32767",
            id="high-peak",
        ),
        pytest.param(
            {"maze": {"source": 3}}, None, "build.maze.source: expected a file name", id="source"
        ),
        pytest.param(
            {"font": {"keep": "AB"}},
            {"glyph_size": [0, 8]},
            "font.glyph_size: expected [width, height]",
            id="zero-glyph",
        ),
        pytest.param(
            {"font": {"keep": "AB"}},
            {"glyph_size": "8x8"},
            "font.glyph_size: expected [width, height]",
            id="text-glyph",
        ),
        pytest.param(
            {"maze": {"wall_color": "#0A14FA", "min_component": "many"}},
            None,
            "build.maze.min_component: expected a number from 0",
            id="min-component",
        ),
    ],
)
def test_badly_shaped_build_options_are_a_clean_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    build: object,
    font: dict[str, Any] | None,
    reason: str,
) -> None:
    data = load_template()
    data["build"] = build
    if font is not None:
        data["font"] = {**data["font"], **font}
    files = {
        **_template_files(),
        "maze.png": _png(pygame.Surface((224, 248))),
        "manifest.json": json.dumps(data).encode(),
    }
    themes = _themes_with_old(tmp_path)
    _assert_clean_failure(_zip(tmp_path / "shape.zip", files), themes, capsys, reason)


type _Changes = dict[str, bytes | None]  # files to add or replace; None takes a file out


def _source(changes: _Changes) -> dict[str, bytes]:
    """Return the template source with ``changes`` applied."""
    files = {**_template_files(), **changes}
    return {name: data for name, data in files.items() if data is not None}


def _manifest(change: Callable[[dict[str, Any]], object]) -> bytes:
    """Return the template manifest, changed by ``change``, as the bytes of a manifest file."""
    data = load_template()
    change(data)
    return json.dumps(data).encode()


def _build_options(build: dict[str, Any]) -> bytes:
    """Return the template manifest with ``build`` as its build options."""
    return _manifest(lambda data: data.update(build=build))


def _maze(size: tuple[int, int] = (224, 248)) -> bytes:
    """Return a black maze picture."""
    return _png(pygame.Surface(size))


def _ghost_as_text(data: dict[str, Any]) -> None:
    data["attract"]["ghosts"][0] = "chaser"


def _frame_of_one_number(data: dict[str, Any]) -> None:
    """Give the first animation a frame without a row and ask for unused cells to be blanked."""
    data["animations"][next(iter(data["animations"]))]["frames"] = [[1]]
    data["build"] = {"sprites": {"blank_unused": True}}


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        pytest.param(
            lambda: {"extra/sprites.png": b"x"},
            "holds more than one sprites.png",
            id="one-name-twice",
        ),
        pytest.param(
            lambda: {"manifest.json": b"{not json"},
            "manifest.json is not valid JSON",
            id="manifest-not-json",
        ),
        pytest.param(
            lambda: {"manifest.json": b"\xff\xfe"},
            "manifest.json is not valid JSON",
            id="manifest-not-utf8",
        ),
        pytest.param(
            lambda: {"manifest.json": b"[1, 2]"},
            "manifest.json must hold a JSON object",
            id="manifest-list",
        ),
        pytest.param(
            lambda: {"art/sprites.png": b"not a picture"},
            "sprites.png is not a readable image",
            id="sprites-not-a-picture",
        ),
        pytest.param(
            lambda: {"manifest.json": _build_options({"sprites": {"transparent": "black"}})},
            "build.sprites.transparent: expected a #RRGGBB colour",
            id="colour-by-name",
        ),
        pytest.param(
            lambda: {"manifest.json": _build_options({"sprites": {"region": [0, 0, 16]}})},
            "build.sprites.region: expected [x, y, width, height]",
            id="region-of-three-numbers",
        ),
        pytest.param(
            lambda: {"manifest.json": _build_options({"sprites": {"region": [0, 0, 999, 16]}})},
            "build.sprites.region: [0, 0, 999, 16] is not inside the (192, 160) picture",
            id="region-outside-the-picture",
        ),
        pytest.param(
            lambda: {
                "maze.png": _maze(),
                "manifest.json": _build_options({"maze": {"door_color": "#123456"}}),
            },
            "build.maze.door_color #123456 is not in the maze picture",
            id="door-colour-not-in-the-maze",
        ),
        pytest.param(
            lambda: {
                "maze.png": _maze(),
                "manifest.json": _build_options({"maze": {"pellet_color": "#123456"}}),
            },
            "build.maze.pellet_color #123456 is not in the maze picture",
            id="pellet-colour-not-in-the-maze",
        ),
        pytest.param(
            lambda: {"manifest.json": _build_options({"maze": {"door_color": "#123456"}})},
            "build.maze needs maze.png or build.maze.source to measure colours",
            id="colours-without-a-maze",
        ),
        pytest.param(
            lambda: {"maze.png": _maze(), "manifest.json": _build_options({"maze": {"top": 100}})},
            "build.maze.top: the maze picture must fit on the screen",
            id="maze-below-the-screen",
        ),
        pytest.param(
            lambda: {"maze.png": _maze((240, 100))},
            "build.maze.region: wider than the 224 px screen",
            id="maze-wider-than-the-screen",
        ),
        pytest.param(
            lambda: {"manifest.json": _manifest(lambda data: data["font"].update(charset=5))},
            "font.charset: expected a string",
            id="charset-number",
        ),
        pytest.param(
            lambda: {"manifest.json": _manifest(lambda data: data["colors"].update(text=5))},
            "colors.text: expected a #RRGGBB color",
            id="colour-number",
        ),
        pytest.param(
            lambda: {"manifest.json": _manifest(_ghost_as_text)},
            "attract.ghosts[0]: expected an object",
            id="attract-ghost-as-text",
        ),
        pytest.param(
            lambda: {"manifest.json": _manifest(_frame_of_one_number)},
            "build.sprites.blank_unused: bad manifest rects",
            id="frame-of-one-number",
        ),
        pytest.param(
            lambda: {
                "manifest.json": _build_options(
                    {"sounds": {"munch_a": {"file": "munch_a.*", "blip": -1}}}
                )
            },
            "build.sounds.munch_a.blip: expected a number from 0",
            id="negative-blip",
        ),
        pytest.param(
            lambda: {"manifest.json": _build_options({"sounds": {"munch_a": 5}})},
            "build.sounds.munch_a: expected a file pattern or {'file': ...}",
            id="sound-number",
        ),
        pytest.param(
            lambda: {"manifest.json": _build_options({"sounds": {"kazoo": "kazoo.*"}})},
            "build.sounds: unknown sound keys kazoo",
            id="unknown-sound-key",
        ),
        pytest.param(
            lambda: {"sounds/munch_a.ogg": b"x"},
            "sound pattern 'munch_a.*' matches munch_a.ogg, munch_a.wav",
            id="two-files-for-one-sound",
        ),
        pytest.param(
            lambda: {
                "manifest.json": _build_options(
                    {"sounds": {"munch_a": {"file": "munch_a.*", "blip": 3}}}
                )
            },
            "munch_a.wav: has 1 blips, needs blip 3",
            id="blip-past-the-last",
        ),
        pytest.param(
            lambda: {"sounds/death.wav": b"not a wav"},
            "death.wav: file does not start with RIFF id",
            id="wav-that-is-no-wav",
        ),
        pytest.param(
            lambda: {"sounds/death.wav": _wav([0] * 500)},
            "death.wav: silent",
            id="silent-sound",
        ),
        pytest.param(
            lambda: {"sounds/death.wav": None, "sounds/death.mp3": b"x"},
            "death.mp3: install ffmpeg to convert this file",
            id="mp3-without-ffmpeg",
        ),
    ],
)
def test_unusable_sources_are_a_clean_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    changes: Callable[[], _Changes],
    reason: str,
) -> None:
    themes = _themes_with_old(tmp_path)
    source = _zip(tmp_path / "bad.zip", _source(changes()))
    _assert_clean_failure(source, themes, capsys, reason)


def test_a_missing_source_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    themes = _themes_with_old(tmp_path)
    _assert_clean_failure(tmp_path / "nowhere.zip", themes, capsys, "nowhere.zip does not exist")


def test_a_file_over_the_size_cap_is_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(theme_builder, "MAX_MEMBER_BYTES", 10)
    themes = _themes_with_old(tmp_path)
    source = _zip(tmp_path / "big.zip", {"notes/long.txt": b"x" * 11})
    _assert_clean_failure(source, themes, capsys, "notes/long.txt is too large")


def _ffmpeg_reply(returncode: int, out: bytes, err: bytes) -> SimpleNamespace:
    """Return a stand-in for ``subprocess`` whose ``run`` answers like ffmpeg and records calls."""
    calls: list[tuple[list[str], object]] = []

    def run(command: list[str], **options: object) -> subprocess.CompletedProcess[bytes]:
        calls.append((command, options.get("input")))
        return subprocess.CompletedProcess(command, returncode, out, err)

    return SimpleNamespace(run=run, calls=calls)


def test_ffmpeg_failures_are_a_clean_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bitsweep.resources.theme_builder.shutil.which", lambda name: "ffmpeg")
    reply = _ffmpeg_reply(1, b"", b"Invalid data found when processing input\n")
    monkeypatch.setattr(theme_builder, "subprocess", reply)
    themes = _themes_with_old(tmp_path)
    source = _zip(tmp_path / "s.zip", _template_files())
    reason = "munch_a.wav: Invalid data found when processing input"
    _assert_clean_failure(source, themes, capsys, reason)


def test_ffmpeg_output_is_read_as_16_bit_samples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("bitsweep.resources.theme_builder.shutil.which", lambda name: "/opt/ffmpeg")
    # Decoded audio may stop in the middle of a sample; that last odd byte is dropped.
    decoded = array.array("h", _tone(100, 9000)).tobytes() + b"\x01"
    reply = _ffmpeg_reply(0, decoded, b"")
    monkeypatch.setattr(theme_builder, "subprocess", reply)
    files = _source({"sounds/death.wav": None, "sounds/death.ogg": b"ogg data"})
    report = create_theme(_zip(tmp_path / "o.zip", files), "o", tmp_path / "themes")
    assert len(_samples(report.folder / "death.wav")) == 100
    command, data = reply.calls[-1]
    assert data == b"ogg data"
    assert command[0] == "/opt/ffmpeg"
    assert command[-5:] == ["-ar", str(_RATE), "-f", "s16le", "-"]


def test_a_failed_swap_puts_the_previous_theme_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    themes = _themes_with_old(tmp_path)
    rename = Path.rename

    def rename_all_but_the_new_theme(self: Path, target: Path) -> Path:
        if self.name == "theme":  # the finished build, moving into place
            raise OSError("disk full")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", rename_all_but_the_new_theme)
    source = _zip(tmp_path / "s.zip", _template_files())
    with pytest.raises(OSError, match="disk full"):
        create_theme(source, "old", themes, force=True)
    assert _snapshot(themes) == ["old", "old/keep.txt"]
    # Without a previous theme nothing is left behind either.
    with pytest.raises(OSError, match="disk full"):
        create_theme(source, "fresh", themes)
    assert _snapshot(themes) == ["old", "old/keep.txt"]


# --- a sheet-and-maze source cut by the build options ---------------------------------------

_WALL = (10, 20, 250)
_DOOR = (250, 180, 250)
_PELLET = (250, 180, 170)
_BLOCKS = [(10 * (i + 1), 20, 200 - 10 * i) for i in range(3)]


def _combined_sprites() -> pygame.Surface:
    """A maze at the left (224 x 248) and a 16 px sprite grid from x = 240."""
    source = pygame.Surface((240 + 192, 248))
    source.fill((0, 0, 0))
    for x in range(10, 70):
        source.set_at((x, 30), _WALL)  # a long wall line
    source.set_at((150, 150), _WALL)  # a speck below min_component
    source.set_at((100, 85), _DOOR)
    for x, y in ((11, 11), (12, 11), (11, 12), (12, 12)):
        source.set_at((x, y), _PELLET)  # dot
    source.fill(_PELLET, (16, 16, 8, 8))  # energizer
    source.set_at((244, 4), (200, 0, 0))  # a sprite pixel in cell (0, 0)
    source.set_at((240 + 190, 100), (0, 200, 0))  # in no used cell: blanked
    return source


def _block_font() -> pygame.Surface:
    font = pygame.Surface((128, 72))
    font.fill((0, 0, 0))
    for block, color in enumerate(_BLOCKS):
        top = block * 24
        font.set_at((1, top + 1), color)  # 'A'
        font.set_at((9, top + 1), color)  # 'B'
        font.set_at((17, top + 1), color)  # 'C': not kept
    return font


def _build_manifest() -> dict[str, Any]:
    data = load_template()
    data["name"] = "Cut"
    data["colors"]["text"] = "@font.block.0"
    data["colors"]["text_red"] = "@font.block.2"
    data["attract"]["ghosts"][0]["color"] = "@font.block.1"
    data["build"] = {
        "sprites": {"region": [240, 0, 192, 160], "transparent": "#000000", "blank_unused": True},
        "maze": {
            "source": "sprites.png",
            "region": [0, 0, 224, 248],
            "wall_color": "#0A14FA",
            "min_component": 40,
            "door_color": "#FAB4FA",
            "pellet_color": "#FAB4AA",
        },
        "font": {"transparent": "#000000", "keep": "AB", "block_rows": 3},
        "sounds": {
            "munch_a": {"file": "*chomp*", "blip": 0},
            "munch_b": {"file": "*chomp*", "blip": 1},
        },
    }
    return data


def test_build_options_cut_walls_door_pellets_font_blocks_and_blips(
    tmp_path: Path, themes_root: UseRoot
) -> None:
    gap = [0] * 1000
    chomp = _tone(100, 5000) + gap + _tone(150, 8000)
    files = {
        "manifest.json": json.dumps(_build_manifest()).encode(),
        "sprites.png": _png(_combined_sprites()),
        "font.png": _png(_block_font()),
        "01 chomp.wav": _wav(gap + chomp + gap),
    }
    report = create_theme(_zip(tmp_path / "cut.zip", files), "cut", tmp_path / "themes")
    themes_root(tmp_path / "themes")
    theme = ThemeLoader.load("cut")
    manifest = theme.manifest

    # Walls only, placed below the three text rows; the speck is dropped.
    assert theme.maze_image is not None
    assert theme.maze_image.get_size() == (224, 288)
    assert tuple(theme.maze_image.get_at((10, 30 + 24))) == (*_WALL, 255)
    assert theme.maze_image.get_at((150, 150 + 24)).a == 0
    assert theme.maze_image.get_at((100, 85 + 24)).a == 0  # the door is not a wall
    # Door at screen y 109: tile row 13, whose default bar is at y 107.
    assert manifest.door_offset_y == 2
    # Pellets: a new 16 px row under the 160 px sheet; dot at x 0, energizer at x 16.
    assert theme.sprite_sheet.get_size() == (192, 176)
    assert manifest.pellet_sprites.dot is not None and manifest.pellet_sprites.energizer
    assert manifest.pellet_sprites.dot.rect == (0, 160, 8, 8)
    assert manifest.pellet_sprites.energizer.rect == (16, 160, 8, 8)
    assert tuple(theme.sprite_sheet.get_at((3, 163)))[:3] == _PELLET
    assert tuple(theme.sprite_sheet.get_at((16, 160)))[:3] == _PELLET
    # The sheet: black is clear, used cells keep their pixels, unused ones are blanked.
    assert tuple(theme.sprite_sheet.get_at((4, 4))) == (200, 0, 0, 255)
    assert theme.sprite_sheet.get_at((0, 0)).a == 0
    assert theme.sprite_sheet.get_at((190, 100)).a == 0
    # Font blocks measured in order; colour references resolved; unkept glyphs blank.
    hexes = [f"#{r:02X}{g:02X}{b:02X}" for r, g, b in _BLOCKS]
    assert dict(manifest.font.blocks) == dict(zip(hexes, (0, 3, 6), strict=True))
    assert manifest.colors["text"] == hexes[0] and manifest.colors["text_red"] == hexes[2]
    assert manifest.attract is not None and manifest.attract.ghosts[0].color == hexes[1]
    assert theme.font.get_at((17, 1)).a == 0
    assert tuple(theme.font.get_at((1, 1)))[:3] == _BLOCKS[0]
    # Blips: munch_a is the first audible part, munch_b the second.
    lengths = {}
    for key in ("munch_a", "munch_b"):
        with wave.open(str(report.folder / f"{key}.wav")) as sound:
            lengths[key] = sound.getnframes()
    assert lengths == {"munch_a": 100, "munch_b": 150}


def _font_entry() -> dict[str, Any]:
    font: dict[str, Any] = load_template()["font"]
    return font


def test_cut_font_keep_without_blocks_copies_only_the_kept_cells() -> None:
    image, entry = cut_font(_block_font(), _font_entry(), {"transparent": "#000000", "keep": "AB"})
    assert "blocks" not in entry and entry["file"] == "font.png"
    assert tuple(image.get_at((1, 1)))[:3] == _BLOCKS[0]  # 'A', first block
    assert image.get_at((17, 1)).a == 0  # 'C' is not kept
    assert image.get_at((1, 25)).a == 0  # without block_rows only the first block is read
    assert image.get_at((0, 0)).a == 0  # the transparent colour is cleared


def test_cut_font_blocks_with_the_same_colour_are_an_error() -> None:
    # Without a transparent colour the black background is the most common colour of each block.
    with pytest.raises(BuildError, match="font blocks 0 and 1 share #000000"):
        cut_font(_block_font(), _font_entry(), {"block_rows": 3})


def test_cut_font_block_without_glyph_pixels_is_an_error() -> None:
    with pytest.raises(BuildError, match="font block 0 holds no glyph pixels"):
        cut_font(
            _block_font(), _font_entry(), {"transparent": "#000000", "keep": "", "block_rows": 3}
        )


def test_colour_reference_without_font_blocks_is_an_error(tmp_path: Path) -> None:
    data = load_template()
    data["colors"]["text"] = "@font.block.0"
    files = {**_template_files(), "manifest.json": json.dumps(data).encode()}
    with pytest.raises(BuildError, match="colour blocks"):
        create_theme(_zip(tmp_path / "x.zip", files), "x", tmp_path / "themes")


def test_maze_png_is_placed_below_the_text_rows(tmp_path: Path, themes_root: UseRoot) -> None:
    maze = pygame.Surface((224, 248), pygame.SRCALPHA)
    maze.fill((1, 2, 3, 128), (0, 0, 4, 4))
    files = {**_template_files(), "maze.png": _png(maze)}
    create_theme(_zip(tmp_path / "m.zip", files), "m", tmp_path / "themes")
    themes_root(tmp_path / "themes")
    image = ThemeLoader.load("m").maze_image
    assert image is not None and image.get_size() == (224, 288)
    assert tuple(image.get_at((0, 24))) == (1, 2, 3, 128)  # copied exactly, alpha kept
    assert image.get_at((0, 0)).a == 0


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is not installed")
def test_ffmpeg_converts_other_rates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # use the real ffmpeg
    files = {**_template_files(), "sounds/death.wav": _wav(_tone(2205, 9000), rate=22_050)}
    report = create_theme(_zip(tmp_path / "f.zip", files), "f", tmp_path / "themes")
    with wave.open(str(report.folder / "death.wav")) as death:
        assert death.getframerate() == _RATE
        assert abs(death.getnframes() - 4410) < 50


def test_other_rates_without_ffmpeg_are_an_error(tmp_path: Path) -> None:
    files = {**_template_files(), "sounds/death.wav": _wav(_tone(100, 9000), rate=22_050)}
    with pytest.raises(BuildError, match="ffmpeg"):
        create_theme(_zip(tmp_path / "r.zip", files), "r", tmp_path / "themes")


def test_used_rects_and_blank_unused_keep_only_referenced_pixels() -> None:
    manifest: dict[str, Any] = {
        "sprite_sheet": {"frame_size": [16, 16]},
        "animations": {"a": {"frames": [[0, 0], [1, 0]]}, "b": {"frames": [[2, 1]]}},
        "points": {"200": [0, 40, 15, 7]},
        "pellet_sprites": {"dot": {"rect": [0, 48, 8, 8], "offset": [0, 0]}},
    }
    rects = used_rects(manifest)
    assert len(rects) == 5 and pygame.Rect(32, 16, 16, 16) in rects
    sheet = pygame.Surface((64, 64), pygame.SRCALPHA)
    sheet.fill((255, 0, 0, 255))
    blank_unused(sheet, rects)
    for y in range(64):
        for x in range(64):
            used = any(rect.collidepoint(x, y) for rect in rects)
            assert (sheet.get_at((x, y)).a == 255) == used


def test_main_builds_into_the_user_theme_folder_by_default(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], themes_root: UseRoot
) -> None:
    themes_root(None)  # where the game looks: the package's themes and the user's
    good = _zip(tmp_path / "good.zip", _template_files())
    assert main([str(good), "--name", "mine"]) == 0
    folder = settings.USER_THEMES_DIR / "mine"
    assert (folder / "manifest.json").is_file()
    out = capsys.readouterr().out
    assert f"created {folder}" in out
    assert "play it with: bitsweep --theme mine" in out
    assert "mine" in ThemeLoader.available()
    assert ThemeLoader.load("mine").manifest.name


def test_main_says_when_the_game_will_not_find_the_theme(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    good = _zip(tmp_path / "good.zip", _template_files())
    elsewhere = tmp_path / "elsewhere"
    assert main([str(good), "--name", "mine", "--dest", str(elsewhere)]) == 0
    assert (elsewhere / "mine" / "manifest.json").is_file()
    out = capsys.readouterr().out
    assert f"the game does not look in {elsewhere}; move it to {settings.USER_THEMES_DIR}" in out
    assert not settings.USER_THEMES_DIR.exists()


def test_help_names_the_command_the_guide_and_the_default_folder(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as done:
        main(["--help"])
    assert done.value.code == 0
    # argparse wraps long lines, also inside paths; compare without any white space.
    out = "".join(capsys.readouterr().out.split())
    assert out.startswith("usage:bitsweep-make-theme")
    assert settings.THEME_GUIDE_URL in out
    assert "".join(str(settings.USER_THEMES_DIR).split()) in out


def test_the_template_installed_with_the_package_comes_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    installed = tmp_path / "installed"
    installed.mkdir()
    monkeypatch.setattr(theme_builder, "files", lambda package: installed)
    # A source checkout has no copy in the package: the project's template folder is used.
    assert theme_builder.template_file() == SOURCE_TEMPLATE_DIR / TEMPLATE_NAME
    shutil.copy(SOURCE_TEMPLATE_DIR / TEMPLATE_NAME, installed)
    assert theme_builder.template_file() == installed / TEMPLATE_NAME
    expected = theme_builder.strip_comments(
        json.loads((installed / TEMPLATE_NAME).read_text(encoding="utf-8"))
    )
    assert load_template() == expected


def test_the_tools_module_runs_the_packaged_builder() -> None:
    from tools import make_theme  # noqa: PLC0415

    assert make_theme.main is main


# --- other source shapes and sound options ----------------------------------------------------


def test_a_folder_builds_like_a_zip_and_hidden_files_are_skipped(tmp_path: Path) -> None:
    # Packing tools add folder entries, Finder metadata and hidden files; none of them counts.
    files = {**_template_files(), "art/.DS_Store": b"junk", "__MACOSX/sprites.png": b"junk"}
    folder = tmp_path / "source"
    for name, data in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    zipped = tmp_path / "source.zip"
    with zipfile.ZipFile(zipped, "w") as archive:
        archive.mkdir("art")
        for name, data in files.items():
            archive.writestr(name, data)
    themes = tmp_path / "themes"
    built = [
        create_theme(source, name, themes).folder for source, name in ((folder, "a"), (zipped, "b"))
    ]
    names = sorted(path.name for path in built[0].iterdir())
    assert names == sorted(path.name for path in built[1].iterdir())
    for name in names:
        if name != "manifest.json":
            assert (built[0] / name).read_bytes() == (built[1] / name).read_bytes()
    # The manifests differ only in the theme's name.
    manifests = [
        json.loads((theme / "manifest.json").read_text(encoding="utf-8")) for theme in built
    ]
    assert [manifest.pop("name") for manifest in manifests] == ["a", "b"]
    assert manifests[0] == manifests[1]


def test_stereo_sound_is_mixed_down_to_mono(tmp_path: Path) -> None:
    stereo = io.BytesIO()
    with wave.open(stereo, "wb") as out:
        out.setparams((2, 2, _RATE, 0, "NONE", "not compressed"))
        out.writeframes(array.array("h", [1000, 3000] * 200).tobytes())
    manifest = _build_options({"sounds": {"death": {"file": "death.*", "normalize": False}}})
    files = _source({"sounds/death.wav": stereo.getvalue(), "manifest.json": manifest})
    report = create_theme(_zip(tmp_path / "s.zip", files), "s", tmp_path / "themes")
    # Each frame becomes the average of its two channels; without normalizing it stays as loud.
    assert _samples(report.folder / "death.wav") == [2000] * 200


def test_sounds_can_keep_the_silence_around_them(tmp_path: Path) -> None:
    quiet = [0] * 500
    build = {
        "sounds": {
            # Only silence, kept as it is: there is nothing to scale up.
            "death": {"file": "death.*", "trim": False},
            # One blip with silence after it: the blip alone is used.
            "munch_a": {"file": "munch_a.*", "blip": 0, "trim": False},
        }
    }
    changes: _Changes = {
        "sounds/death.wav": _wav([0] * 300),
        "sounds/munch_a.wav": _wav(quiet + _tone(300, 3000) + quiet),
        "manifest.json": _build_options(build),
    }
    report = create_theme(_zip(tmp_path / "q.zip", _source(changes)), "q", tmp_path / "themes")
    assert _samples(report.folder / "death.wav") == [0] * 300
    assert len(_samples(report.folder / "munch_a.wav")) == 300


def test_a_manifest_without_attract_mode_builds(tmp_path: Path, themes_root: UseRoot) -> None:
    files = _source({"manifest.json": _manifest(lambda data: data.pop("attract"))})
    create_theme(_zip(tmp_path / "n.zip", files), "n", tmp_path / "themes")
    themes_root(tmp_path / "themes")
    assert ThemeLoader.load("n").manifest.attract is None


# --- the command line ---------------------------------------------------------------------------


class _Terminal(io.StringIO):
    """Standard input that reads like a person typing at a terminal."""

    def isatty(self) -> bool:
        return True


def test_main_needs_a_zip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--name", "x", "--dest", str(tmp_path)])
    assert error.value.code == 2
    assert "give a zip file" in capsys.readouterr().err


def test_main_asks_for_a_name_only_at_a_terminal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    source = str(_zip(tmp_path / "t.zip", _template_files()))
    dest = tmp_path / "themes"
    monkeypatch.setattr("sys.stdin", io.StringIO("asked\n"))  # a pipe, not a person
    with pytest.raises(SystemExit) as error:
        main([source, "--dest", str(dest)])
    assert error.value.code == 2
    assert "--name is required when not run interactively" in capsys.readouterr().err
    monkeypatch.setattr("sys.stdin", _Terminal("bad name\nasked\n"))
    assert main([source, "--dest", str(dest)]) == 0
    assert "use letters, digits" in capsys.readouterr().err
    assert (dest / "asked" / "manifest.json").is_file()


def test_a_build_with_every_sound_mentions_no_silence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sounds = {f"sounds/{key}.wav": _wav(_tone(100, 9000)) for key in SOUND_KEYS}
    source = _zip(tmp_path / "full.zip", {**_template_files(), **sounds})
    assert main([str(source), "--name", "full", "--dest", str(tmp_path / "themes")]) == 0
    out = capsys.readouterr().out
    assert "created" in out
    assert "silent" not in out
