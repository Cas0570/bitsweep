from dataclasses import dataclass

from pacman.core.events import EventBus


@dataclass(frozen=True)
class Notice:
    value: int


@dataclass(frozen=True)
class SpecialNotice(Notice):
    pass


def test_publish_delivers_the_event_in_subscription_order() -> None:
    bus = EventBus()
    calls: list[tuple[str, Notice]] = []

    def first(event: Notice) -> None:
        calls.append(("first", event))

    def second(event: Notice) -> None:
        calls.append(("second", event))

    bus.subscribe(Notice, first)
    bus.subscribe(Notice, second)
    event = Notice(1)
    bus.publish(event)

    assert calls == [("first", event), ("second", event)]
    assert all(received is event for _, received in calls)


def test_publish_only_delivers_to_the_concrete_event_type() -> None:
    bus = EventBus()
    notices: list[Notice] = []
    special_notices: list[SpecialNotice] = []
    bus.subscribe(Notice, notices.append)
    bus.subscribe(SpecialNotice, special_notices.append)

    event = SpecialNotice(1)
    bus.publish(event)

    assert notices == []
    assert special_notices == [event]


def test_unsubscribe_handles_bound_methods_and_missing_subscriptions() -> None:
    bus = EventBus()
    removed: list[Notice] = []
    retained: list[Notice] = []
    bus.unsubscribe(Notice, removed.append)
    bus.subscribe(Notice, removed.append)
    bus.subscribe(Notice, retained.append)
    bus.unsubscribe(Notice, removed.append)
    bus.unsubscribe(Notice, removed.append)

    event = Notice(1)
    bus.publish(event)
    bus.unsubscribe(Notice, retained.append)
    bus.publish(Notice(2))

    assert removed == []
    assert retained == [event]


def test_subscription_changes_take_effect_on_the_next_publish() -> None:
    bus = EventBus()
    removed: list[Notice] = []
    added: list[Notice] = []

    def change_subscriptions(_event: Notice) -> None:
        bus.unsubscribe(Notice, removed.append)
        bus.subscribe(Notice, added.append)
        bus.unsubscribe(Notice, change_subscriptions)

    bus.subscribe(Notice, change_subscriptions)
    bus.subscribe(Notice, removed.append)
    first, second = Notice(1), Notice(2)
    bus.publish(first)
    bus.publish(second)

    assert removed == [first]
    assert added == [second]
