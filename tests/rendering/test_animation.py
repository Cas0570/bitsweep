import pygame
import pytest

from bitsweep.config.settings import DEFAULT_THEME_NAME
from bitsweep.rendering.animation import Animation
from bitsweep.rendering.sprite_sheet import SpriteSheet
from bitsweep.resources.manifest import AnimationManifest
from bitsweep.resources.theme import ThemeLoader


@pytest.mark.parametrize("loop", [False, True])
def test_animation_steps_wraps_or_finishes_and_resets(loop: bool) -> None:
    sheet = SpriteSheet(pygame.Surface((32, 16)), (16, 16))
    first = sheet.frame(1, 0)
    last = sheet.frame(0, 0)
    animation = Animation(sheet, AnimationManifest(((1, 0), (0, 0)), 2, loop))

    for expected in [first, first, last, last]:
        assert (animation.current_frame, animation.is_finished) == (expected, False)
        animation.tick()

    finished_state = (first, False) if loop else (last, True)
    assert (animation.current_frame, animation.is_finished) == finished_state
    animation.tick()
    assert (animation.current_frame, animation.is_finished) == finished_state

    animation.reset()
    assert (animation.current_frame, animation.is_finished) == (first, False)
    animation.tick()
    assert (animation.current_frame, animation.is_finished) == (first, False)
    animation.tick()
    assert (animation.current_frame, animation.is_finished) == (last, False)


def test_animation_uses_packaged_manifest_frame_coordinates() -> None:
    theme = ThemeLoader.load(DEFAULT_THEME_NAME)
    sheet = SpriteSheet(theme.sprite_sheet, theme.manifest.sprite_sheet.frame_size)
    clip = theme.manifest.animations["player.death"]
    animation = Animation(sheet, clip)

    for coords in clip.frames:
        assert (animation.current_frame, animation.is_finished) == (sheet.frame(*coords), False)
        for _ in range(clip.ticks_per_frame):
            animation.tick()

    assert (animation.current_frame, animation.is_finished) == (sheet.frame(*clip.frames[-1]), True)
