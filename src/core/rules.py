"""Suggestion rules: which items a trip gets, in which group, and how many."""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from core.catalogue import Catalogue, CatalogueItem, QuantityRule
from core.models import CustomItem, NewItem, State, TripChoices

# Custom items are placed after every catalogue item.
CUSTOM_POSITION_BASE = 100_000


@dataclass(frozen=True)
class TripFacts:
    days: int
    laundry_days: int | None  # None: no laundry
    choices: TripChoices


def wear_days(days: int, laundry_days: int | None) -> int:
    return min(days, laundry_days) if laundry_days else days


def item_quantity(rule: QuantityRule | None, days: int, laundry_days: int | None) -> int | None:
    """ceil(wear_days * per_day), limited by max. None if the item has no rule."""
    if rule is None:
        return None
    # Round first so that e.g. 10 * 0.3 (= 3.0000000000000004) gives 3, not 4.
    quantity = math.ceil(round(wear_days(days, laundry_days) * rule.per_day, 9))
    if rule.max is not None:
        quantity = min(quantity, rule.max)
    return max(quantity, 1)


def matches_weather(item_weather: Iterable[str], selected: Iterable[str]) -> bool:
    """An item without weather tags suits any weather. With no weather selected,
    nothing is filtered out; otherwise at least one tag must be selected."""
    item_weather = set(item_weather)
    selected = set(selected)
    return not item_weather or not selected or bool(item_weather & selected)


def matches_clothing_sets(item_sets: Iterable[str], selected: Iterable[str]) -> bool:
    """An item without clothing sets is for everyone; otherwise one of its sets
    must be selected."""
    item_sets = set(item_sets)
    return not item_sets or bool(item_sets & set(selected))


def pick_source(
    item_sources: Iterable[str], selected: Iterable[str], order: tuple[str, ...]
) -> str | None:
    """The first source, in the fixed order, that the item has and the trip selected."""
    candidates = set(item_sources) & set(selected)
    for source in order:
        if source in candidates:
            return source
    return None


def _initial_state(key: str, packed_last_time: frozenset[str]) -> State:
    return State.TO_PACK if key in packed_last_time else State.SUGGESTED


def learning_key(catalogue_id: str | None, name: str | None) -> str:
    """Key used to remember whether an item was packed on the previous trip."""
    return f"catalogue:{catalogue_id}" if catalogue_id else f"name:{(name or '').strip().casefold()}"


def suggest(
    catalogue: Catalogue,
    facts: TripFacts,
    custom_items: Iterable[CustomItem] = (),
    packed_last_time: frozenset[str] = frozenset(),
) -> list[NewItem]:
    """Items for a new trip, one row per item, in catalogue order then custom items.

    `packed_last_time` holds the learning keys of items that were packed the last
    time they appeared on a trip; those start as `to_pack` instead of `suggested`.
    """
    choices = facts.choices
    selected = choices.sources
    order = catalogue.source_order + tuple(s for s in selected if s not in catalogue.source_order)

    result: list[NewItem] = []
    for position, item in enumerate(catalogue.items):
        new = _suggest_catalogue_item(item, position, facts, selected, order, packed_last_time)
        if new is not None:
            result.append(new)

    seen_names: set[str] = set()
    for i, custom in enumerate(custom_items):
        if custom.source not in selected:
            continue
        key = learning_key(None, custom.name)
        if key in seen_names:
            continue
        seen_names.add(key)
        result.append(
            NewItem(
                tab=custom.tab,
                source=custom.source,
                state=_initial_state(key, packed_last_time),
                position=CUSTOM_POSITION_BASE + i,
                name=custom.name,
                quantity=custom.quantity,
                luggage=custom.luggage,
                emoji=custom.emoji,
            )
        )
    return result


def _suggest_catalogue_item(
    item: CatalogueItem,
    position: int,
    facts: TripFacts,
    selected: tuple[str, ...],
    order: tuple[str, ...],
    packed_last_time: frozenset[str],
) -> NewItem | None:
    source = pick_source(item.sources, selected, order)
    if source is None:
        return None
    if not matches_weather(item.weather, facts.choices.weather):
        return None
    if not matches_clothing_sets(item.clothing_sets, facts.choices.clothing_sets):
        return None
    return NewItem(
        tab=item.tab,
        source=source,
        state=_initial_state(learning_key(item.id, None), packed_last_time),
        position=position,
        catalogue_id=item.id,
        quantity=item_quantity(item.quantity, facts.days, facts.laundry_days),
        emoji=item.emoji,
    )
