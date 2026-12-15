"""Creating a trip: apply the suggestion rules and save the result."""

from __future__ import annotations

from datetime import date

from collections.abc import Iterable
from dataclasses import dataclass, field

from core.catalogue import Catalogue
from core.models import NewItem, State, Trip, TripChoices, TripItem, trip_days
from core.rules import TripFacts, item_quantity, name_key, pick_source, suggest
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
    """Save a new trip with its suggested items."""
    facts = TripFacts(trip_days(start_date, end_date), laundry_days or None, choices)
    items = suggest(catalogue, facts, custom_items=storage.custom_items())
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
    notes: str = "",
    remember: bool = True,
):
    """Add an item the user typed to a trip (as `to_pack`). With `remember`, it is
    also saved as a custom item and suggested on later trips with the same topic."""
    name = name.strip()
    if not name:
        raise ValueError("name is required")
    if remember:
        storage.add_custom_item(name, tab, source, luggage, quantity, emoji)
    item = storage.add_item(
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
            notes=notes,
        ),
    )
    return item


@dataclass(frozen=True)
class CatalogueChoice:
    """What the Add item form fills in when a catalogue item is picked."""

    catalogue_id: str
    tab: str
    source: str
    quantity: int | None
    emoji: str | None
    luggage: str = "main"
    notes: str = ""
    existing: TripItem | None = None
    """The trip's own row for this item, if it has one (suggested or on the list)."""


def catalogue_choice(storage: Storage, catalogue: Catalogue, trip_id: int,
                     catalogue_id: str) -> CatalogueChoice:
    """The item as this trip has it, or as the rules would add it."""
    existing = next((i for i in storage.items(trip_id) if i.catalogue_id == catalogue_id), None)
    if existing is not None:
        return CatalogueChoice(catalogue_id, existing.tab, existing.source, existing.quantity,
                               existing.emoji, existing.luggage, existing.notes, existing)
    item = catalogue.by_id[catalogue_id]
    trip = storage.get_trip(trip_id)
    selected = storage.trip_choices(trip_id).sources
    order = catalogue.source_order
    source = pick_source(item.sources, selected, order) or next(
        s for s in order if s in item.sources)
    return CatalogueChoice(catalogue_id, item.tab, source,
                           item_quantity(item.quantity, trip.days, trip.laundry_days),
                           item.emoji)


def add_catalogue_item(
    storage: Storage,
    catalogue: Catalogue,
    trip_id: int,
    catalogue_id: str,
    *,
    tab: str,
    source: str,
    luggage: str = "main",
    quantity: int | None = None,
    emoji: str | None = None,
    notes: str = "",
) -> TripItem:
    """Put a catalogue item on the list, with the form's values. If the trip
    already has it (e.g. as a suggestion), that row is used, so it is never
    there twice; a packed item stays packed."""
    fields = dict(tab=tab, source=source, luggage=luggage, quantity=quantity, emoji=emoji,
                  notes=notes)
    existing = next((i for i in storage.items(trip_id) if i.catalogue_id == catalogue_id), None)
    if existing is not None:
        state = State.TO_PACK if existing.state == State.SUGGESTED else existing.state
        return storage.update_item(existing.id, state=state, **fields)
    return storage.add_item(trip_id, NewItem(
        state=State.TO_PACK, position=catalogue.position(catalogue_id),
        catalogue_id=catalogue_id, **fields,
    ))


def _key(catalogue_id: str | None, name: str | None) -> tuple[str, str]:
    """Identifies an item across suggestion runs: its catalogue id, or its name."""
    return ("catalogue", catalogue_id) if catalogue_id else ("name", name_key(name or ""))


@dataclass
class ItemChanges:
    new_items: list[NewItem] = field(default_factory=list)
    deleted_ids: list[int] = field(default_factory=list)
    item_updates: dict[int, dict] = field(default_factory=dict)


def reconcile(
    catalogue: Catalogue,
    items: Iterable[TripItem],
    wanted: Iterable[NewItem],
    old: TripFacts,
    new: TripFacts,
) -> ItemChanges:
    """Item changes after a trip's dates, laundry or choices change.

    - Suggestions that no longer match are removed; items on the list stay.
    - New matches are added as suggestions.
    - An item whose topic is no longer selected moves to the topic that now
      brings it in.
    - A catalogue item's quantity follows the new dates, unless the user
      changed it (it no longer equals what the old facts gave).
    """
    changes = ItemChanges()
    wanted_by_key = {_key(w.catalogue_id, w.name): w for w in wanted}
    selected = set(new.choices.sources)
    rules = catalogue.by_id
    seen: set[tuple[str, str]] = set()
    for item in items:
        key = _key(item.catalogue_id, item.name)
        match = wanted_by_key.get(key) if key not in seen else None
        seen.add(key)
        if match is None and item.state == State.SUGGESTED:
            changes.deleted_ids.append(item.id)
            continue
        update: dict = {}
        if match is not None and item.source not in selected and match.source != item.source:
            update["source"] = match.source
        rule = rules[item.catalogue_id].quantity if item.catalogue_id in rules else None
        if rule is not None:
            before = item_quantity(rule, old.days, old.laundry_days)
            after = item_quantity(rule, new.days, new.laundry_days)
            if item.quantity == before and after != before:
                update["quantity"] = after
        if update:
            changes.item_updates[item.id] = update
    changes.new_items = [w for k, w in wanted_by_key.items() if k not in seen]
    return changes


def edit_trip(
    storage: Storage,
    catalogue: Catalogue,
    trip_id: int,
    name: str,
    start_date: date,
    end_date: date,
    choices: TripChoices,
    laundry_days: int | None = None,
) -> Trip:
    """Save a trip's new details and choices, and update its items to match."""
    trip = storage.get_trip(trip_id)
    old = TripFacts(trip.days, trip.laundry_days, storage.trip_choices(trip_id))
    new = TripFacts(trip_days(start_date, end_date), laundry_days or None, choices)
    wanted = suggest(catalogue, new, custom_items=storage.custom_items())
    changes = reconcile(catalogue, storage.items(trip_id), wanted, old, new)
    return storage.update_trip_plan(
        trip_id,
        name=name,
        start_date=start_date,
        end_date=end_date,
        laundry_days=laundry_days or None,
        choices=choices,
        new_items=changes.new_items,
        deleted_ids=changes.deleted_ids,
        item_updates=changes.item_updates,
    )
