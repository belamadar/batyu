"""Creating a trip: apply the suggestion rules and save the result."""

from __future__ import annotations

from datetime import date

from core.catalogue import Catalogue
from core.models import NewItem, State, Trip, TripChoices, trip_days
from core.rules import TripFacts, suggest
from core.storage import Storage


def create_trip(
    storage: Storage,
    catalogue: Catalogue,
    name: str,
    start_date: date,
    end_date: date,
    choices: TripChoices,
    laundry_days: int | None = None,
) -> Trip:
    """Save a new trip with its suggested items. Items packed the last time they
    were on a trip start as `to_pack`."""
    facts = TripFacts(trip_days(start_date, end_date), laundry_days or None, choices)
    items = suggest(
        catalogue,
        facts,
        custom_items=storage.custom_items(),
        packed_last_time=storage.packed_last_time(),
    )
    return storage.create_trip(name, start_date, end_date, laundry_days, choices, items)


def add_custom_item(
    storage: Storage,
    trip_id: int,
    name: str,
    tab: str,
    source: str = "essentials",
    luggage: str = "main",
    quantity: int | None = 1,
    emoji: str | None = None,
    remember: bool = True,
):
    """Add an item the user typed to a trip (as `to_pack`). With `remember`, it is
    also saved as a custom item and suggested on later trips with the same topic."""
    name = name.strip()
    if not name:
        raise ValueError("name is required")
    if remember:
        storage.add_custom_item(name, tab, source, luggage, quantity, emoji)
    return storage.add_item(
        trip_id,
        NewItem(
            tab=tab,
            source=source,
            state=State.TO_PACK,
            position=storage.next_custom_position(trip_id),
            name=name,
            quantity=quantity,
            luggage=luggage,
            emoji=emoji,
        ),
    )
