from __future__ import annotations

from collections.abc import Callable
from typing import Never, cast


class EventBus:
    """Dispatch events synchronously to subscribers in registration order."""

    def __init__(self) -> None:
        self._handlers: dict[type[object], list[Callable[[Never], None]]] = {}

    def subscribe[EventT](
        self, event_type: type[EventT], handler: Callable[[EventT], None]
    ) -> None:
        """Register a handler for events of the given concrete type."""
        self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event: object) -> None:
        """Deliver an event to the subscribers registered when dispatch begins."""
        handlers = self._handlers.get(type(event))
        if handlers is None:
            return

        # Each registration pairs the handler's argument type with this exact event type.
        for handler in tuple(handlers):
            cast(Callable[[object], None], handler)(event)
