"""Prognoza kontra prawdziwy HA: tydzień z przesuwanym zegarem.

Główny dowód pierwszego kryterium odbioru. Nie opiera się na naszym rozumieniu
reguł: te same automatyzacje uruchamia HA, a my porównujemy listę uruchomień.
"""

from datetime import datetime, timedelta
from itertools import pairwise
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.house_timeline.const import DEFAULT_DOMAINS
from custom_components.house_timeline.forecast import forecast_day
from custom_components.house_timeline.sources import async_read

WARSAW = ZoneInfo("Europe/Warsaw")
SUNSET = {"trigger": "sun", "event": "sunset"}


def automation(
    name: str, *triggers: dict[str, Any], conditions: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {
        "id": name,
        "alias": name,
        "triggers": list(triggers),
        "conditions": conditions or [],
        "actions": [],
    }


AUTOMATIONS = [
    automation("night", {"trigger": "time", "at": "02:30:00"}),
    automation(
        "some_days",
        {"trigger": "time", "at": ["07:00", "21:15:30"], "weekday": ["mon", "sun"]},
    ),
    automation("pattern", {"trigger": "time_pattern", "hours": "/6", "minutes": 20}),
    automation("helper", {"trigger": "time", "at": "input_datetime.wake"}),
    automation(
        "helper_offset",
        {
            "trigger": "time",
            "at": {"entity_id": "input_datetime.wake", "offset": "-07:00:00"},
        },
    ),
    automation("before_sunset", {**SUNSET, "offset": "-00:30:00"}),
    automation(
        "after_sunrise",
        {
            "trigger": "sun.sunrise",
            "options": {"offset": "00:10", "offset_type": "after"},
        },
    ),
    automation("noon", {"trigger": "sun.solar_noon"}),
    automation("dusk", {"trigger": "sun.dusk", "options": {"type": "nautical"}}),
    automation("dark", {"trigger": "sun.dusk", "options": {"type": "astronomical"}}),
    automation("golden", {"trigger": "sun.golden_hour_started"}),
    automation(
        "blue_evening",
        {"trigger": "sun.blue_hour_ended", "options": {"period": "evening"}},
    ),
    automation(
        "window",
        {"trigger": "time_pattern", "hours": "/3"},
        conditions=[
            {
                "condition": "time",
                "after": "05:00",
                "before": "16:00",
                "weekday": ["mon", "tue", "sat", "sun"],
            }
        ],
    ),
    automation(
        "over_midnight",
        {"trigger": "time_pattern", "hours": "/2"},
        conditions=[{"condition": "time", "after": "22:00", "before": "04:00"}],
    ),
    automation(
        "when_dark",
        {"trigger": "time", "at": ["04:00", "12:00", "22:00"]},
        conditions=[{"condition": "sun", "after": "sunset", "before": "sunrise"}],
    ),
    # Akcja rusza ułamek sekundy po zachodzie, więc "przed zachodem" odpada.
    automation("never", SUNSET, conditions=[{"condition": "sun", "before": "sunset"}]),
    automation("always", SUNSET, conditions=[{"condition": "sun", "after": "sunset"}]),
    automation(
        "daylight",
        {"trigger": "time", "at": ["06:00", "18:00"]},
        conditions=[{"condition": "sun.is_up"}],
    ),
    automation(
        "deep_night",
        {"trigger": "time", "at": ["01:00", "20:00"]},
        conditions=[
            {
                "condition": "or",
                "conditions": [
                    {"condition": "sun.is_night"},
                    {"condition": "not", "conditions": [{"condition": "sun.is_set"}]},
                ],
            }
        ],
    ),
]


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Zegar skacze o tydzień, a odpytywanie platformy `sun` zostaje w kolejce."""
    return True


@pytest.mark.parametrize(
    "first_day",
    [
        datetime(2027, 3, 25, tzinfo=WARSAW),  # zmiana czasu 28.03
        datetime(2027, 6, 18, tzinfo=WARSAW),  # bez nocy astronomicznej
        datetime(2027, 10, 27, tzinfo=WARSAW),  # zmiana czasu 31.10
    ],
)
async def test_week_of_runs_matches_the_forecast(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, first_day: datetime
) -> None:
    freezer.move_to(first_day)
    await hass.config.async_set_time_zone("Europe/Warsaw")
    hass.config.latitude, hass.config.longitude = 52.2297, 21.0122
    for domain, config in (
        ("homeassistant", {}),
        ("sun", {}),
        ("input_datetime", {"wake": {"has_time": True, "initial": "06:45:00"}}),
        ("automation", AUTOMATIONS),
    ):
        assert await async_setup_component(hass, domain, {domain: config})
    await hass.async_block_till_done()

    plans = await async_read(hass, DEFAULT_DOMAINS)
    assert len(plans) == len(AUTOMATIONS)
    observer = get_astral_observer(hass)
    days = [
        dt_util.start_of_local_day(first_day.date() + timedelta(days=offset))
        for offset in range(8)
    ]
    expected = sorted(
        (event["start"], event["source"])
        for start, end in pairwise(days)
        for event in forecast_day(plans, start, end, observer)
    )
    assert len(expected) > 100

    runs: list[tuple[datetime, str]] = []

    @callback
    def record(event: Event) -> None:
        runs.append((dt_util.utcnow(), event.data["entity_id"]))

    hass.bus.async_listen("automation_triggered", record)

    # Zaglądamy sekundę po każdej prognozie, bo HA odpala wyzwalacz czasu do pół
    # sekundy po pełnej sekundzie. Krok co godzinę wyłapuje uruchomienia, których
    # prognoza nie przewidziała: wypadają wtedy poza prognozowaną chwilą.
    late = timedelta(seconds=1)
    hours = int((days[-1] - days[0]) / timedelta(hours=1))
    points = {days[0] + timedelta(hours=hour) for hour in range(hours)}
    points |= {at + late for at, _ in expected}
    for point in sorted(points):
        freezer.move_to(point)
        async_fire_time_changed(hass, point)
        await hass.async_block_till_done()

    # Test pomocniczy HA odpala też wyzwalacz ustawiony dokładnie na krok.
    wanted = set(expected)
    actual = [
        (at if (at, source) in wanted else at - late, source) for at, source in runs
    ]
    assert sorted(actual) == expected
