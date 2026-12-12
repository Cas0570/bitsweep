"""Replay a recording in tests the way ``ReplayScene`` does: ``new_game``, then ``step``."""

from collections.abc import Iterable

from pacman.core.intent import Intent
from pacman.domain.game_flow import GameFlow
from pacman.domain.maze import Maze
from pacman.domain.replay import InputReplayer, Recording
from pacman.domain.scoring import ScoreKeeper


def feed_intents(flow: GameFlow, intents: Iterable[Intent]) -> None:
    """Run one recorded tick per intent on ``flow``, in order."""
    for intent in intents:
        InputReplayer.step(flow, intent)


def replay_recording(
    recording: Recording, maze: Maze, scores: ScoreKeeper | None = None
) -> GameFlow:
    """Return a new game on ``maze`` after every tick of ``recording`` has run."""
    flow = InputReplayer(recording).new_game(maze, scores)
    feed_intents(flow, recording.intents)
    return flow
