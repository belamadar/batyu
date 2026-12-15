"""Plain data classes shared by rules, storage and the UI."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

CUSTOM_TOPIC_PREFIX = "custom:"


def custom_topic(name: str) -> str:
    """Source id for a topic the user typed."""
    return CUSTOM_TOPIC_PREFIX + name.strip()


class State(StrEnum):
    SUGGESTED = "suggested"
    TO_PACK = "to_pack"
    PACKED = "packed"


# Display order inside a group: packed, then to pack, then suggested.
STATE_ORDER = {State.PACKED: 0, State.TO_PACK: 1, State.SUGGESTED: 2}

DEFAULT_LUGGAGE = "main"


class ChoiceKind(StrEnum):
    TRANSPORT = "transport"
    WEATHER = "weather"
    ACTIVITY = "activity"
    CLOTHING_SET = "clothing_set"
    CUSTOM_TOPIC = "custom_topic"


@dataclass(frozen=True)
class TripChoices:
    transport: tuple[str, ...] = ()
    weather: tuple[str, ...] = ()
    activities: tuple[str, ...] = ("essentials",)
    clothing_sets: tuple[str, ...] = ()
    custom_topics: tuple[str, ...] = ()  # as typed, without the prefix

    @property
    def sources(self) -> tuple[str, ...]:
        """Every selected source id, custom topics prefixed."""
        return (
            self.activities
            + self.transport
            + tuple(custom_topic(t) for t in self.custom_topics)
        )

    def rows(self) -> list[tuple[str, str]]:
        return (
            [(ChoiceKind.TRANSPORT, v) for v in self.transport]
            + [(ChoiceKind.WEATHER, v) for v in self.weather]
            + [(ChoiceKind.ACTIVITY, v) for v in self.activities]
            + [(ChoiceKind.CLOTHING_SET, v) for v in self.clothing_sets]
            + [(ChoiceKind.CUSTOM_TOPIC, v) for v in self.custom_topics]
        )

    @classmethod
    def from_rows(cls, rows) -> TripChoices:
        by_kind: dict[str, list[str]] = {k: [] for k in ChoiceKind}
        for kind, value in rows:
            by_kind[kind].append(value)
        return cls(
            transport=tuple(by_kind[ChoiceKind.TRANSPORT]),
            weather=tuple(by_kind[ChoiceKind.WEATHER]),
            activities=tuple(by_kind[ChoiceKind.ACTIVITY]),
            clothing_sets=tuple(by_kind[ChoiceKind.CLOTHING_SET]),
            custom_topics=tuple(by_kind[ChoiceKind.CUSTOM_TOPIC]),
        )


def trip_days(start: date, end: date) -> int:
    """Number of days, counting both the first and the last day."""
    if end < start:
        raise ValueError("end date is before start date")
    return (end - start).days + 1


@dataclass(frozen=True)
class Trip:
    id: int
    name: str
    start_date: date
    end_date: date
    laundry_days: int | None
    created_at: str

    @property
    def days(self) -> int:
        return trip_days(self.start_date, self.end_date)

    @property
    def nights(self) -> int:
        return self.days - 1


@dataclass(frozen=True)
class TripSummary:
    trip: Trip
    packed: int
    added: int  # to_pack + packed; suggested items do not count

    @property
    def percent(self) -> int:
        return round(100 * self.packed / self.added) if self.added else 0


@dataclass(frozen=True)
class NewItem:
    """An item about to be added to a trip (from the rules or typed by the user)."""

    tab: str
    source: str
    state: State
    position: int
    catalogue_id: str | None = None
    name: str | None = None
    quantity: int | None = None
    luggage: str = DEFAULT_LUGGAGE
    emoji: str | None = None
    notes: str = ""

    def __post_init__(self):
        if self.catalogue_id is None and not self.name:
            raise ValueError("an item needs a catalogue id or a name")


@dataclass(frozen=True)
class TripItem:
    id: int
    trip_id: int
    catalogue_id: str | None
    name: str | None  # set for custom or renamed items, stored as typed
    tab: str
    source: str
    quantity: int | None
    state: State
    position: int
    luggage: str
    emoji: str | None
    notes: str
    shopping: bool
    bought: bool


@dataclass(frozen=True)
class CustomItem:
    id: int
    name: str
    tab: str
    source: str
    luggage: str = DEFAULT_LUGGAGE
    quantity: int | None = None
    emoji: str | None = None


__all__ = [
    "CUSTOM_TOPIC_PREFIX",
    "ChoiceKind",
    "CustomItem",
    "DEFAULT_LUGGAGE",
    "NewItem",
    "STATE_ORDER",
    "State",
    "Trip",
    "TripChoices",
    "TripItem",
    "TripSummary",
    "custom_topic",
    "trip_days",
]
