import pygame
import pytest

from bitsweep.config.constants import SPRITE_ANCHOR_X, SPRITE_ANCHOR_Y, SPRITE_SIZE
from bitsweep.rendering.sprite_sheet import SpriteSheet, blit_anchored


def test_frame_reuses_subsurface_at_the_requested_coordinates() -> None:
    image = pygame.Surface((48, 32), pygame.SRCALPHA)
    sheet = SpriteSheet(image, (16, 16))

    frame = sheet.frame(2, 1)
    assert frame is sheet.frame(2, 1)
    assert frame is not sheet.frame(1, 1)
    assert frame.get_parent() is image
    assert frame.get_offset() == (32, 16)
    assert frame.get_size() == (16, 16)

    image.set_at((32, 16), "red")
    assert frame.get_at((0, 0)) == pygame.Color("red")


@pytest.mark.parametrize("col,row", [(-1, 0), (0, -1), (2, 0), (0, 1)])
def test_frame_rejects_coordinates_without_a_complete_cell(col: int, row: int) -> None:
    sheet = SpriteSheet(pygame.Surface((33, 17)), (16, 16))

    with pytest.raises(ValueError):
        sheet.frame(col, row)


def test_blit_anchored_puts_the_frame_anchor_on_the_centre_point() -> None:
    surface = pygame.Surface((64, 64), pygame.SRCALPHA)
    frame = pygame.Surface((SPRITE_SIZE, SPRITE_SIZE))
    frame.fill("red")

    blit_anchored(surface, frame, 30, 40)

    left, top = 30 - SPRITE_ANCHOR_X, 40 - SPRITE_ANCHOR_Y
    assert surface.get_bounding_rect() == pygame.Rect(left, top, SPRITE_SIZE, SPRITE_SIZE)
