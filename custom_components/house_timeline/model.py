"""Model zdarzenia na osi (PLAN.md, pkt 2.3), wspólny dla historii i prognozy."""

from datetime import datetime
from typing import Literal, NotRequired, TypedDict


class Cause(TypedDict):
    """Dlaczego zdarzenie nastąpiło albo nastąpi."""

    kind: Literal["user", "automation", "state", "time", "sun", "unknown"]
    entity_id: str | None
    event_id: str | None
    description: str | None


class Effect(TypedDict):
    """Zmiana stanu wywołana przez zdarzenie.

    `probable` w historii: przypisana po celu i czasie akcji, bez dowodu
    w recorderze. W prognozie: zależy od przebiegu akcji (if, choose, warunek).
    W prognozie `state` i `at` bywają nieznane.
    """

    entity_id: str
    state: str | None
    at: datetime | None
    link: Literal["certain", "probable"]


class Repeat(TypedDict):
    """Seria zwinięta do jednego zdarzenia.

    `at_least`: HA trzyma tylko kilka ostatnich traces, więc przy gęstych
    pominięciach `count` jest dolnym ograniczeniem.
    """

    count: int | None
    every_s: int | None
    at_least: NotRequired[bool]


class Uncertain(TypedDict):
    """Warunek, którego nie da się ocenić dla przyszłej chwili."""

    kind: str
    entities: list[str]


class Reason(TypedDict):
    """Dlaczego zdarzenie jest warunkowe albo zostało pominięte.

    Warunkowe: `conditions` to warunki, których nie da się ocenić. Pominięte:
    `skip` mówi dlaczego, a `conditions` to warunki, które nie były spełnione.
    """

    conditions: list[Uncertain]
    skip: NotRequired[Literal["conditions", "running"]]


class TimelineEvent(TypedDict):
    """Zdarzenie na osi."""

    id: str
    start: datetime
    end: datetime | None
    source: str | None
    name: str | None
    status: Literal["executed", "skipped", "missed", "planned", "conditional"]
    cause: Cause
    effects: list[Effect]
    repeat: Repeat | None
    reason: Reason | None


class PlanSummary(TypedDict):
    """Plan dnia z migawki porównany z tym, co się wydarzyło.

    Liczby dotyczą uruchomień zaplanowanych do tej chwili. `since` to początek
    migawki: północ albo chwila startu HA.
    """

    since: datetime
    planned: int
    executed: int
    skipped: int
    missed: int
