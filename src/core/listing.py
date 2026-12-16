"""Arranging a trip's items for the list screen: tabs, then topic groups."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from core.catalogue import Catalogue
from core.models import State, TripItem


@dataclass(frozen=True)
class ListFilter:
    """What the trip list shows. Plan shows suggestions, Pack hides them; the
    filter menu hides packed items or other luggage."""

    show_suggestions: bool = True
    hide_packed: bool = False
    luggage: str | None = None

    @property
    def active(self) -> bool:
        """Whether the filter menu hides anything."""
        return self.hide_packed or self.luggage is not None


def visible(item: TripItem, shown: ListFilter | bool) -> bool:
    f = ListFilter(show_suggestions=shown) if isinstance(shown, bool) else shown
    if item.state == State.SUGGESTED and not f.show_suggestions:
        return False
    if item.state == State.PACKED and f.hide_packed:
        return False
    return f.luggage is None or item.luggage == f.luggage


@dataclass(frozen=True)
class Group:
    source: str
    items: tuple[TripItem, ...]


@dataclass(frozen=True)
class TabItems:
    tab: str
    groups: tuple[Group, ...]


def _ordered(keys: Iterable[str], fixed: Iterable[str]) -> list[str]:
    """`keys` in the order of `fixed`, then the rest in order of appearance."""
    present = dict.fromkeys(keys)
    return [k for k in fixed if k in present] + [k for k in present if k not in set(fixed)]


def arrange(
    items: Iterable[TripItem], catalogue: Catalogue, shown: ListFilter | bool
) -> list[TabItems]:
    """Visible items by tab (catalogue tab order), then by topic (fixed source
    order, custom topics last). Inside a group, items on the list come before
    suggestions; otherwise they keep their order, so ticking one never moves
    it. Tabs with nothing visible are left out."""
    kept = [i for i in items if visible(i, shown)]
    result = []
    for tab in _ordered((i.tab for i in kept), catalogue.tabs):
        in_tab = [i for i in kept if i.tab == tab]
        groups = tuple(
            Group(source, tuple(sorted((i for i in in_tab if i.source == source),
                                       key=lambda i: i.state == State.SUGGESTED)))
            for source in _ordered((i.source for i in in_tab), catalogue.source_order)
        )
        result.append(TabItems(tab, groups))
    return result


def show_suggestions_by_default(items: Iterable[TripItem]) -> bool:
    """Show suggestions until something is on the list; after that the trip
    opens in pack mode."""
    return all(i.state == State.SUGGESTED for i in items)


def complete(items: Iterable[TripItem]) -> bool:
    """Everything on the list is packed (and something is on it). Suggestions
    don't count: they are not meant to be packed."""
    on_list = [i for i in items if i.state != State.SUGGESTED]
    return bool(on_list) and all(i.state == State.PACKED for i in on_list)


def progress(items: Iterable[TripItem]) -> tuple[int, int]:
    """(packed, on the list); suggested items do not count."""
    packed = added = 0
    for i in items:
        if i.state != State.SUGGESTED:
            added += 1
            packed += i.state == State.PACKED
    return packed, added
