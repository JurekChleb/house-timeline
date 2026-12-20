"""Wspólne pomocniki testów."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.setup import async_setup_component

type Connect = Callable[[str], Awaitable[Callable[..., Awaitable[dict[str, Any]]]]]


def turn_on(entity_id: str) -> dict[str, Any]:
    return {"action": "input_boolean.turn_on", "target": {"entity_id": entity_id}}


def on_event(event_type: str) -> list[dict[str, Any]]:
    return [{"trigger": "event", "event_type": event_type}]


async def spin() -> None:
    """Przepuść pętlę zdarzeń.

    async_block_till_done czekałoby na automatyzację stojącą na delay lub wait.
    """
    for _ in range(50):
        await asyncio.sleep(0)


async def setup_home(
    hass: HomeAssistant, automations: list[dict[str, Any]]
) -> list[Event]:
    """Uruchom automatyzacje i zwróć listę, do której trafiają zdarzenia."""
    for domain, config in (
        ("homeassistant", {}),
        ("input_boolean", {"a": None, "b": None, "c": None}),
        ("timer", {"t": {"duration": "00:00:05"}}),
        ("automation", automations),
    ):
        assert await async_setup_component(hass, domain, {domain: config})
    await hass.async_block_till_done()

    events: list[Event] = []

    @callback
    def record(event: Event) -> None:
        events.append(event)

    for event_type in ("automation_triggered", "state_changed", "timer.finished"):
        hass.bus.async_listen(event_type, record)
    return events


def of_entity(events: list[Event], event_type: str, entity_id: str) -> list[Event]:
    return [
        event
        for event in events
        if event.event_type == event_type and event.data["entity_id"] == entity_id
    ]
