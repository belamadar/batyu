"""Arranging a trip's items for the list screen: tabs, then topic groups."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from core.catalogue import Catalogue
from core.models import State, TripItem


class Mode(StrEnum):
    PLAN = "plan"  # every item: choose what goes on the list (suggested <-> to_pack)
    PACK = "pack"  # only the list: tick what is in the bag (to_pack <-> packed)


def visible(item: TripItem, mode: Mode) -> bool:
    return mode == Mode.PLAN or item.state != State.SUGGESTED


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


def arrange(items: Iterable[TripItem], catalogue: Catalogue, mode: Mode) -> list[TabItems]:
    """Visible items by tab (catalogue tab order), then by topic (fixed source
    order, custom topics last). Items keep their order inside a group, so ticking
    one never moves it. Tabs with nothing visible are left out."""
    shown = [i for i in items if visible(i, mode)]
    result = []
    for tab in _ordered((i.tab for i in shown), catalogue.tabs):
        in_tab = [i for i in shown if i.tab == tab]
        groups = tuple(
            Group(source, tuple(i for i in in_tab if i.source == source))
            for source in _ordered((i.source for i in in_tab), catalogue.source_order)
        )
        result.append(TabItems(tab, groups))
    return result


def default_mode(items: Iterable[TripItem]) -> Mode:
    """Plan until something is on the list, then pack."""
    return Mode.PACK if any(i.state != State.SUGGESTED for i in items) else Mode.PLAN


def progress(items: Iterable[TripItem]) -> tuple[int, int]:
    """(packed, on the list); suggested items do not count."""
    packed = added = 0
    for i in items:
        if i.state != State.SUGGESTED:
            added += 1
            packed += i.state == State.PACKED
    return packed, added
