from bitsweep.domain.enums import BonusKind, GhostId, GhostMode, PelletKind


def test_domain_enum_members() -> None:
    assert list(GhostId) == [GhostId.CHASER, GhostId.AMBUSHER, GhostId.FLANKER, GhostId.SHY]
    assert list(GhostMode) == [GhostMode.SCATTER, GhostMode.CHASE]
    assert list(PelletKind) == [PelletKind.DOT, PelletKind.ENERGIZER]


# Bonus items in the order the level table introduces them.
def test_bonus_kinds_follow_tier_order() -> None:
    assert [(kind.name, kind.value) for kind in BonusKind] == [
        ("CHERRY", 1),
        ("STRAWBERRY", 2),
        ("PEACH", 3),
        ("APPLE", 4),
        ("GRAPES", 5),
        ("STARSHIP", 6),
        ("BELL", 7),
        ("KEY", 8),
    ]
