"""Prognoza jako encja kalendarza, do użycia w natywnej karcie kalendarza."""

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.util import dt as dt_util

from .forecast import forecast_day, horizon
from .sources import async_read

# Tytuł wpisu to dane, nie tekst interfejsu, więc nie przechodzi przez pliki
# tłumaczeń. Natywna karta nie zna naszych statusów: niepewność niesie tytuł.
_CONDITIONAL = {"pl": "Warunkowo: "}
_CONDITIONAL_DEFAULT = "Conditional: "
# Uruchomienie nie trwa, a kalendarz wymaga końca po początku.
_LENGTH = timedelta(minutes=1)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Dodaj kalendarz prognozy."""
    async_add_entities([ForecastCalendar(entry.entry_id)], update_before_add=True)


class ForecastCalendar(CalendarEntity):
    """Zaplanowane uruchomienia automatyzacji, bez serii gęstszych niż co godzinę."""

    _attr_name = "House Timeline"
    _attr_icon = "mdi:chart-timeline"

    def __init__(self, unique_id: str) -> None:
        """Utwórz kalendarz."""
        self._attr_unique_id = unique_id
        self._next: CalendarEvent | None = None

    @property
    def event(self) -> CalendarEvent | None:
        """Zwróć najbliższe zdarzenie."""
        return self._next

    async def async_update(self) -> None:
        """Znajdź najbliższe zdarzenie."""
        now = dt_util.utcnow()
        found = await self._events(now, horizon(now), first=True)
        self._next = found[0] if found else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Zwróć prognozę z przedziału, nie dalej niż horyzont."""
        now = dt_util.utcnow()
        return await self._events(max(start_date, now), min(end_date, horizon(now)))

    async def _events(
        self, start: datetime, end: datetime, first: bool = False
    ) -> list[CalendarEvent]:
        # Kalendarz pokazuje same uruchomienia, więc cele akcji nie są potrzebne.
        plans = await async_read(self.hass, ())
        observer = get_astral_observer(self.hass)
        prefix = _CONDITIONAL.get(self.hass.config.language, _CONDITIONAL_DEFAULT)
        found: list[CalendarEvent] = []
        while start < end and not (first and found):
            tomorrow = dt_util.as_local(start).date() + timedelta(days=1)
            day_end = min(dt_util.start_of_local_day(tomorrow), end)
            for event in forecast_day(plans, start, day_end, observer):
                if event["repeat"]:
                    continue
                at = dt_util.as_local(event["start"])
                conditional = event["status"] == "conditional"
                found.append(
                    CalendarEvent(
                        start=at,
                        end=at + _LENGTH,
                        summary=(prefix if conditional else "") + event["name"],
                        uid=event["id"],
                    )
                )
            start = day_end
        return found
