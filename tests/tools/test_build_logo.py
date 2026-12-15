from pathlib import Path

import pygame

from tools.build_logo import (
    CARD_FILE,
    CARD_SIZE,
    DEFAULT_OUT,
    LOGO_FILE,
    LOGO_SIZE,
    SCALE,
    WORD,
    build_logo,
    main,
    word_width,
)


def test_the_pictures_have_the_documented_sizes(tmp_path: Path) -> None:
    logo, card = build_logo(tmp_path)
    assert pygame.image.load(str(logo)).get_size() == (LOGO_SIZE[0] * SCALE, LOGO_SIZE[1] * SCALE)
    assert pygame.image.load(str(card)).get_size() == (1280, 640)
    assert (CARD_SIZE[0] * SCALE, CARD_SIZE[1] * SCALE) == (1280, 640)


def test_two_builds_write_byte_identical_files(tmp_path: Path) -> None:
    first = build_logo(tmp_path / "a")
    second = build_logo(tmp_path / "b")
    for one, two in zip(first, second, strict=True):
        assert one.read_bytes() == two.read_bytes()


def test_the_committed_pictures_match_the_tool(tmp_path: Path) -> None:
    for path in build_logo(tmp_path):
        assert path.read_bytes() == (DEFAULT_OUT / path.name).read_bytes(), path.name


def test_the_word_mark_fits_inside_both_pictures() -> None:
    assert word_width(WORD, 3) < LOGO_SIZE[0] - 16
    assert word_width(WORD, 4) < CARD_SIZE[0] - 32


def test_main_writes_both_files(tmp_path: Path) -> None:
    assert main(["--out", str(tmp_path)]) == 0
    assert (tmp_path / LOGO_FILE).is_file()
    assert (tmp_path / CARD_FILE).is_file()
