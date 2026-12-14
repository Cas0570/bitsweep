from dataclasses import dataclass

from bitsweep.core.events import EventBus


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


def test_subscriptions_added_during_publish_take_effect_on_the_next_publish() -> None:
    bus = EventBus()
    added: list[Notice] = []
    subscribed = False

    def subscribe_once(_event: Notice) -> None:
        nonlocal subscribed
        if not subscribed:
            bus.subscribe(Notice, added.append)
            subscribed = True

    bus.subscribe(Notice, subscribe_once)
    first, second = Notice(1), Notice(2)
    bus.publish(first)
    bus.publish(second)

    assert added == [second]
