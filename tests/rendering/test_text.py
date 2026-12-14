import pygame
import pytest

from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.rendering.text import BitmapFont
from bitsweep.resources.manifest import FontManifest
from bitsweep.resources.theme import ThemeLoader


@pytest.mark.parametrize(("text", "width"), [("", 0), ("A", 8), ("A B?", 32)])
def test_font_width_counts_tiles(text: str, width: int) -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    font = BitmapFont(theme.font, theme.manifest.font)

    assert font.width(text) == width


def test_font_draws_row_major_glyphs_on_the_tile_grid_with_tint() -> None:
    image = pygame.Surface((16, 16), pygame.SRCALPHA)
    image.set_at((1, 2), "blue")
    image.set_at((10, 3), "white")
    image.set_at((3, 12), "blue")
    font = BitmapFont(image, FontManifest("font.png", (8, 8), "ABC "))
    target = pygame.Surface((52, 32))
    target.fill("black")

    font.draw(target, "A ?BC", 1, 2, "red")
    font.draw(target, "A", 1, 3, "green")

    assert target.get_at((9, 18)) == pygame.Color("red")
    assert target.get_at((17, 18)) == pygame.Color("black")
    assert target.get_at((25, 18)) == pygame.Color("black")
    assert target.get_at((34, 19)) == pygame.Color("red")
    assert target.get_at((43, 20)) == pygame.Color("red")
    assert target.get_at((8, 16)) == pygame.Color("black")
    assert target.get_at((9, 26)) == pygame.Color("green")
    assert image.get_at((1, 2)) == pygame.Color("blue")


def test_font_preserves_partial_glyph_alpha() -> None:
    image = pygame.Surface((8, 8), pygame.SRCALPHA)
    image.set_at((0, 0), (0, 0, 255, 128))
    font = BitmapFont(image, FontManifest("font.png", (8, 8), "A"))
    target = pygame.Surface((8, 8), pygame.SRCALPHA)

    font.draw(target, "A", 0, 0, "red")

    assert target.get_at((0, 0)) == pygame.Color(255, 0, 0, 128)
    assert target.get_at((1, 0)).a == 0


def test_font_blocks_draw_pre_coloured_copies_and_tint_the_first(
    caplog: pytest.LogCaptureFixture,
) -> None:
    image = pygame.Surface((8, 16), pygame.SRCALPHA)
    image.set_at((0, 0), (255, 255, 255, 255))
    image.set_at((0, 8), (0, 255, 0, 255))
    manifest = FontManifest("font.png", (8, 8), "A", {"#00FF00": 1})
    font = BitmapFont(image, manifest)
    target = pygame.Surface((24, 8))
    target.fill("black")

    font.draw(target, "A", 0, 0, "#00ff00")
    font.draw(target, "A", 1, 0, "red")
    with caplog.at_level("WARNING"):
        font.draw(target, "??", 2, 0, "red")

    assert target.get_at((0, 0)) == pygame.Color("green")
    assert target.get_at((8, 0)) == pygame.Color("red")
    assert [record.message for record in caplog.records].count(
        "theme font has no glyph for '?'; drawing a blank"
    ) == 1
